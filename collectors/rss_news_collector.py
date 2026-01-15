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
            all_items.extend(search_google_rss(query=q, days=days, max_items=30))

        all_items = _deduplicate(all_items)

        # ✅ 兜底过滤：避免未来 source 字段格式变化导致漏网
        all_items = [
            it
            for it in all_items
            if "雪球" not in ((it.get("source") or "").strip())
            and "xueqiu" not in ((it.get("source") or "").strip()).lower()
        ]

        # 按时间倒序（字符串格式 YYYY-MM-DD HH:MM:SS 可直接排序）
        all_items.sort(key=lambda x: x.get("news_time", ""), reverse=True)

        # ✅ 合并后最终封顶 40 条（排除/去重后仍尽量保留最新资讯）
        all_items = all_items[:40]

        # ✅ RSS_Raw_News：Raw RSS 新闻（标准 JSON）
        ctx.RSS_Raw_News = {
            "schema_version": "1.0",
            "queries": queries,
            "lookback_days": days,
            "count": len(all_items),
            "items": all_items,
        }

    except Exception as e:
        ctx.RSS_Raw_News = {
            "schema_version": "1.0",
            "queries": queries,
            "lookback_days": days,
            "count": 0,
            "items": [],
            "error": str(e),
        }
        ctx.errors.append(f"[rss_news] {type(e).__name__}: {e}")

    return ctx
