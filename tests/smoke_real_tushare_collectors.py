from __future__ import annotations

import argparse
import asyncio
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from collectors.core_data_collector import run_core_data_collector
from collectors.kline_data_collector import run_kline_data_collector
from collectors.tushare_collector import DAILY_BASIC_FIELDS, STK_FACTOR_PRO_FIELDS, run_tushare_collector
from core.schemas import Context, InputPayload


def _safe_get(d: Any, *keys: str, default: Any = None) -> Any:
    cur = d
    for k in keys:
        if not isinstance(cur, dict):
            return default
        cur = cur.get(k)
    return cur if cur is not None else default


def _as_list(value: Any) -> List[Dict[str, Any]]:
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    return []


def _print_summary(ctx: Context) -> None:
    print("\n========== Fields (Constants) ==========")
    print(f"DAILY_BASIC_FIELDS: {DAILY_BASIC_FIELDS}")
    print(f"STK_FACTOR_PRO_FIELDS: {STK_FACTOR_PRO_FIELDS}")

    print("\n========== Raw Tushare ==========")
    raw_basic = getattr(ctx, "Raw_Tushare_Daily_Basic_Range", None)
    raw_factor = getattr(ctx, "Raw_Tushare_Stk_Factor_Pro_Range", None)

    print(f"Raw_Tushare_Daily_Basic_Range.count = {_safe_get(raw_basic, 'count', default=None)}")
    print(f"Raw_Tushare_Daily_Basic_Range.fields matches = {_safe_get(raw_basic, 'fields') == DAILY_BASIC_FIELDS}")
    print(f"Raw_Tushare_Stk_Factor_Pro_Range.count = {_safe_get(raw_factor, 'count', default=None)}")
    print(f"Raw_Tushare_Stk_Factor_Pro_Range.fields matches = {_safe_get(raw_factor, 'fields') == STK_FACTOR_PRO_FIELDS}")
    print(f"Raw_Tushare_Stk_Factor_Pro_Range.request_params.start_date = {_safe_get(raw_factor, 'request_params', 'start_date', default=None)}")
    print(f"Raw_Tushare_Stk_Factor_Pro_Range.request_params.lookback_calendar_days = {_safe_get(raw_factor, 'request_params', 'lookback_calendar_days', default=None)}")

    print("\n========== Raw Klines ==========")
    raw_30m = getattr(ctx, "Raw_Kline_Intraday_30min", None)
    raw_1h = getattr(ctx, "Raw_Kline_5days_1hour", None)
    raw_120d = getattr(ctx, "Raw_Kline_120days_daily", None)

    print(f"Raw_Kline_Intraday_30min.count = {_safe_get(raw_30m, 'count', default=None)}")
    print(f"Raw_Kline_5days_1hour.count = {_safe_get(raw_1h, 'count', default=None)}")
    print(f"Raw_Kline_120days_daily.count = {_safe_get(raw_120d, 'count', default=None)}")

    print("\n========== Phase B Outputs ==========")
    aligned = getattr(ctx, "Analyst_Aligned_10D", None)
    fitting = getattr(ctx, "KLine_Fitting_Data", None)

    print(f"Analyst_Aligned_10D.trade_dates = {len(_safe_get(aligned, 'trade_dates', default=[]))}")
    print(f"Analyst_Aligned_10D.rows = {len(_safe_get(aligned, 'rows', default=[]))}")

    days120_records = _as_list(_safe_get(fitting, '120days_daily', 'records', default=[]))
    print(f"KLine_Fitting_Data.120days_daily.count = {_safe_get(fitting, '120days_daily', 'count', default=None)}")
    print(f"KLine_Fitting_Data.120days_daily.records = {len(days120_records)}")

    # Check factor merge coverage
    if days120_records:
        merged = sum(1 for r in days120_records if isinstance(r.get('stk_factor_pro'), dict) and len(r.get('stk_factor_pro') or {}) > 0)
        print(f"KLine_Fitting_Data.120days_daily.stk_factor_pro merged = {merged}/{len(days120_records)}")

        last = days120_records[-1]
        print("\n--- Sample last 120d record ---")
        print({
            'trade_date': last.get('trade_date'),
            'close': last.get('close'),
            'stk_factor_pro_keys': sorted(list((last.get('stk_factor_pro') or {}).keys())) if isinstance(last.get('stk_factor_pro'), dict) else None,
        })

    warnings = _safe_get(fitting, 'warnings', default=[])
    if isinstance(warnings, list) and warnings:
        print("\n--- KLine_Fitting_Data.warnings (first 10) ---")
        for w in warnings[:10]:
            print(f"- {w}")

    if ctx.errors:
        print("\n========== ctx.errors ==========")
        for e in ctx.errors:
            print(f"- {e}")


async def _run(payload: InputPayload) -> Context:
    ctx = Context(input=payload)

    # Phase A: real Tushare calls (includes raw klines + daily_basic + stk_factor_pro)
    ctx = await run_tushare_collector(ctx)

    # Phase B: pure collectors
    ctx = await run_core_data_collector(ctx)
    ctx = await run_kline_data_collector(ctx)

    return ctx


def main() -> None:
    load_dotenv()

    p = argparse.ArgumentParser(description="Real Tushare smoke test: Raw + Core_Data_Collector + KLine_Data_Collector")
    p.add_argument("--stock_name", required=True)
    p.add_argument("--stock_code", required=True)
    p.add_argument("--end_date", required=True)
    p.add_argument("--model_profile", default="deepseek-chat")
    args = p.parse_args()

    payload = InputPayload(
        stock_name=args.stock_name,
        stock_code=args.stock_code,
        end_date=args.end_date,
        model_profile=args.model_profile,
    )

    ctx = asyncio.run(_run(payload))
    _print_summary(ctx)


if __name__ == "__main__":
    main()
