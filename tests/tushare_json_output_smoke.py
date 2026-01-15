from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from dotenv import load_dotenv


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


# Ensure imports work when executed as a script: `python tests/xxx.py`
sys.path.insert(0, str(_project_root()))


from core.io_utils import save_json  # noqa: E402
from core.schemas import Context, InputPayload  # noqa: E402
from collectors.tushare_collector import run_tushare_collector  # noqa: E402
from collectors.core_data_collector import run_core_data_collector  # noqa: E402
from collectors.kline_data_collector import run_kline_data_collector  # noqa: E402
from collectors.news_collector import run_news_collector  # noqa: E402
from collectors.other_data_collector import run_other_data_collector  # noqa: E402


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _safe_minimal_error_payload(*, error: str, stock_code: str, end_date: str) -> Dict[str, Any]:
    return {
        "error": error,
        "input": {"stock_code": stock_code, "end_date": end_date},
    }


async def _main_async() -> int:
    load_dotenv()  # default: repo-root .env

    p = argparse.ArgumentParser(description="Smoke test: Tushare range + aligned outputs")
    p.add_argument("--stock_name", required=True)
    p.add_argument("--stock_code", required=True)
    p.add_argument("--end_date", required=True, help="YYYY-MM-DD or YYYYMMDD")
    p.add_argument("--model_profile", default="qwen-qvq", help="model profile name (e.g. deepseek-chat)")
    p.add_argument("--phase", choices=["A", "AB"], default="AB", help="A=raw only, AB=raw + phase-b collectors")
    p.add_argument("--lookback_days", type=int, default=14, help="trading days to keep")
    p.add_argument("--flash_lookback_days", type=int, default=30, help="flash news lookback (calendar days)")
    p.add_argument("--out_dir", default="outputs/tushare_test")

    args = p.parse_args()

    out_dir = _project_root() / args.out_dir
    stamp = _timestamp()

    payload = InputPayload(
        stock_name=args.stock_name,
        stock_code=args.stock_code,
        end_date=args.end_date,
        model_profile=args.model_profile,
        tushare_lookback_trading_days=args.lookback_days,
        tushare_flash_news_lookback_days=args.flash_lookback_days,
    )
    ctx = Context(input=payload)

    try:
        await run_tushare_collector(ctx)
        if args.phase == "AB":
            await run_core_data_collector(ctx)
            await run_kline_data_collector(ctx)
            await run_news_collector(ctx)
            await run_other_data_collector(ctx)
        err: str | None = None
    except Exception as e:  # keep smoke script resilient
        err = f"{type(e).__name__}: {e}"

    # Always write outputs (timestamped) to avoid overwrite.
    # Phase A: raw only (7 kinds)
    files = {
        f"Raw_Tushare_Daily_Basic_Range_{stamp}.json": getattr(ctx, "Raw_Tushare_Daily_Basic_Range", None),
        f"Raw_Tushare_Stk_Factor_Pro_Range_{stamp}.json": getattr(ctx, "Raw_Tushare_Stk_Factor_Pro_Range", None),
        f"Raw_Kline_Intraday_30min_{stamp}.json": getattr(ctx, "Raw_Kline_Intraday_30min", None),
        f"Raw_Kline_5days_1hour_{stamp}.json": getattr(ctx, "Raw_Kline_5days_1hour", None),
        f"Raw_Kline_120days_daily_{stamp}.json": getattr(ctx, "Raw_Kline_120days_daily", None),
        f"Raw_Flash_News_{stamp}.json": getattr(ctx, "Raw_Flash_News", None),
        f"Raw_Other_Data_{stamp}.json": getattr(ctx, "Raw_Other_Data", None),
    }
    # Phase AB: raw + phase-b collectors
    if args.phase == "AB":
        files.update(
            {
                f"Analyst_Aligned_10D_{stamp}.json": getattr(ctx, "Analyst_Aligned_10D", None),
                f"KLine_Fitting_Data_{stamp}.json": getattr(ctx, "KLine_Fitting_Data", None),
                f"Collected_News_{stamp}.json": getattr(ctx, "Collected_News", None),
                f"Collected_Other_Data_{stamp}.json": getattr(ctx, "Collected_Other_Data", None),
            }
        )

    for filename, value in files.items():
        path = str(out_dir / filename)
        if value is None:
            save_json(
                path,
                _safe_minimal_error_payload(
                    error=err or "Missing field in Context",
                    stock_code=args.stock_code,
                    end_date=args.end_date,
                ),
            )
        else:
            save_json(path, value)

    print(f"[OK] outputs written to: {out_dir}")
    for filename in files:
        print(f" - {filename}")

    if err:
        print(f"[WARN] collector raised error: {err}")
        return 2

    aligned = getattr(ctx, "Analyst_Aligned_10D", None)
    if isinstance(aligned, dict):
        rows = aligned.get("rows")
        warnings = aligned.get("warnings")
        if isinstance(rows, list):
            print(f"[INFO] Analyst_Aligned_10D.rows: {len(rows)}")
        if warnings:
            print(f"[INFO] Analyst_Aligned_10D.warnings: {warnings}")

    return 0


def main() -> int:
    return asyncio.run(_main_async())


if __name__ == "__main__":
    raise SystemExit(main())
