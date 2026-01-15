# core/orchestrator.py
from __future__ import annotations
import asyncio
from core.schemas import Context
from collectors.tushare_collector import run_tushare_collector
from collectors.rss_news_collector import run_rss_news_collector
from collectors.core_data_collector import run_core_data_collector
from collectors.kline_data_collector import run_kline_data_collector
from collectors.news_collector import run_news_collector
from collectors.other_data_collector import run_other_data_collector
from extractors.data_keypoint_extractor import run_data_keypoint_extractor  # PR-2 新增
from core.aggregator import run_data_aggregator  # PR-5 新增：数据聚合器
from agents.analyst_agent import run_analyst_agent
from agents.compliance_agent import run_compliance_agent


async def _safe_run(name: str, coro, ctx: Context) -> Context:
    try:
        return await coro
    except Exception as e:
        ctx.errors.append(f"[{name}] {type(e).__name__}: {e}")
        return ctx


async def run_pipeline(ctx: Context) -> Context:
    # PR-2 调整：第一阶段并行拉取数据（tushare + news）
    # keypoint 挪到后面（因为它后续会消费 KLineDataKeyPoints）
    tasks = [
        _safe_run("tushare", run_tushare_collector(ctx), ctx),
        _safe_run("rss_news", run_rss_news_collector(ctx), ctx),
    ]
    await asyncio.gather(*tasks)

    # Stage5：Phase B 并行（纯加工，各写各字段，避免互相覆盖）
    phase_b_tasks = [
        _safe_run("core_data_collector", run_core_data_collector(ctx), ctx),
        _safe_run("kline_data_collector", run_kline_data_collector(ctx), ctx),
        _safe_run("news_collector", run_news_collector(ctx), ctx),
        _safe_run("other_data_collector", run_other_data_collector(ctx), ctx),
    ]
    await asyncio.gather(*phase_b_tasks)

    # PR-2 新增：第二阶段串行提取硬证据（纯 Python，很快）
    ctx = await _safe_run("data_keypoint_extractor", run_data_keypoint_extractor(ctx), ctx)

    # PR-5 新增：第四阶段串行聚合数据（标准化三个数据源）
    ctx = await _safe_run("data_aggregator", run_data_aggregator(ctx), ctx)

    # 第五阶段：分析师（消费聚合后的 AggregatedData）
    ctx = await _safe_run("analyst", run_analyst_agent(ctx), ctx)

    # 第六阶段：合规
    ctx = await _safe_run("compliance", run_compliance_agent(ctx), ctx)

    return ctx
