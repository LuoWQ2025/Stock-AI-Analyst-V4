# core/orchestrator.py
from __future__ import annotations
import asyncio
from core.schemas import Context
from agents.kline_keypoints_agent import run_kline_keypoints_agent
from collectors.tushare_collector import run_tushare_collector
from collectors.rss_news_collector import run_rss_news_collector
from agents.analyst_agent import run_analyst_agent
from agents.compliance_agent import run_compliance_agent


async def _safe_run(name: str, coro, ctx: Context) -> Context:
    try:
        return await coro
    except Exception as e:
        ctx.errors.append(f"[{name}] {type(e).__name__}: {e}")
        return ctx


async def run_pipeline(ctx: Context) -> Context:
    # 第二步：三路并行（关键点 / tushare / news）
    tasks = [
        _safe_run("kline_keypoints", run_kline_keypoints_agent(ctx), ctx),
        _safe_run("tushare", run_tushare_collector(ctx), ctx),
        _safe_run("rss_news", run_rss_news_collector(ctx), ctx),
    ]
    # gather 之后 ctx 已被各模块写入结果（同一个 ctx 对象）
    await asyncio.gather(*tasks)

    # 第三步：分析师
    ctx = await _safe_run("analyst", run_analyst_agent(ctx), ctx)

    # 第四步：合规
    ctx = await _safe_run("compliance", run_compliance_agent(ctx), ctx)

    return ctx
