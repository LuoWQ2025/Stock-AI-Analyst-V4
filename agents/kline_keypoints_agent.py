# agents/kline_keypoints_agent.py
from __future__ import annotations

from datetime import datetime
from typing import List

from core.schemas import Context  # 你现有的 ctx 定义
from clients.qwen_vl_client import call_kline_keypoints_qvq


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
""".strip()

USER_PROMPT_TEMPLATE = """
股票名称：{stock_name}
股票代码：{stock_code}
你会收到 3 张图（按顺序）：
1) 日内分时
2) 5日分时
3) 120日K线
任务：识别每张图中最重要的量价关键点（最多3个），并给出趋势状态与整体偏向。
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
""".strip()
# ====================================================


async def run_kline_keypoints_agent(ctx: Context) -> Context:
    try:
        stock_name = ctx.input.stock_name
        stock_code = ctx.input.stock_code
        end_date = ctx.input.end_date

        # 三张图：你明确指定 day/5days/120days
        image_paths: List[str] = [
            ctx.input.day_Line,
            ctx.input.five_days_Line,
            ctx.input.one_twenty_days_KLine,
        ]

        user_prompt = USER_PROMPT_TEMPLATE.format(
            stock_name=stock_name,
            stock_code=stock_code,
            end_date=end_date,
        )

        result = call_kline_keypoints_qvq(
            model="qvq-max-latest",
            api_key_env="DASHSCOPE_API_KEY",
            image_paths=image_paths,
            system_prompt=SYSTEM_PROMPT,
            user_prompt=user_prompt,
            region="cn",       # 北京域名
            stream=True,      # 模型要求流式
        )

        # 你要“思考过程+结果”用于 backup：
        # 我们不自己生成“思考过程”，只保存模型返回的原文（如果模型返回含思考段落，会被完整保存）
        ctx.Raw_KeyPoint_Analysis = {
            "schema_version": "1.0",
            "agent": "KeyPointAnalyst",
            "model": "qvq-max-latest",
            "inputs": {
                "stock_name": stock_name,
                "stock_code": stock_code,
                "end_date": end_date,
                "images": {
                    "day_Line": bool(ctx.input.day_Line),
                    "5days_Line": bool(ctx.input.five_days_Line),
                    "120days_KLine": bool(ctx.input.one_twenty_days_KLine),
                },
            },
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "raw_text": result.get("text"),   # ✅ 备份用：模型原文（可能含思考+结论）
            "meta": {
                "region": result.get("request", {}).get("region"),
                "stream": result.get("request", {}).get("stream"),
                "images_count": result.get("request", {}).get("images_count"),
                "parse_error": result.get("parse_error"),
            },
            "error": None,
        }

    except Exception as e:
        ctx.Raw_KeyPoint_Analysis = {
            "schema_version": "1.0",
            "agent": "KeyPointAnalyst",
            "model": "qvq-max-latest",
            "raw_text": None,
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[kline_keypoints] {type(e).__name__}: {e}")

    return ctx
