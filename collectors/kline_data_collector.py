from __future__ import annotations

from typing import Any, Dict, List, Optional

from clients.tushare_client import _to_yyyymmdd
from core.schemas import Context


def _as_list(value: Any) -> List[Dict[str, Any]]:
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    return []


def _gather_warnings(*parts: Optional[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    for p in parts:
        if not isinstance(p, dict):
            continue
        w = p.get("warnings")
        if isinstance(w, list):
            out.extend([str(x) for x in w if x])
        err = p.get("error")
        if err:
            out.append(str(err))
    return out


def _clean_stk_factor_record(record: Dict[str, Any]) -> Dict[str, Any]:
    cleaned = dict(record)
    cleaned.pop("ts_code", None)
    cleaned.pop("trade_date", None)
    return cleaned


async def run_kline_data_collector(ctx: Context) -> Context:
    """Pure collector: Raw_Kline_* -> KLine_Fitting_Data.

    目标：输出结构与现有 ctx.KLine_Fitting_Data 保持一致。
    允许空值：raw 为空/缺失时也输出标准结构，并在 warnings/error 里说明。
    """

    ts_code = ctx.input.stock_code
    end_date_yyyymmdd = _to_yyyymmdd(ctx.input.end_date)

    raw_intraday = getattr(ctx, "Raw_Kline_Intraday_30min", None)
    raw_5days = getattr(ctx, "Raw_Kline_5days_1hour", None)
    raw_120d = getattr(ctx, "Raw_Kline_120days_daily", None)

    raw_factor = getattr(ctx, "Raw_Tushare_Stk_Factor_Pro_Range", None)

    intraday_records = _as_list(raw_intraday.get("records") if isinstance(raw_intraday, dict) else None)
    days_1hour_records = _as_list(raw_5days.get("records") if isinstance(raw_5days, dict) else None)
    days_120d_records = _as_list(raw_120d.get("records") if isinstance(raw_120d, dict) else None)

    # 为 120 日K线补充趋势指标（stk_factor_pro），按 trade_date 一对一匹配
    factor_status_warning: Optional[str] = None
    factor_map: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw_factor, dict):
        factor_records = _as_list(raw_factor.get("records"))
        for r in factor_records:
            td = r.get("trade_date")
            if td is None:
                continue
            td_str = str(td)
            factor_map[td_str] = _clean_stk_factor_record(r)
    elif raw_factor is not None:
        factor_status_warning = "Raw_Tushare_Stk_Factor_Pro_Range invalid"

    if days_120d_records:
        enriched_120d: List[Dict[str, Any]] = []
        missing_factor = 0
        for r in days_120d_records:
            rr = dict(r)
            td = rr.get("trade_date")
            td_str = str(td) if td is not None else ""
            factor = factor_map.get(td_str)
            rr["stk_factor_pro"] = factor if factor else None
            if factor is None:
                missing_factor += 1
            enriched_120d.append(rr)
        days_120d_records = enriched_120d

    # 优先使用 raw 中的 end_date（若存在）
    if isinstance(raw_120d, dict):
        end_date_yyyymmdd = raw_120d.get("end_date_yyyymmdd") or end_date_yyyymmdd
    elif isinstance(raw_intraday, dict):
        end_date_yyyymmdd = raw_intraday.get("end_date_yyyymmdd") or end_date_yyyymmdd

    warnings = _gather_warnings(raw_intraday, raw_5days, raw_120d)
    if not isinstance(raw_120d, dict):
        warnings.append("Raw_Kline_120days_daily missing")
    if not isinstance(raw_intraday, dict):
        warnings.append("Raw_Kline_Intraday_30min missing")
    if not isinstance(raw_5days, dict):
        warnings.append("Raw_Kline_5days_1hour missing")

    if factor_status_warning:
        warnings.append(factor_status_warning)

    if isinstance(raw_factor, dict):
        if days_120d_records:
            missing = sum(1 for r in days_120d_records if r.get("stk_factor_pro") is None)
            if missing > 0:
                warnings.append(f"stk_factor_pro missing for {missing}/{len(days_120d_records)} trade_dates")
    elif raw_factor is None:
        warnings.append("Raw_Tushare_Stk_Factor_Pro_Range missing")

    # 兼容旧结构：确保三个分段都存在
    intraday_trade_date = end_date_yyyymmdd
    if isinstance(raw_intraday, dict):
        intraday_trade_date = raw_intraday.get("trade_date") or intraday_trade_date

    start_5d = None
    if isinstance(raw_5days, dict):
        start_5d = raw_5days.get("start_date")

    start_120d = None
    if isinstance(raw_120d, dict):
        start_120d = raw_120d.get("start_date")

    ctx.KLine_Fitting_Data = {
        "schema_version": "1.0",
        "ts_code": ts_code,
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "intraday_30min": {
            "trade_date": intraday_trade_date,
            "freq": "30min",
            "count": len(intraday_records),
            "records": intraday_records,
        },
        "5days_1hour": {
            "start_date": start_5d,
            "end_date": end_date_yyyymmdd,
            "freq": "60min",
            "count": len(days_1hour_records),
            "records": days_1hour_records,
        },
        "120days_daily": {
            "start_date": start_120d,
            "end_date": end_date_yyyymmdd,
            "freq": "daily",
            "count": len(days_120d_records),
            "records": days_120d_records,
        },
        "warnings": warnings,
    }

    return ctx
