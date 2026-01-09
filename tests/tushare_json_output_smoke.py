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
    p.add_argument("--lookback_days", type=int, default=10, help="trading days to keep (<= 10 recommended)")
    p.add_argument("--out_dir", default="outputs/tushare_test")

    args = p.parse_args()

    out_dir = _project_root() / args.out_dir
    stamp = _timestamp()

    payload = InputPayload(
        stock_name=args.stock_name,
        stock_code=args.stock_code,
        end_date=args.end_date,
        tushare_lookback_trading_days=args.lookback_days,
    )
    ctx = Context(input=payload)

    try:
        await run_tushare_collector(ctx)
        err: str | None = None
    except Exception as e:  # keep smoke script resilient
        err = f"{type(e).__name__}: {e}"

    # Always write three outputs (timestamped) to avoid overwrite.
    files = {
        f"Raw_Tushare_Daily_Basic_Range_{stamp}.json": getattr(ctx, "Raw_Tushare_Daily_Basic_Range", None),
        f"Raw_Tushare_Stk_Factor_Pro_Range_{stamp}.json": getattr(ctx, "Raw_Tushare_Stk_Factor_Pro_Range", None),
        f"Analyst_Aligned_10D_{stamp}.json": getattr(ctx, "Analyst_Aligned_10D", None),
    }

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
