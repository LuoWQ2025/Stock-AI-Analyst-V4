# collectors/rss_news_collector.py
from __future__ import annotations
from core.schemas import Context
from clients.rss_client import search_google_rss


def _deduplicate(items: list[dict]) -> list[dict]:
    """
    去重规则：title + source + news_time（同新闻跨query抓到两次时常见）
    """
    seen = set()
    out = []
    for it in items:
        key = (it.get("title", ""), it.get("source", ""), it.get("news_time", ""))
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


async def run_rss_news_collector(ctx: Context) -> Context:
    stock_name = ctx.input.stock_name
    stock_code = ctx.input.stock_code
    days = ctx.input.news_lookback_days

    # ✅ “公司名称 或 公司代码”
    queries = [
        stock_name,
        stock_code.split(".")[0],  # 600519.SH -> 600519
    ]

    all_items: list[dict] = []

    try:
        for q in queries:
            all_items.extend(search_google_rss(query=q, days=days, max_items=20))

        all_items = _deduplicate(all_items)

        # 按时间倒序（字符串格式 YYYY-MM-DD HH:MM:SS 可直接排序）
        all_items.sort(key=lambda x: x.get("news_time", ""), reverse=True)

        # ✅ Raw_News 也做成“干净的标准 JSON”
        ctx.Raw_News = {
            "schema_version": "1.0",
            "queries": queries,
            "lookback_days": days,
            "count": len(all_items),
            "items": all_items,
        }

    except Exception as e:
        ctx.Raw_News = {
            "schema_version": "1.0",
            "queries": queries,
            "lookback_days": days,
            "count": 0,
            "items": [],
            "error": str(e),
        }
        ctx.errors.append(f"[rss_news] {type(e).__name__}: {e}")

    return ctx
