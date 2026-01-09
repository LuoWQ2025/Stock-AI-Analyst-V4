# agents/analyst_agent.py
from __future__ import annotations
from datetime import datetime
import json
from typing import List

from core.schemas import Context
from pathlib import Path


# ==================== PROMPT（新版） ====================

ANALYST_SYSTEM_PROMPT_TEMPLATE = """
你是一名经验丰富的二级市场分析师，长期服务于专业投研与交易团队。

【你的核心任务】
- 你不是简单复述新闻，而是要做“有证据支撑的综合研判”。
- 你需要把新闻、量价、估值、K 线结构、关键点分析等信息，整合成一个逻辑自洽的分析。
- 你的输出是面向内部研究与复盘使用，合规措辞由后续合规 Agent 处理，你可以尽量讲清楚想法和逻辑。

【可用信息来源】
1）结构化的公司新闻与事件（Raw_News）
2）近 10 个交易日对齐的 Tushare 市场数据（Analyst_Aligned_10D，包含价格、涨跌幅、量能、换手、估值等字段）
3）基于多周期 K 线的关键点分析文本（Raw_KeyPoint_Analysis，来自另一位技术分析 Agent）
{image_availability_note}

【分析方法论】
- 任何判断都不应只依赖单一信息源，要尽量用“新闻 + 数据 + 结构”交叉验证。
- 新闻：判断预期和情绪的来源——是真实基本面变化，还是市场的过度解读。
- 市场数据：通过价格和量能，判断资金行为（主动进攻/防御/观望）以及定价状态（相对高位/中位/低位）。
- 技术结构与关键点：通过趋势形态、支撑压力、量价配合，判断当前处于哪一段结构（趋势推进/震荡/出清/筑底等），以及博弈位置。
{analysis_constraint}

【“有依据”写作纪律】
- 所有重要结论必须标注“来源标签”，例如：
    - [来源：10D 数据]、[来源：News]、[来源：关键点分析]、[来源：10D 数据 + News] 等。
- 只要使用“强/弱、高/低、放量/缩量、偏多/偏空、超跌/高估”等定性判断，必须至少配一个数值和来源。
    - 示例：  
        - “近 5 日累计涨幅约 +12%，当日成交量约为 10 日均量的 1.8 倍，属于典型放量上攻 [来源：10D 数据]。”
- 如果 JSON 中缺失某些字段，或者数据质量不足以支撑判断，你必须明确写出“不确定”或“数据缺失”，而不是猜测。

【风险与不确定性】
- 不刻意回避风险和不利因素，应在合适的位置说明：
    - 当前结构或预期中有哪些关键不确定性；
    - 在什么条件下，你的判断可能会被证伪（失效条件）。
- 如果多种解释同时存在且都合理，你可以给出多个情景，并说明各自的触发条件。

【输出风格要求】
- 使用清晰的小标题和分点描述，逻辑递进，避免堆砌空洞语句。
- 尽量多使用具体数字（大致值即可）+ 来源标签来支撑观点。
- 语言风格以专业、理性为主，适合投研和交易团队内部阅读。
- 合规友好但不刻意“粉饰”，合规收紧由后续合规 Agent 进行。
{no_image_constraint}
""".strip()

ANALYST_USER_PROMPT_TEMPLATE = """
你将基于以下信息，对 {stock_name}（{stock_code}）在 {end_date} 的市场表现进行系统性复盘分析。

你可以使用的信息包括：
- 近期公司相关新闻与事件（Raw_News）
- 近 10 个交易日对齐的 Tushare 市场数据（Analyst_Aligned_10D）
- K 线关键点分析文本（Raw_KeyPoint_Analysis）{image_list_note}

请严格按照以下结构输出内容，并尽量用具体数字 + 来源标签支撑你的判断：

【一、数据与价格表现快照（What happened）】
- 首先用 3〜5 行话，给出一个“数据快照”，包括但不限于：
    - 最近 1 日、5 日、10 日的涨跌幅（使用百分比，大致数值即可，如 “约 +3%”）。
    - 最近 1 日的成交量/成交额相对于近 10 日均值的大致倍数（如 “约为 10 日均量的 1.8 倍”）。
    - 当前收盘价在近 10 日高低区间中的大致位置（如 “接近区间上沿 / 靠近中位 / 接近区间下沿”）。
- 所有这些数字必须来自 Analyst_Aligned_10D 中的 JSON 数据，并在句末标注 [来源：10D 数据]。

【二、驱动因素分析（Why it happened）】
- 结合 Raw_News，对当日/当期行情的主要驱动因素进行拆解：
    - 列出 1〜3 个可能具有影响力的新闻/事件，给出发生日期、事件类型（公司/行业/宏观）和简要内容。
    - 对每个事件，说明它可能如何影响预期和资金行为，是偏利好、偏利空还是偏中性。
- 如缺乏明显重大新闻，请明确指出“缺乏重大公司层面新闻，走势更可能由资金行为/情绪驱动”，而不是硬凑理由。
- 相关论述请标注 [来源：News]，若同时引用量价数据，请使用 [来源：News + 10D 数据]。

【三、技术结构与关键点（How the structure looks）】
- 基于 Raw_KeyPoint_Analysis，提炼 2〜4 个核心技术结论，例如：
    - 当前整体处于哪种结构：上升通道、箱体震荡、反弹末端、趋势衰竭、筑底等。
    - 关键支撑位和压力位的大致区间（例如 “支撑约在 17.5–18 元，压力在 19–19.5 元”）。
    - 是否出现缺口、放量突破/跌破、假突破、快速回杀等典型信号。
- 若本次分析包含 K 线图像，请进一步结合：
    - 分时图：简单描述当日盘中节奏（高开低走 / 低开高走 / 震荡盘整），以及成交量集中在哪些时段。
    - 5 日图：说明近几日是单边拉升、阶梯上行、反弹受阻还是震荡消化。
    - 120 日图：判断当前是大级别趋势的哪一段（例如“中期上升趋势中的第一次调整”）。
- 每个结构性判断尽量配合价格区间或量能变化，并标注 [来源：关键点分析{image_source_suffix}]。

【四、交易视角与场景拆解（From trader's perspective）】
- 从交易者的视角，拆解不同风格下的可能思路（不用给出精确买卖点，但要给出“如果…则…”的条件化判断），例如：
    - 趋势交易者：当前是否存在顺势机会？属于趋势推进期、震荡消化期还是趋势末端？需要关注哪些价格与量能条件？
    - 短线交易者：当日或未来 1〜3 日，哪些位置可能成为短线博弈的重点（前高/缺口/支撑位附近），对应的机会与风险是什么？
    - 波段/中线投资者：在当前估值与位置下，是更适合继续持有、逐步减仓还是观望？哪些条件改变会触发操作上的变化？
- 所有交易视角的判断必须是“条件化”的，而不是绝对结论，并在适当位置标注使用的数据来源（如 [来源：10D 数据 + 关键点分析]）。

【五、综合判断与结论（Conclusion）】
- 用 3〜5 行给出综合判断，包括：
    - 当前整体状态：偏多 / 偏空 / 区间震荡 / 高不确定性。
    - 支撑这一判断的 2〜3 个关键证据（至少包含 1 个数值证据 + 1 个结构性证据）。
    - 明确指出你的判断依赖哪些前提条件（例如：“假设后续几日成交量维持在均量以上，且无明显利空公告”）。
- 最后列出 2〜3 个“需要重点跟踪的变量”，例如：
    - 成交量是否能持续维持在均量以上；
    - 某个关键支撑/压力位是否被有效跌破/突破；
    - 后续公司公告或宏观/行业政策是否出现方向性变化。

【格式要求】
- 按以上五个小标题输出，不要自定义新的一级标题，便于后续机器处理和二次提炼。
- 尽量使用短句和条目式表达，每个重要判断尽量附上来源标签（如 [来源：10D 数据]）。
- 如遇数据缺失、时间跨度不足或信息矛盾，请显式说明“不确定/数据缺失/信号矛盾”，不要编造。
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
            以下数据已经过整理与标记，包含三个部分：
            1. market_data：最近 10 日市场数据（价格、换手、估值、动量），已标记关键日
            2. news_data：近 30 日相关新闻，已按优先级排序与时间分布统计
            3. kline_analysis：K线关键点分析（多周期 + 趋势判断 + 备注）

            {aggregated_json}
            """.strip()
        else:
            # 降级：如果聚合数据不可用，回退到原始拼接（向后兼容）
            aligned_json = json.dumps(getattr(ctx, "Analyst_Aligned_10D", None), ensure_ascii=False, indent=2)
            textual_context = f"""
【News】
{ctx.Raw_News}

【Tushare 10D Aligned Data (JSON)】
{aligned_json}

【Key Point Analysis】
{ctx.Raw_KeyPoint_Analysis.get("raw_text") if ctx.Raw_KeyPoint_Analysis else None}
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
                "used_sources": ["AggregatedData"] if aggregated_data else ["Raw_News", "Analyst_Aligned_10D", "Raw_KeyPoint_Analysis"],
            },
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "raw_text": result.get("text"),   # ✅ 你要的：思考过程 + 结论
            "meta": {
                "provider": result.get("provider"),
                "supports_vision": result.get("supports_vision"),
                "images_provided": result.get("images_provided", 0),
                "images_used": result.get("images_used", 0),
                "warnings": result.get("warnings", []),
            },
            "error": None,
        }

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
