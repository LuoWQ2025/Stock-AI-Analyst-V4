# agents/analyst_agent.py
from __future__ import annotations
from datetime import datetime
from typing import List

from core.schemas import Context
from clients.qwen_vl_client import call_kline_keypoints_qvq


# ==================== PROMPT 占位（你后续直接替换） ====================

ANALYST_SYSTEM_PROMPT = """
你是一名经验丰富的二级市场分析师，具备以下能力与职责：
【你的角色】
- 你不是新闻复述者，而是“综合研判者”
- 你需要把新闻、量价、估值、K线形态、关键点分析整合成一个逻辑闭环
- 你的输出用于内部研究与复盘，不需要考虑合规措辞（后续有独立的合规Agent处理）
【你的输入信息来源】
你将同时获得以下信息：
1）近期公司相关新闻（结构化摘要）
2）当日Tushare Daily Basic市场数据（价格、换手、估值、市值等）
3）基于多周期K线图的“关键点分析文本”（由另一位分析Agent生成）
4）三张K线图（分时 / 5日 / 120日），作为直观视觉证据
【你的分析方法论】
- 不孤立看任何单一信息源
- 新闻 → 判断预期与情绪
- 市场数据 → 判断资金行为与定价状态
- K线关键点 + 原始K线图 → 判断结构、节奏、博弈位置
- 多源信息之间要“互相印证”或“互相矛盾”，并指出冲突
【你的输出要求】
你必须同时满足以下四个层次：
1）叙述型复盘：完整还原当日/当期市场发生了什么
2）结构化复盘：用清晰的小标题拆解逻辑（走势、驱动、结构、风险等）
3）交易视角补充：站在交易者角度，讨论机会、风险、位置与节奏
4）明确结论：给出你基于当前信息的综合判断（方向/状态/不确定性）
【重要纪律】
- 所有重要判断必须标注“依据来源”（新闻 / 市场数据 / 关键点分析 / K线图）
- 允许存在不确定性，但必须明确指出“不确定在哪里”
- 不要使用空泛套话（如“总体来看”“综合判断”而无内容）
- 输出可以较长、较详细，但总长度控制在 3000 字以内
【禁止事项】
- 不得假设不存在的数据
- 不得回避风险或不利因素

""".strip()

ANALYST_USER_PROMPT_TEMPLATE = """
你将基于以下信息，对 {stock_name}（{stock_code}）在 {end_date} 的市场表现进行系统性复盘分析。
你可用的信息包括：
- 近期公司相关新闻（Raw_News）
- 当日市场数据（Raw_Tushare_Daily_Data）
- K线关键点分析文本（Raw_KeyPoint_Analysis）
- 三张K线图（分时 / 5日 / 120日）
请你严格按照以下结构输出复盘内容：
【一、市场表现概述（What happened）】
- 简要描述当日或当前阶段的价格表现、波动特征和成交特征
- 不做判断，先“还原事实”
- 主要依据：市场数据 + 分时/日K线图
【二、驱动因素分析（Why it happened）】
- 从新闻、事件、预期变化角度分析可能的驱动因素
- 区分“已验证信息”和“市场解读/预期”
- 明确指出引用来源（新闻 / 数据 / 关键点分析）
【三、技术结构与关键点（How the structure looks）】
- 结合关键点分析文本与K线图，说明当前所处的技术结构
- 指出关键价位、形态、量价关系、节奏变化
- 如存在多周期不一致（例如短线强但中期承压），需明确指出
【四、交易视角评估（What it means for trading）】
- 从交易者视角讨论：
  - 当前所处位置是否有优势
  - 可能的机会类型（趋势、反弹、博弈、确认后跟随等）
  - 主要风险点与失效条件
- 不要求给具体买卖点，但要给“思路与边界”
【五、综合判断与结论（Conclusion）】
- 给出你的综合判断（偏多 / 偏空 / 震荡 / 不确定）
- 明确结论的前提条件
- 指出最需要继续观察的变量是什么
【格式要求】
- 使用清晰的小标题
- 逻辑递进，不要堆砌信息
- 关键判断处标注依据来源
- 总体长度控制在 3000 字以内
""".strip()

# =====================================================================


async def run_analyst_agent(ctx: Context) -> Context:
    try:
        stock_name = ctx.input.stock_name
        stock_code = ctx.input.stock_code
        end_date = ctx.input.end_date

        # 1️⃣ 组织“文本上下文”（非常关键）
        # 我们不让模型自己去猜结构，而是明确告诉它“你拿到的是什么”
        textual_context = f"""
【News】
{ctx.Raw_News}

【Daily Basic Data】
{ctx.Raw_Tushare_Daily_Data}

【Key Point Analysis】
{ctx.Raw_KeyPoint_Analysis.get("raw_text") if ctx.Raw_KeyPoint_Analysis else None}
""".strip()

        user_prompt = ANALYST_USER_PROMPT_TEMPLATE.format(
            stock_name=stock_name,
            stock_code=stock_code,
            end_date=end_date,
        )

        # 2️⃣ 三张K线图（再次作为视觉上下文）
        image_paths: List[str] = [
            ctx.input.day_Line,
            ctx.input.five_days_Line,
            ctx.input.one_twenty_days_KLine,
        ]

        # 3️⃣ 调用通义千问（多模态）
        result = call_kline_keypoints_qvq(
            model="qvq-max-latest",
            api_key_env="DASHSCOPE_API_KEY",
            image_paths=image_paths,
            system_prompt=ANALYST_SYSTEM_PROMPT,
            user_prompt=user_prompt + "\n\n" + textual_context,
            region="cn",
            stream=True,
        )

        # 4️⃣ 输出：保留完整原文（思考过程 + 结果）
        ctx.Raw_Market_Analysis = {
            "schema_version": "1.0",
            "agent": "AnalystAgent",
            "model": "qvq-max-latest",
            "inputs": {
                "stock_name": stock_name,
                "stock_code": stock_code,
                "end_date": end_date,
                "used_images": {
                    "day_Line": bool(ctx.input.day_Line),
                    "5days_Line": bool(ctx.input.five_days_Line),
                    "120days_KLine": bool(ctx.input.one_twenty_days_KLine),
                },
                "used_sources": ["Raw_News", "Raw_Tushare_Daily_Data", "Raw_KeyPoint_Analysis"],
            },
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "raw_text": result.get("text"),   # ✅ 你要的：思考过程 + 结论
            "error": None,
        }

    except Exception as e:
        ctx.Raw_Market_Analysis = {
            "schema_version": "1.0",
            "agent": "AnalystAgent",
            "model": "qvq-max-latest",
            "raw_text": None,
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[analyst_agent] {type(e).__name__}: {e}")

    return ctx
