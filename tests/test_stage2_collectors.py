from __future__ import annotations

from collectors.core_data_collector import run_core_data_collector
from collectors.kline_data_collector import run_kline_data_collector
from core.schemas import Context, InputPayload


def _payload() -> InputPayload:
    return InputPayload(stock_name="测试", stock_code="600519.SH", end_date="20260113")


def test_core_data_collector_structure():
    ctx = Context(input=_payload())

    ctx.Raw_Tushare_Daily_Basic_Range = {
        "schema_version": "1.0",
        "api_name": "daily_basic",
        "ts_code": "600519.SH",
        "end_date_input": "20260113",
        "end_date_yyyymmdd": "20260113",
        "request_params": {"lookback_calendar_days": 25, "max_trading_days": 14},
        "fields": "x",
        "count": 2,
        "records": [
            {"ts_code": "600519.SH", "trade_date": "20260110", "close": 1, "turnover_rate": 0.1},
            {"ts_code": "600519.SH", "trade_date": "20260113", "close": 2, "turnover_rate_f": 0.2},
        ],
    }

    ctx.Raw_Tushare_Stk_Factor_Pro_Range = {
        "schema_version": "1.0",
        "api_name": "stk_factor_pro",
        "ts_code": "600519.SH",
        "end_date_input": "20260113",
        "end_date_yyyymmdd": "20260113",
        "request_params": {"lookback_calendar_days": 25, "max_trading_days": 14},
        "fields": "x",
        "count": 1,
        "records": [
            {"ts_code": "600519.SH", "trade_date": "20260113", "ma_qfq_20": 10},
        ],
    }

    ctx = __import__("asyncio").run(run_core_data_collector(ctx))

    aligned = ctx.Analyst_Aligned_10D
    assert isinstance(aligned, dict)
    assert aligned.get("schema_version") == "1.0"
    assert aligned.get("end_date_yyyymmdd") == "20260113"

    trade_dates = aligned.get("trade_dates")
    assert trade_dates == sorted(trade_dates)
    assert len(trade_dates) == 2

    rows = aligned.get("rows")
    assert isinstance(rows, list)
    assert rows[0]["trade_date"] == "20260110"
    assert "ts_code" not in rows[0]["daily_basic"]


def test_kline_data_collector_structure():
    ctx = Context(input=_payload())

    ctx.Raw_Kline_Intraday_30min = {
        "schema_version": "1.0",
        "ts_code": "600519.SH",
        "end_date_yyyymmdd": "20260113",
        "trade_date": "20260113",
        "freq": "30min",
        "count": 1,
        "records": [{"open": 1, "close": 2, "vol": 3, "trade_time": "10:00"}],
        "warnings": [],
    }

    ctx.Raw_Kline_5days_1hour = {
        "schema_version": "1.0",
        "ts_code": "600519.SH",
        "end_date_yyyymmdd": "20260113",
        "start_date": "20260103",
        "end_date": "20260113",
        "freq": "60min",
        "count": 0,
        "records": [],
        "warnings": ["empty"],
    }

    ctx.Raw_Kline_120days_daily = {
        "schema_version": "1.0",
        "ts_code": "600519.SH",
        "end_date_yyyymmdd": "20260113",
        "start_date": "20250717",
        "end_date": "20260113",
        "freq": "daily",
        "count": 2,
        "records": [
            {"trade_date": "20260110", "close": 1},
            {"trade_date": "20260113", "close": 2},
        ],
        "warnings": [],
    }

    ctx.Raw_Tushare_Stk_Factor_Pro_Range = {
        "schema_version": "1.0",
        "api_name": "stk_factor_pro",
        "ts_code": "600519.SH",
        "end_date_input": "20260113",
        "end_date_yyyymmdd": "20260113",
        "request_params": {"start_date": "20250717", "end_date": "20260113", "lookback_calendar_days": 180, "max_trading_days": 14},
        "fields": "x",
        "count": 1,
        "records": [
            {"ts_code": "600519.SH", "trade_date": "20260113", "ma_qfq_20": 10},
        ],
    }

    ctx = __import__("asyncio").run(run_kline_data_collector(ctx))

    fitting = ctx.KLine_Fitting_Data
    assert isinstance(fitting, dict)
    assert fitting.get("schema_version") == "1.0"

    assert fitting["intraday_30min"]["count"] == 1
    assert fitting["5days_1hour"]["count"] == 0
    assert fitting["120days_daily"]["count"] == 2

    days120 = fitting["120days_daily"]["records"]
    assert days120[0].get("stk_factor_pro") is None
    assert isinstance(days120[1].get("stk_factor_pro"), dict)
    assert days120[1]["stk_factor_pro"].get("ma_qfq_20") == 10

    assert isinstance(fitting.get("warnings"), list)
