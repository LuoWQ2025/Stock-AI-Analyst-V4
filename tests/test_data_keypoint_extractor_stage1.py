from __future__ import annotations

import asyncio
from typing import Dict, List

import pytest

from core.schemas import Context, InputPayload
from extractors.data_keypoint_extractor import run_data_keypoint_extractor


def _mk_daily_records(n: int, start_trade_date: int = 20260101) -> List[Dict]:
    records: List[Dict] = []
    price = 10.0
    for i in range(n):
        trade_date = str(start_trade_date + i)
        price += 0.05
        records.append(
            {
                "trade_date": trade_date,
                "open": price - 0.10,
                "high": price + 0.20,
                "low": price - 0.30,
                "close": price,
                "vol": 1000 + i * 10,
                "stk_factor_pro": None,
            }
        )
    return records


def _mk_ctx_with_fitting(daily_n: int) -> Context:
    payload = InputPayload(stock_name="测试股票", stock_code="000001.SZ", end_date="20260114")
    ctx = Context(input=payload)
    ctx.KLine_Fitting_Data = {
        "schema_version": "1.0",
        "ts_code": payload.stock_code,
        "end_date_yyyymmdd": "20260114",
        "intraday_30min": {"freq": "30min", "count": 0, "records": []},
        "5days_1hour": {"freq": "60min", "count": 0, "records": []},
        "120days_daily": {"freq": "daily", "count": daily_n, "records": _mk_daily_records(daily_n)},
        "warnings": [],
    }
    return ctx


@pytest.mark.asyncio
async def test_stage1_normal_output_shape() -> None:
    ctx = _mk_ctx_with_fitting(120)
    ctx = await run_data_keypoint_extractor(ctx)

    out = ctx.KLineDataKeyPoints
    assert isinstance(out, dict)
    assert out.get("schema_version") in ("2.0", "2.1", "3.0", "3.1")
    assert out.get("source") == "data_keypoint_extractor"
    assert out.get("end_date_yyyymmdd") == "20260114"

    assert isinstance(out.get("thresholds_used"), dict)
    assert isinstance(out.get("data_quality_log"), dict)

    daily_block = out.get("daily_trend_block")
    assert isinstance(daily_block, dict)
    assert "core_metrics" in daily_block
    assert "derived_signals" in daily_block

    # Stage2 blocks should exist (may be empty depending on input)
    assert isinstance(out.get("short_term_block"), dict)
    assert isinstance(out.get("intraday_block"), dict)

    ai_compact = out.get("ai_compact")
    assert isinstance(ai_compact, dict)
    assert ai_compact.get("schema_version") == "1.0"
    assert isinstance(ai_compact.get("daily"), dict)
    assert isinstance(ai_compact.get("short_term"), dict)
    assert isinstance(ai_compact.get("intraday"), dict)
    assert isinstance(ai_compact.get("global_tags_zh"), list)

    # summary_zh should always be str (empty string when missing)
    daily_summary = (ai_compact.get("daily") or {}).get("summary_zh")
    assert isinstance(daily_summary, dict)
    assert isinstance(daily_summary.get("trend"), str)
    assert isinstance(daily_summary.get("volume"), str)
    assert isinstance(daily_summary.get("risk"), str)


@pytest.mark.asyncio
async def test_stage1_missing_input_returns_error_skeleton() -> None:
    payload = InputPayload(stock_name="测试股票", stock_code="000001.SZ", end_date="20260114")
    ctx = Context(input=payload)

    ctx = await run_data_keypoint_extractor(ctx)
    out = ctx.KLineDataKeyPoints
    assert isinstance(out, dict)
    assert out.get("schema_version") in ("2.0", "2.1", "3.0", "3.1")
    assert out.get("error")
    assert isinstance(out.get("daily_trend_block"), dict)

    ai_compact = out.get("ai_compact")
    assert isinstance(ai_compact, dict)
    assert ai_compact.get("schema_version") == "1.0"
    assert isinstance(ai_compact.get("daily"), dict)
    assert isinstance(ai_compact.get("short_term"), dict)
    assert isinstance(ai_compact.get("intraday"), dict)
    assert isinstance(ai_compact.get("global_tags_zh"), list)

    daily_summary = (ai_compact.get("daily") or {}).get("summary_zh")
    assert isinstance(daily_summary, dict)
    assert isinstance(daily_summary.get("trend"), str)
    assert isinstance(daily_summary.get("volume"), str)
    assert isinstance(daily_summary.get("risk"), str)


@pytest.mark.asyncio
async def test_stage1_insufficient_daily_data_still_structured() -> None:
    ctx = _mk_ctx_with_fitting(10)
    ctx = await run_data_keypoint_extractor(ctx)

    out = ctx.KLineDataKeyPoints
    assert isinstance(out, dict)
    daily_block = out.get("daily_trend_block")
    assert isinstance(daily_block, dict)

    core = daily_block.get("core_metrics")
    assert isinstance(core, dict)
    assert core.get("n_days") == 10

    explanations = daily_block.get("explanations")
    assert explanations is None

    ai_compact = out.get("ai_compact")
    assert isinstance(ai_compact, dict)
    daily_summary = (ai_compact.get("daily") or {}).get("summary_zh")
    assert isinstance(daily_summary, dict)
    assert isinstance(daily_summary.get("trend"), str)


@pytest.mark.asyncio
async def test_intraday_gap_uses_previous_trading_day_close() -> None:
    """Regression: when daily includes end_date, prev_close must be prior trading day close.

    Example:
    - prev trading day close = 100
    - end_date close = 110 (included in daily)
    - intraday first open = 105
    Correct gap is +5% (GapUp_Large), not -4.55% (GapDown_Large).
    """

    payload = InputPayload(stock_name="测试股票", stock_code="000001.SZ", end_date="20260114")
    ctx = Context(input=payload)
    ctx.KLine_Fitting_Data = {
        "schema_version": "1.0",
        "ts_code": payload.stock_code,
        "end_date_yyyymmdd": "20260114",
        "intraday_30min": {
            "trade_date": "20260114",
            "freq": "30min",
            "count": 1,
            "records": [
                {
                    "trade_time": "09:30",
                    "open": 105.0,
                    "high": 106.0,
                    "low": 104.0,
                    "close": 106.0,
                    "vol": 1000,
                }
            ],
        },
        "5days_1hour": {"freq": "60min", "count": 0, "records": []},
        "120days_daily": {
            "freq": "daily",
            "count": 2,
            "records": [
                {"trade_date": "20260113", "close": 100.0, "open": 100.0, "high": 101.0, "low": 99.0, "vol": 1000, "stk_factor_pro": None},
                {"trade_date": "20260114", "close": 110.0, "open": 109.0, "high": 111.0, "low": 108.0, "vol": 1000, "stk_factor_pro": None},
            ],
        },
        "warnings": [],
    }

    ctx = await run_data_keypoint_extractor(ctx)
    out = ctx.KLineDataKeyPoints

    intraday = out.get("intraday_block") or {}
    core = intraday.get("core_metrics") or {}
    sig = intraday.get("derived_signals") or {}

    assert core.get("prev_close") == 100.0
    assert sig.get("gap_type") == "GapUp_Large"
