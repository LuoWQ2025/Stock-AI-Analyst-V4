"""core/aggregator.py

阶段5收口：极简聚合器。

目标：只做“打包”，不做统计/解析/回退。
把 Phase C 需要给分析师 Agent 的关键输入按 4 块封装进 ctx.AggregatedData。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

from core.schemas import Context


async def run_data_aggregator(ctx: Context) -> Context:
    """Aggregate data for AnalystAgent.

    Inputs (may be None):
    - ctx.KLineDataKeyPoints
      - ctx.Analyst_Aligned_10D
      - ctx.Collected_News
      - ctx.Collected_Other_Data

    Output:
      - ctx.AggregatedData
    """

    try:
        blocks: Dict[str, Any] = {
            "KLineDataKeyPoints": getattr(ctx, "KLineDataKeyPoints", None),
            "Analyst_Aligned_10D": getattr(ctx, "Analyst_Aligned_10D", None),
            "Collected_News": getattr(ctx, "Collected_News", None),
            "Collected_Other_Data": getattr(ctx, "Collected_Other_Data", None),
        }

        warnings: List[str] = []
        for key, value in blocks.items():
            if value is None:
                warnings.append(f"missing_block: {key}")

        ctx.AggregatedData = {
            "schema_version": "1.0",
            "aggregated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "stock_info": {
                "name": ctx.input.stock_name,
                "code": ctx.input.stock_code,
                "end_date": ctx.input.end_date,
            },
            "blocks": blocks,
            "warnings": warnings,
        }
    except Exception as e:
        ctx.AggregatedData = {
            "schema_version": "1.0",
            "aggregated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "stock_info": {
                "name": ctx.input.stock_name,
                "code": ctx.input.stock_code,
                "end_date": ctx.input.end_date,
            },
            "blocks": {},
            "warnings": [],
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[data_aggregator] {type(e).__name__}: {e}")

    return ctx
