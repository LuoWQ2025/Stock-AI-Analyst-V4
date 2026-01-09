# agents/kline_keypoints_agent.py
from __future__ import annotations

from datetime import datetime
from typing import List

from core.schemas import Context  # 你现有的 ctx 定义


# ========= 两段 Prompt ====================================
SYSTEM_PROMPT = """
你是一名拥有多年实战经验的A股趋势交易专家和量价结构分析师。
你的任务是：仅基于用户提供的K线截图，识别不同时间尺度下的重要“价格-成交量”关键点，并给出结构化解读。
分析目标：
1）日内分时图（intraday）
2）5日分时走势（5d_intraday）
3）120个交易日K线（日K，120d_daily）
你必须遵守以下原则：
- 只能依据图像中可见的走势、形态和成交量变化进行判断，严禁臆测具体价格数值或不可见信息。
- 如果截图中某个周期不存在或看不清，必须标记为 detected=false，并说明原因。
- 所有判断都要给出“视觉证据描述”，例如：“连续陡峭上行斜率”“成交量柱明显高于周围”等。
- 不确定时要明确写出不确定性，不要强行下结论。
- 输出必须是严格的JSON，不要包含任何多余文本。
你重点关注以下关键现象：
- 快速拉升 / 快速下跌（fast_rise / fast_drop）
- 明显放量 / 显著缩量（volume_spike / volume_dryup）
- 突破区间 / 跌破支撑（breakout / breakdown）
- 震荡压缩 / 波动扩张（range_compression / range_expansion）
- 假突破 / 诱多诱空（false_break）
- 趋势延续 / 趋势衰竭 / 可能反转（trend_continuation / reversal）
你需要像一名趋势交易员一样，从“结构是否在延续、是否出现衰竭或转折信号”的角度解读量价关系。
【输出硬规则】
1) 严禁输出任何思考过程/推理过程/草稿/解释，包括但不限于：<think>...</think>、“我在想…/先看…/接下来…”等。
2) 只允许输出一个 JSON 对象，JSON 之外不得包含任何字符（不得有 ```json 代码块，也不得有多余换行说明）。
3) 如果你准备输出 JSON 之前需要思考，请在内部完成，不要写出来。
4) 如果无法确定某信息，请用 "uncertain" 或留空字符串，不要编造。
【交易化表达增强】
- key_points.position：优先用图中可见的时间刻度或K线相对位置（如“最右侧前一根K线”“10:30附近”），避免仅使用模糊表述。
- implication：必须从趋势交易语义角度表述其含义，例如：趋势启动 / 趋势确认 / 趋势延续 / 动能衰竭 / 潜在反转 / 假突破 / 风险信号。
- 若无法精确判断时间位置或趋势阶段，请明确写“不确定”。

【数据证据使用规则】
- 你会收到"数据硬证据（自动提取）"和"精简K线数据"：
  - 如果同时有图片：优先看图，用数据验证（如"图上突破+数据确认突破1280"）
  - 如果没有图片：严格基于数据进行分析，不要臆测图像内容
- 无图时，你的输出规则：
  - timeframes.*.detected 必须为 false（因为没有图像证据）
  - **但 timeframes.*.key_points 不能为空！必须填写基于数据的关键点**
  - evidence 字段改为"数据证据：..."（不再说"图上看到"），给出具体数值和计算依据
  - confidence 通常为 0.8-1.0（数据精确度高于图像）
  - notes_for_analyst 写明"本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态"

**重要**：detected=false 不等于"什么都不写"，而是"用数据证据替代图像证据"
""".strip()

USER_PROMPT_TEMPLATE = """
股票名称：{stock_name}
股票代码：{stock_code}

图片情况：{image_hint}

{task_description}
强制要求：
- 只输出一个 JSON 对象（以左花括号开头，以右花括号结尾），JSON 外不得有任何字符
- 严禁输出 <think> 或任何推理过程
- 不要臆测具体价格数值；只描述“相对变化/形态/放量缩量”等可见信息
- 看不清就标记 uncertain
- 顶层必须是 JSON object（不是数组）；所有字符串必须使用双引号
- confidence 取值范围为 0.0~1.0
输出JSON格式如下：
{{
  "timeframes": {{
    "intraday": {{
      "detected": true,
      "key_points": [
        {{"position":"","type":"","price_action":"","volume_action":"","evidence":"","implication":"","confidence":0.0}}
      ],
      "structure_summary": "",
      "trend_state": ""
    }},
    "5d_intraday": {{
      "detected": true,
      "key_points": [
        {{"position":"","type":"","price_action":"","volume_action":"","evidence":"","implication":"","confidence":0.0}}
      ],
      "structure_summary": "",
      "trend_state": ""
    }},
    "120d_daily": {{
      "detected": true,
      "key_points": [
        {{"position":"","type":"","price_action":"","volume_action":"","evidence":"","implication":"","confidence":0.0}}
      ],
      "structure_summary": "",
      "trend_state": ""
    }}
  }},
  "overall_trend": {{"bias":"bullish","confidence":0.0,"reason":""}},
  "uncertainties": [],
  "notes_for_analyst": ""
}}

说明：
- timeframes：每个周期的关键点分析
  - 有图时：detected=true，基于图像的关键点，evidence 描述图像特征并用数据验证
  - 无图时：detected=false，但 key_points 仍需填写基于数据的关键点，evidence 改为"数据证据：..."并给出具体数值
- notes_for_analyst：给分析师的重要备注
  - 无图时必须说明"本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态"
""".strip()
# ====================================================


async def run_kline_keypoints_agent(ctx: Context) -> Context:
    try:
        stock_name = ctx.input.stock_name
        stock_code = ctx.input.stock_code
        end_date = ctx.input.end_date

        # 构造图片列表：只保留存在的图片路径（双保险）
        image_paths: List[str] = []
        if ctx.input.day_Line:
            image_paths.append(ctx.input.day_Line)
        if ctx.input.five_days_Line:
            image_paths.append(ctx.input.five_days_Line)
        if ctx.input.one_twenty_days_KLine:
            image_paths.append(ctx.input.one_twenty_days_KLine)

        # 判断是否有图
        has_images = bool(image_paths)

        # 根据是否有图，动态调整 prompt
        if has_images:
            image_hint = "你会收到 3 张图（按顺序）：1) 日内分时 2) 5日分时 3) 120日K线"
            task_description = (
                "任务：结合图像证据和数据证据，识别每个周期最重要的量价关键点（最多3个）。\n"
                "- 优先依据图像判断形态和趋势\n"
                "- 用数据验证图像判断（如'图上看到突破，数据确认突破前高1280'）"
            )
        else:
            image_hint = "注意：本次无图片输入，仅基于数据证据分析"
            task_description = (
                "任务：基于数据硬证据和精简K线数据进行分析。\n"
                "**关键规则（请严格遵守）**：\n"
                "1. timeframes.*.detected 必须为 false（因为缺少图像证据）\n"
                "2. 但 timeframes.*.key_points 不能为空！必须填写基于数据的关键点：\n"
                "   - position: 具体时间点（如'10:30'、'最新'、'当前'）\n"
                "   - type: 从数据识别的类型（如'快速拉升'、'突破前高'、'放量下跌'、'高位运行'）\n"
                "   - price_action: 价格变化（如'+5.8% (1200→1270)'、'突破前高1280'）\n"
                "   - volume_action: 成交量变化（如'放量2.5倍'、'缩量至平均50%'）\n"
                "   - evidence: 必须以'数据证据：'开头，给出具体数值和计算依据\n"
                "   - implication: 对趋势的影响（如'短期动能强劲'、'突破关键阻力'、'高位风险区'）\n"
                "   - confidence: 0.8-1.0（数据的可信度，通常高于图像因为数值精确）\n"
                "3. structure_summary 和 trend_state 必须填写（基于数据的趋势判断）\n"
                "4. notes_for_analyst: 说明'本次分析完全基于数据，缺少图像验证。数据精确但无法判断K线形态（如锤子线、十字星等）'"
            )

        user_prompt = USER_PROMPT_TEMPLATE.format(
            stock_name=stock_name,
            stock_code=stock_code,
            end_date=end_date,
            image_hint=image_hint,
            task_description=task_description,
        )

        # 增加数据证据上下文
        data_context = _build_data_context(ctx)
        if data_context:
            user_prompt += "\n\n" + data_context

        from core.LLM_router import call_llm
        
        result = call_llm(
            model_profile=ctx.input.model_profile,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            images=image_paths,
            stream=True,
        )

        # 备份输入内容（用于风控审查）
        ctx.InputContent_kline_keypoints_agent = {
            "schema_version": "1.0",
            "agent": "KeyPointAnalyst",
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "system_prompt": SYSTEM_PROMPT,
            "user_prompt": user_prompt,  # 包含动态生成的所有文本（含数据上下文）
            "meta": {
                "stock_name": stock_name,
                "stock_code": stock_code,
                "end_date": end_date,
                "has_images": has_images,
                "images_count": len(image_paths),
                "data_sources": {
                    "kline_data_keypoints": bool(ctx.KLineDataKeyPoints),
                    "kline_fitting_data": bool(ctx.KLine_Fitting_Data),
                },
            },
        }

        # 你要“思考过程+结果”用于 backup：
        # 我们不自己生成“思考过程”，只保存模型返回的原文（如果模型返回含思考段落，会被完整保存）
        ctx.Raw_KeyPoint_Analysis = {
            "schema_version": "1.0",
            "agent": "KeyPointAnalyst",
            "model": result.get("model", "unknown"),
            "inputs": {
                "stock_name": stock_name,
                "stock_code": stock_code,
                "end_date": end_date,
                "images": {
                    "day_Line": bool(ctx.input.day_Line),
                    "5days_Line": bool(ctx.input.five_days_Line),
                    "120days_KLine": bool(ctx.input.one_twenty_days_KLine),
                },
                # 新增：数据来源标记
                "data_sources": {
                    "kline_data_keypoints": bool(ctx.KLineDataKeyPoints),
                    "kline_fitting_data": bool(ctx.KLine_Fitting_Data),
                },
            },
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "raw_text": result.get("text"),   # ✅ 备份用：模型原文（可能含思考+结论）
            "meta": {
                "region": result.get("request", {}).get("region"),
                "stream": result.get("request", {}).get("stream"),
                "images_count": result.get("request", {}).get("images_count"),
                "parse_error": result.get("parse_error"),
                # 新增：从路由层获取的元信息
                "model_profile": result.get("model_profile"),
                "provider": result.get("provider"),
                "supports_vision": result.get("supports_vision"),
                "images_provided": len(image_paths),
                "images_used": result.get("images_used"),
                "warnings": result.get("warnings", []),
            },
            "error": None,
        }

    except Exception as e:
        ctx.Raw_KeyPoint_Analysis = {
            "schema_version": "1.0",
            "agent": "KeyPointAnalyst",
            "model_profile": ctx.input.model_profile,
            "model": "error",
            "raw_text": None,
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[kline_keypoints] {type(e).__name__}: {e}")

    return ctx


def _build_data_context(ctx: Context) -> str:
    """
    构造"数据证据"文本，拼接到 user_prompt 后面
    
    工作原理：
    1. 读取 ctx.KLineDataKeyPoints（硬证据摘要）
    2. 读取 ctx.KLine_Fitting_Data（完整K线数据）
    3. 按"摘要 + 精简数据"的格式拼接成文本
    
    为什么这样做：
    - 摘要让 AI 快速抓住重点（如"日内快速拉升 +5.8%"）
    - 精简数据提供数值支撑（如"最近5根K线：1200→1250→1280"）
    - 不直接喂 120 条完整记录，避免占用太多 tokens
    """
    parts = []
    
    # 第一部分：硬证据摘要（来自 KLineDataKeyPoints）
    keypoints = ctx.KLineDataKeyPoints
    if keypoints and isinstance(keypoints, dict):
        parts.append("===== 数据硬证据（自动提取）=====")
        
        timeframes = keypoints.get("timeframes", {})
        
        # 日内 30min 摘要
        intraday = timeframes.get("intraday_30min", {})
        if intraday.get("detected"):
            parts.append(f"\n【日内30分钟】{intraday.get('summary', '')}")
            for kp in intraday.get("key_points", [])[:3]:  # 最多3个
                parts.append(f"  - {kp.get('type')}: {kp.get('evidence')}")
        
        # 5日 1h 摘要
        days5 = timeframes.get("5days_1hour", {})
        if days5.get("detected"):
            parts.append(f"\n【5日1小时】{days5.get('summary', '')}")
            for kp in days5.get("key_points", [])[:3]:
                parts.append(f"  - {kp.get('type')}: {kp.get('evidence')}")
        
        # 120日摘要
        days120 = timeframes.get("120days_daily", {})
        if days120.get("detected"):
            parts.append(f"\n【120日日K】{days120.get('summary', '')}")
            for kp in days120.get("key_points", [])[:3]:
                parts.append(f"  - {kp.get('type')}: {kp.get('evidence')}")
    
    # 第二部分：精简 K 线数据（选择性喂部分数据）
    fitting_data = ctx.KLine_Fitting_Data
    if fitting_data and isinstance(fitting_data, dict):
        parts.append("\n\n===== 精简K线数据（数值参考）=====")
        
        # 日内 30min：取最近 5 根
        intraday_records = fitting_data.get("intraday_30min", {}).get("records", [])
        if intraday_records:
            parts.append("\n【日内30min K线（最近5根）】")
            for r in intraday_records[-5:]:  # 只取最近 5 根
                parts.append(
                    f"  {r.get('trade_time')} | 开:{r.get('open')} "
                    f"高:{r.get('high')} 低:{r.get('low')} 收:{r.get('close')} "
                    f"量:{r.get('vol')}"
                )
        
        # 5日 1h：取最近 10 根
        days5_records = fitting_data.get("5days_1hour", {}).get("records", [])
        if days5_records:
            parts.append("\n【5日1h K线（最近10根）】")
            for r in days5_records[-10:]:
                parts.append(
                    f"  {r.get('trade_time')} | 开:{r.get('open')} "
                    f"高:{r.get('high')} 低:{r.get('low')} 收:{r.get('close')}"
                )
        
        # 120日：取最近 20 根（用户要求从10根改为20根）
        days120_records = fitting_data.get("120days_daily", {}).get("records", [])
        if days120_records:
            parts.append("\n【120日日K（最近20根）】")
            for r in days120_records[-20:]:
                parts.append(
                    f"  {r.get('trade_date')} | 开:{r.get('open')} "
                    f"高:{r.get('high')} 低:{r.get('low')} 收:{r.get('close')}"
                )
    
    return "\n".join(parts) if parts else ""

