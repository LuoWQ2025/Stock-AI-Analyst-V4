# core/orchestrator.py
from __future__ import annotations
import asyncio
from core.schemas import Context
from agents.kline_keypoints_agent import run_kline_keypoints_agent
from collectors.tushare_collector import run_tushare_collector
from collectors.rss_news_collector import run_rss_news_collector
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

    # PR-2 新增：第二阶段串行提取硬证据（纯 Python，很快）
    ctx = await _safe_run("data_keypoint_extractor", run_data_keypoint_extractor(ctx), ctx)

    # PR-2 调整：第三阶段串行跑 keypoint（后续 PR-3 会让它消费 KLineDataKeyPoints）
    ctx = await _safe_run("kline_keypoints", run_kline_keypoints_agent(ctx), ctx)

    # PR-5 新增：第四阶段串行聚合数据（标准化三个数据源）
    ctx = await _safe_run("data_aggregator", run_data_aggregator(ctx), ctx)

    # 第五阶段：分析师（消费聚合后的 AggregatedData）
    ctx = await _safe_run("analyst", run_analyst_agent(ctx), ctx)

    # 第六阶段：合规
    ctx = await _safe_run("compliance", run_compliance_agent(ctx), ctx)

    return ctx
