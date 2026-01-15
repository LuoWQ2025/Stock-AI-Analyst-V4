from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

from dotenv import load_dotenv

def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


# Ensure imports work when executed as a script: `python tests/xxx.py`
sys.path.insert(0, str(_project_root()))

from core.io_utils import save_json, save_markdown_backup
from core.schemas import Context, InputPayload
from agents.analyst_agent import run_analyst_agent


def _parse_timestamp_from_filename(p: Path) -> str:
    # expected: <pure>_<YYMMDD-HHMM>_AggregatedData.json
    parts = p.stem.split("_")
    if len(parts) >= 3 and "-" in parts[1] and len(parts[1]) == 11:
        return parts[1]
    return "manual"


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


async def _run(aggregated_path: Path, model_profile: str) -> Dict[str, Any]:
    aggregated = _load_json(aggregated_path)

    stock_info = aggregated.get("stock_info") if isinstance(aggregated, dict) else None
    stock_name = (stock_info or {}).get("name") or "UNKNOWN"
    stock_code = (stock_info or {}).get("code") or "UNKNOWN"
    end_date = (stock_info or {}).get("end_date") or "UNKNOWN"

    payload = InputPayload(
        stock_name=stock_name,
        stock_code=stock_code,
        end_date=end_date,
        model_profile=model_profile,
        # no images for this smoke
        day_Line=None,
        **{"5days_Line": None, "120days_KLine": None},
    )

    ctx = Context(input=payload)
    ctx.AggregatedData = aggregated

    ctx = await run_analyst_agent(ctx)
    return {
        "ctx_errors": ctx.errors,
        "Raw_Market_Analysis": getattr(ctx, "Raw_Market_Analysis", None),
    }


def main() -> int:
    # Load env from repo-root .env so API keys are available when running as a script
    load_dotenv()

    p = argparse.ArgumentParser(description="Smoke test AnalystAgent using an existing AggregatedData JSON")
    p.add_argument(
        "--aggregated",
        required=True,
        help="Path to *_AggregatedData.json",
    )
    p.add_argument("--model_profile", default="deepseek-chat")
    p.add_argument(
        "--out_dir",
        default="",
        help="Output dir for artifacts (default: same dir as aggregated file)",
    )

    args = p.parse_args()

    aggregated_path = Path(args.aggregated).resolve()
    if not aggregated_path.exists():
        raise SystemExit(f"Aggregated file not found: {aggregated_path}")

    out_dir = Path(args.out_dir).resolve() if args.out_dir else aggregated_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = _parse_timestamp_from_filename(aggregated_path)

    result = asyncio.run(_run(aggregated_path, args.model_profile))

    raw = result.get("Raw_Market_Analysis")
    errors = result.get("ctx_errors")

    # Always save JSON for debug
    json_path = out_dir / f"AnalystAgent_Smoke_{ts}.json"
    save_json(str(json_path), result)

    # Always write a human-friendly Markdown summary (even if LLM call fails)
    md_path = out_dir / f"AnalystAgent_Smoke_{ts}.md"
    raw_text = raw.get("raw_text") if isinstance(raw, dict) else None
    has_deepseek_key = bool(os.getenv("DEEPSEEK_API_KEY"))
    md_path.write_text(
        "# AnalystAgent 单独测试结果\n\n"
        f"- 输入 AggregatedData: `{aggregated_path.name}`\n"
        f"- 使用模型配置: `{args.model_profile}`\n\n"
        f"- 环境变量 DEEPSEEK_API_KEY 已加载: `{has_deepseek_key}`\n\n"
        "## 1) 结果文本（raw_text）\n\n"
        + (raw_text.strip() + "\n\n" if isinstance(raw_text, str) and raw_text.strip() else "（空）\n\n")
        + "## 2) Raw_Market_Analysis（JSON）\n\n"
        + f"```json\n{json.dumps(raw, ensure_ascii=False, indent=2)}\n```\n\n"
        + "## 3) ctx.errors\n\n"
        + f"```json\n{json.dumps(errors, ensure_ascii=False, indent=2)}\n```\n",
        encoding="utf-8",
    )

    # If raw contains text, also emit a YAML-header markdown (same format as backups)
    if isinstance(raw, dict) and isinstance(raw.get("raw_text"), str) and raw.get("raw_text").strip():
        save_markdown_backup(
            backup_dir=str(out_dir),
            base_filename="AnalystAgent_Smoke",
            data=raw,
            stock_code=str(raw.get("inputs", {}).get("stock_code") or "000000"),
            timestamp=ts,
        )

    # Print a short terminal summary
    text = raw.get("raw_text") if isinstance(raw, dict) else None
    print("=== AnalystAgent Smoke Summary ===")
    print("aggregated=", str(aggregated_path))
    print("out_dir=", str(out_dir))
    print("model_profile=", args.model_profile)
    print("raw_text_len=", len((text or "").strip()))
    if isinstance(raw, dict):
        print("llm_status=", raw.get("meta", {}).get("status"))
        print("llm_error=", raw.get("meta", {}).get("error"))
    print("ctx_errors_count=", len(errors or []))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
