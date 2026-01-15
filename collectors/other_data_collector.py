from __future__ import annotations

from typing import Any, Dict, List, Optional

from core.schemas import Context


def _first_non_empty_str(*values: Any) -> str:
    for v in values:
        if v is None:
            continue
        s = str(v).strip()
        if s:
            return s
    return ""


def _extract_report_date(record: Dict[str, Any]) -> str:
    # Tushare 研报接口字段命名可能不同，尽量兼容
    return _first_non_empty_str(
        record.get("report_date"),
        record.get("rpt_date"),
        record.get("ann_date"),
        record.get("pub_date"),
        record.get("date"),
    )


def _normalize_record(record: Dict[str, Any], warnings: List[str]) -> Dict[str, Any]:
    # 原始列表为主：尽量保留原字段，同时补一个 report_date 便于排序
    out = dict(record)
    report_date = _extract_report_date(record)
    if report_date:
        out["report_date"] = report_date
    else:
        warnings.append("record missing report_date-like field")
        out.setdefault("report_date", "")
    return out


def _sort_key(record: Dict[str, Any]) -> str:
    # 以 report_date 作为主要排序键（倒序）
    return str(record.get("report_date") or "")


async def run_other_data_collector(ctx: Context) -> Context:
    """Pure collector: Raw_Other_Data -> Collected_Other_Data.

    目标：研报“原始列表为主”，先跑通并保证结构稳定。

    输入：
      - ctx.Raw_Other_Data

    输出：
      - ctx.Collected_Other_Data

    允许空值：无权限/无数据/接口失败时，仍输出标准空结构（count=0/records=[]/warnings/error?）。
    """

    raw = getattr(ctx, "Raw_Other_Data", None)

    lookback_days = 180
    warnings: List[str] = []
    error: Optional[str] = None

    if isinstance(raw, dict):
        rp = raw.get("request_params")
        if isinstance(rp, dict):
            lookback_days = int(rp.get("lookback_days") or lookback_days)
        if raw.get("error"):
            warnings.append(f"raw_error: {raw.get('error')}")

        raw_records = raw.get("records")
        if isinstance(raw_records, list):
            records: List[Dict[str, Any]] = []
            for it in raw_records:
                if not isinstance(it, dict):
                    continue
                records.append(_normalize_record(it, warnings))

            # 排序：report_date 倒序（字符串 YYYYMMDD / YYYY-MM-DD 都能稳定比较）
            records.sort(key=_sort_key, reverse=True)

            latest_report_date = records[0].get("report_date") if records else None

            ctx.Collected_Other_Data = {
                "schema_version": "1.0",
                "lookback_days": lookback_days,
                "count": len(records),
                "records": records,
                "latest_report_date": latest_report_date,
                "warnings": warnings,
            }
            return ctx

        warnings.append("Raw_Other_Data.records missing or invalid")
    elif raw is None:
        warnings.append("Raw_Other_Data missing")
    else:
        warnings.append("Raw_Other_Data invalid")

    # 兜底空结构
    ctx.Collected_Other_Data = {
        "schema_version": "1.0",
        "lookback_days": lookback_days,
        "count": 0,
        "records": [],
        "latest_report_date": None,
        "warnings": warnings,
    }
    if error:
        ctx.Collected_Other_Data["error"] = error

    return ctx
