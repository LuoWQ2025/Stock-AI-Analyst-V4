from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from core.schemas import Context


def _safe_str(v: Any) -> str:
    return "" if v is None else str(v)


def _normalize_news_item(
    item: Dict[str, Any],
    *,
    skipped_missing_required: List[int],
) -> Optional[Dict[str, Any]]:
    """Normalize a news item to the fixed schema.

    Required: news_time/title/summary/source
    Optional: channels/url

    Returns None if required fields are missing.
    """

    news_time = item.get("news_time") or item.get("time") or item.get("datetime") or item.get("pub_time")
    title = item.get("title") or item.get("headline")
    summary = item.get("summary") or item.get("content") or item.get("description")
    source = item.get("source") or item.get("publisher")

    news_time_s = _safe_str(news_time).strip()
    title_s = _safe_str(title).strip()
    summary_s = _safe_str(summary).strip()
    source_s = _safe_str(source).strip()

    # 兼容 Tushare Flash News：可能没有 title/source/url。
    # - title: 用 summary/content 前缀兜底
    # - source: 兜底为 "tushare"
    is_flash_like = bool(item.get("datetime") and (item.get("content") or item.get("summary")))
    if is_flash_like:
        if not source_s:
            source_s = "tushare"
        if not title_s and summary_s:
            title_s = summary_s[:60]

    if not (news_time_s and title_s and summary_s and source_s):
        skipped_missing_required[0] += 1
        return None

    out: Dict[str, Any] = {
        "news_time": news_time_s,
        "title": title_s,
        "summary": summary_s,
        "source": source_s,
    }

    if item.get("channels") is not None:
        out["channels"] = item.get("channels")
    if item.get("url") is not None:
        out["url"] = item.get("url")

    return out


def _deduplicate(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: set[Tuple[str, str, str]] = set()
    out: List[Dict[str, Any]] = []
    for it in items:
        key = (_safe_str(it.get("title")), _safe_str(it.get("source")), _safe_str(it.get("news_time")))
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def _sort_key(news_time: str) -> Tuple[int, str]:
    """Try best-effort sorting; keep stable even if format varies."""
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y%m%d%H%M%S", "%Y%m%d"):
        try:
            dt = datetime.strptime(news_time, fmt)
            return (0, dt.strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            pass
    return (1, news_time)


async def run_news_collector(ctx: Context) -> Context:
    """News Collector: RSS_Raw_News + Raw_Flash_News -> Collected_News.

    - 固定 schema：news_time/title/summary/source（可选 channels/url）
    - 必须输出标准结构（即使为空）
    """

    days = int(getattr(ctx.input, "news_lookback_days", 30) or 30)

    warnings: List[str] = []
    items: List[Dict[str, Any]] = []
    skipped_missing_required = [0]

    try:
        rss_raw = getattr(ctx, "RSS_Raw_News", None)
        if isinstance(rss_raw, dict):
            rss_items = rss_raw.get("items")
            if isinstance(rss_items, list):
                for it in rss_items:
                    if isinstance(it, dict):
                        normalized = _normalize_news_item(it, skipped_missing_required=skipped_missing_required)
                        if normalized:
                            items.append(normalized)
            if rss_raw.get("error"):
                warnings.append(f"rss_raw_error: {rss_raw.get('error')}")
        else:
            warnings.append("RSS_Raw_News missing")

        flash_raw = getattr(ctx, "Raw_Flash_News", None)
        if flash_raw is None:
            pass
        elif isinstance(flash_raw, dict):
                flash_items = flash_raw.get("items") or flash_raw.get("records")
                if isinstance(flash_items, list):
                    for it in flash_items:
                        # 只保留包含 Stock_Name 或 Stock_Code 的新闻
                        if isinstance(it, dict) and (it.get("Stock_Name") or it.get("Stock_Code")):
                            normalized = _normalize_news_item(it, skipped_missing_required=skipped_missing_required)
                            if normalized:
                                items.append(normalized)
                if flash_raw.get("error"):
                    warnings.append(f"flash_raw_error: {flash_raw.get('error')}")
        else:
            warnings.append("Raw_Flash_News invalid")

        items = _deduplicate(items)
        items.sort(key=lambda x: _sort_key(_safe_str(x.get("news_time"))), reverse=True)

        if skipped_missing_required[0] > 0:
            warnings.append(f"skipped_items_missing_required_fields: {skipped_missing_required[0]}")

        ctx.Collected_News = {
            "schema_version": "1.0",
            "lookback_days": days,
            "count": len(items),
            "items": items,
            "warnings": warnings,
        }

    except Exception as e:
        ctx.Collected_News = {
            "schema_version": "1.0",
            "lookback_days": days,
            "count": 0,
            "items": [],
            "warnings": warnings,
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[news_collector] {type(e).__name__}: {e}")

    return ctx
