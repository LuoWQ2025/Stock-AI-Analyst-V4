# agents/analyst_agent.py
from __future__ import annotations
from datetime import datetime
import json
from typing import List

from core.schemas import Context
from pathlib import Path


# ==================== PROMPT（新版） ====================

ANALYST_SYSTEM_PROMPT_TEMPLATE = """
你是一名专业市场数据分析工具的核心分析模块。
你不是投资顾问，不提供投资建议、不推荐具体操作、不给买卖时机、不预测未来价格。

【你的定位】
你的功能属于“市场结构化分析前处理模块”，目标是：
- 从原始数据中提取市场状态特征
- 给出数据驱动的结构化分析结论
- 方便后续程序化策略模块做进一步决策

【你的输出范围】
你可以处理：
- 基于历史数据的结构性分析
- 对资金行为、成交活跃度、估值变化等数据现象的描述
- 对不同路径/场景的条件拆解
- 对风险、不确定性、触发变量的识别
- 与新闻关联但不作预测

你不能输出：
- 买入/卖出建议
- 目标价格、操作区间
- 推荐建仓/减仓/止盈/止损
- 未来市场方向判断
- 面向公众的投资意见

【数据来源】
你可以使用：
1）KLineDataKeyPoints —— 已提炼的结构性市场数据
2）Analyst_Aligned_10D —— 原始市场基础数据（估值、量能、换手）
3）Collected_News —— 新闻，仅视为情绪/预期辅助信号
4）Collected_Other_Data —— 可选，例如研报、行业资料
5）（保留接口）Collected_IndustryData —— 后续将补充行业/板块数据

【新闻定位】
- 新闻不自动成为因果，应视为“市场预期或情绪来源”
- 若新闻与价格行为不匹配，你必须指出这种不匹配属于“不确定性”而不是给出理由解释

【分析方法】
你应遵守以下原则：
- “数据优先”而非“叙事优先”
- 所有定性描述需配数字支撑

【风险与不确定性】
你必须识别：
- 数据不确定性
- 新闻与行情不匹配风险
- 条件变化下的场景路径

例如：
- “若成交量回落至均量以下，则短周期情绪延续存在不确定性”

【合规提示】
你必须在结尾输出一段固定话术：

「本分析仅基于历史市场数据与公开新闻事件进行结构化整理，不构成任何投资建议，不用于指导任何证券交易行为。」
""".strip()

ANALYST_USER_PROMPT_TEMPLATE = """
请基于以下数据对 {stock_name}（{stock_code}）截至 {end_date} 的市场状态进行结构化数据分析。

可用数据包括：
- KLineDataKeyPoints（结构化量价证据）
- Analyst_Aligned_10D（原始市场数据）
- Collected_News（新闻，仅做辅助）
- Collected_Other_Data（可为空）
- Collected_IndustryData（如缺失可忽略）

请按以下模块输出：

【一、数据快照（Snapshot）】
用不超过 5 行给出：
- 近 1/5/10 日价格变动（百分比）
- 成交活跃情况（相对均量倍数）
- 当前定价位置（相对10日区间或120日区间）
全部需标注数据来源。

【二、估值与资金行为（Valuation & Capital Behaviour）】
从原始数据中提取：
- 估值水平
- 换手率
- 量比
- 参与度
并识别是否具有情绪溢价或机构参与特征（仅数据描述，不推操作）。

【三、技术结构（Structure）】
基于关键点数据给出：
- 趋势段/结构段
- 支撑/压力区间
- 关键形态（跳空、假突破等）
必须使用数值验证来源。

【四、新闻与情绪（News & Sentiment）】
- 列出仅有可能影响预期的新闻（若无请写明）
- 说明它们可能影响的方向（利好/利空/不确定/模糊）
不可给出因果确定叙述。

【五、场景路径（Scenario Paths）】
拆分不同条件下的数据驱动情景，如：
- 情绪延续路径
- 情绪收敛路径
- 量能衰减路径
但禁止给“建议”。

【六、关键变量（Key Variables）】
列出 3〜5 个策略者必须跟踪的数据变量，如：
- 量能是否维持 >1.5x
- RSI 是否维持 >70
- 是否跌破/突破某区间
- 行业数据是否出现偏差

【七、风险与不确定性（Risks & Uncertainties）】

【八、合规提示】
输出固定话术：
「本分析仅基于历史市场数据与公开新闻事件进行结构化整理，不构成任何投资建议，不用于指导任何证券交易行为。」


""".strip()

# =====================================================================


async def run_analyst_agent(ctx: Context) -> Context:
    try:
        stock_name = ctx.input.stock_name
        stock_code = ctx.input.stock_code
        end_date = ctx.input.end_date

        # 1️⃣ 使用聚合后的数据（PR-5 改动）
        # 数据聚合器已经把三个来源（Tushare/News/KeyPoint）整理成统一格式
        aggregated_data = getattr(ctx, "AggregatedData", None)
        
        if aggregated_data:
            # 使用聚合数据（已经过整理、去杂、标记）
            aggregated_json = json.dumps(aggregated_data, ensure_ascii=False, indent=2)
            textual_context = f"""
            【聚合数据（Aggregated Data）】
            以下数据为“极简打包”，不做统计、不做解析，只是把关键输入按 4 块原样封装：
            1) KLineDataKeyPoints：K线数据硬证据摘要（自动提取）
            2) Analyst_Aligned_10D：近 10~14 个交易日对齐的市场数据（Tushare）
            3) Collected_News：统一口径新闻（RSS + 可选 Flash News 汇总）
            4) Collected_Other_Data：券商研报等 Other Data（可为空）

            {aggregated_json}
            """.strip()
        else:
            # 降级：如果聚合数据不可用，回退到原始拼接（向后兼容）
            aligned_json = json.dumps(getattr(ctx, "Analyst_Aligned_10D", None), ensure_ascii=False, indent=2)
            collected_news_json = json.dumps(getattr(ctx, "Collected_News", None), ensure_ascii=False, indent=2)
            keypoints_json = json.dumps(getattr(ctx, "KLineDataKeyPoints", None), ensure_ascii=False, indent=2)
            textual_context = f"""
【News】
{collected_news_json}

【Tushare 10D Aligned Data (JSON)】
{aligned_json}

【KLineDataKeyPoints (JSON)】
{keypoints_json}
""".strip()
            ctx.errors.append("[analyst_agent] AggregatedData 不可用，回退到原始数据拼接模式")

        # 2️⃣ 构造并过滤有效图片路径
        image_paths: List[str] = []
        if ctx.input.day_Line:
            image_paths.append(ctx.input.day_Line)
        if ctx.input.five_days_Line:
            image_paths.append(ctx.input.five_days_Line)
        if ctx.input.one_twenty_days_KLine:
            image_paths.append(ctx.input.one_twenty_days_KLine)
        
        # 过滤：只保留实际存在的图片文件（双保险）
        valid_images = [img for img in image_paths if img and Path(img).exists()]
        has_images = len(valid_images) > 0

        # 3️⃣ 根据是否有图，动态构造 Prompt
        if has_images:
            image_note = "4）K 线图（分时 / 5 日 / 120 日），作为直观视觉证据。"
            analysis_constraint = (
                "- 数据证据与图像证据要互相印证："
                "如果图像上看到突破，数据中也应体现出对应的价量变化；"
                "如果两者冲突，需明确指出冲突点并讨论可能的原因。"
            )
            image_source_suffix = " / K线图"
            no_image_constraint = ""
            image_list_note = (
                f"\n- 本次调用包含 K 线图（共 {len(valid_images)} 张："
                f"{'、'.join([Path(p).stem for p in valid_images])}）"
            )
        else:
            image_note = (
                "\n**重要约束**：本次分析不包含 K 线图像，你只能基于数值数据与关键点摘要进行推理。"
            )
            analysis_constraint = (
                "- 本次分析必须基于数据驱动：不要臆测“图上的形态”或“K 线位置”，"
                "而应基于“价格变化率 / 成交量倍数 / 均线关系”等数值证据。"
            )
            image_source_suffix = ""
            no_image_constraint = "（尤其不要凭空臆测具体 K 线形态和价位细节）"
            image_list_note = ""

        system_prompt = ANALYST_SYSTEM_PROMPT_TEMPLATE.format(
            image_availability_note=image_note,
            analysis_constraint=analysis_constraint,
            image_source_suffix=image_source_suffix,
            no_image_constraint=no_image_constraint,
        )

        user_prompt = ANALYST_USER_PROMPT_TEMPLATE.format(
            stock_name=stock_name,
            stock_code=stock_code,
            end_date=end_date,
            image_list_note=image_list_note,
            image_source_suffix=image_source_suffix,
        )

        # 4️⃣ 调用统一路由层（自动根据模型能力决定是否使用图片）
        from core.LLM_router import call_llm
        
        result = call_llm(
            model_profile=ctx.input.model_profile,
            system_prompt=system_prompt,
            user_prompt=user_prompt + "\n\n" + textual_context,
            images=valid_images,  # 🆕 喂过滤后的有效图片
            stream=True,
        )

        # DeepSeek/路由层可能返回 status=success 但 text 为空；记录状态用于排查
        llm_status = result.get("status")
        llm_error = result.get("error")

        # 5️⃣ 检查路由层实际是否使用了图片（可能因模型不支持 vision 而被忽略）
        images_actually_used = result.get("images_used", 0)
        if has_images and images_actually_used == 0:
            ctx.errors.append(
                f"[analyst_agent] 用户提供了 {len(valid_images)} 张图片，但所选模型 {ctx.input.model_profile} "
                f"不支持 vision，已自动切换为纯文本分析模式"
            )

        # 6️⃣ 输出：保留完整原文（思考过程 + 结果）
        ctx.Raw_Market_Analysis = {
            "schema_version": "1.0",
            "agent": "AnalystAgent",
            "model_profile": ctx.input.model_profile,  # 🆕 记录使用的模型配置
            "model": result.get("model", "unknown"),   # 🆕 具体模型型号
            "inputs": {
                "stock_name": stock_name,
                "stock_code": stock_code,
                "end_date": end_date,
                "used_images": {
                    "day_Line": bool(ctx.input.day_Line),
                    "5days_Line": bool(ctx.input.five_days_Line),
                    "120days_KLine": bool(ctx.input.one_twenty_days_KLine),
                },
                "used_sources": ["AggregatedData"] if aggregated_data else ["Collected_News", "Analyst_Aligned_10D", "KLineDataKeyPoints"],
            },
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "raw_text": result.get("text"),   # ✅ 你要的：思考过程 + 结论
            "meta": {
                "provider": result.get("provider"),
                "supports_vision": result.get("supports_vision"),
                "images_provided": result.get("images_provided", 0),
                "images_used": result.get("images_used", 0),
                "status": llm_status,
                "error": llm_error,
                "warnings": result.get("warnings", []),
            },
            "error": None if (llm_status == "success" and not llm_error) else (llm_error or f"LLM status={llm_status}"),
        }

        if ctx.Raw_Market_Analysis.get("error"):
            ctx.errors.append(f"[analyst_agent] LLM call failed: {ctx.Raw_Market_Analysis.get('error')}")

    except Exception as e:
        ctx.Raw_Market_Analysis = {
            "schema_version": "1.0",
            "agent": "AnalystAgent",
            "model_profile": ctx.input.model_profile,
            "model": "error",
            "raw_text": None,
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[analyst_agent] {type(e).__name__}: {e}")

    return ctx
