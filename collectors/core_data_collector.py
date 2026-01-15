from __future__ import annotations

from typing import Any, Dict, List

from clients.tushare_client import _to_yyyymmdd
from core.schemas import Context


def _clean_daily_basic(record: Dict[str, Any]) -> Dict[str, Any]:
    cleaned = dict(record)
    cleaned.pop("ts_code", None)
    cleaned.pop("turnover_rate", None)
    cleaned.pop("turnover_rate_f", None)
    return cleaned


def _clean_stk_factor(record: Dict[str, Any]) -> Dict[str, Any]:
    cleaned = dict(record)
    cleaned.pop("ts_code", None)
    return cleaned


async def run_core_data_collector(ctx: Context) -> Context:
    """Pure collector: Raw_Tushare_*_Range -> Analyst_Aligned_10D.

    输入：
      - ctx.Raw_Tushare_Daily_Basic_Range
      - ctx.Raw_Tushare_Stk_Factor_Pro_Range

    输出：
      - ctx.Analyst_Aligned_10D（结构保持与现有一致）

    允许空值：当 raw 缺失/错误时，也输出标准结构，避免下游崩溃。
    """

    ts_code = ctx.input.stock_code
    end_date_yyyymmdd = _to_yyyymmdd(ctx.input.end_date)

    basic_raw = getattr(ctx, "Raw_Tushare_Daily_Basic_Range", None)
    factor_raw = getattr(ctx, "Raw_Tushare_Stk_Factor_Pro_Range", None)

    basic_records: List[Dict[str, Any]] = []
    factor_records: List[Dict[str, Any]] = []

    max_trading_days = int(getattr(ctx.input, "tushare_lookback_trading_days", 14) or 14)
    lookback_calendar_days = 25

    warnings: List[str] = []

    if isinstance(basic_raw, dict):
        end_date_yyyymmdd = basic_raw.get("end_date_yyyymmdd") or end_date_yyyymmdd
        rp = basic_raw.get("request_params")
        if isinstance(rp, dict):
            lookback_calendar_days = int(rp.get("lookback_calendar_days") or lookback_calendar_days)
            max_trading_days = int(rp.get("max_trading_days") or max_trading_days)
        recs = basic_raw.get("records")
        if isinstance(recs, list):
            basic_records = [r for r in recs if isinstance(r, dict)]
        if basic_raw.get("error"):
            warnings.append(f"daily_basic: {basic_raw.get('error')}")
    else:
        warnings.append("daily_basic raw missing")

    if isinstance(factor_raw, dict):
        rp = factor_raw.get("request_params")
        if isinstance(rp, dict):
            max_trading_days = int(rp.get("max_trading_days") or max_trading_days)
        recs = factor_raw.get("records")
        if isinstance(recs, list):
            factor_records = [r for r in recs if isinstance(r, dict)]
        if factor_raw.get("error"):
            warnings.append(f"stk_factor_pro: {factor_raw.get('error')}")
    else:
        warnings.append("stk_factor_pro raw missing")

    factor_map = {r.get("trade_date"): r for r in factor_records if r.get("trade_date")}

    rows: List[Dict[str, Any]] = []
    trade_dates: List[str] = []

    for record in basic_records:
        td = record.get("trade_date")
        if not td:
            continue
        trade_dates.append(td)

        daily_basic_clean = _clean_daily_basic(record)

        factor = factor_map.get(td)
        factor_clean = _clean_stk_factor(factor) if isinstance(factor, dict) else None

        rows.append(
            {
                "trade_date": td,
                "daily_basic": daily_basic_clean,
                "stk_factor_pro": factor_clean,
            }
        )

    rows.sort(key=lambda x: x.get("trade_date", ""))
    trade_dates_sorted = sorted(set(trade_dates))

    if len(trade_dates_sorted) < max_trading_days:
        warnings.append("获取信息不足10条")

    ctx.Analyst_Aligned_10D = {
        "schema_version": "1.0",
        "ts_code": ts_code,
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "lookback_calendar_days": lookback_calendar_days,
        "max_trading_days": max_trading_days,
        "basis": "daily_basic",
        "trade_dates": trade_dates_sorted,
        "rows": rows,
        "warnings": warnings,
    }

    return ctx
