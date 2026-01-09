# clients/rss_client.py
import feedparser
from datetime import datetime, timedelta
import time
import re


def _clean_text(text: str) -> str:
    """去掉HTML标签、压缩空白，让摘要更干净。"""
    if not text:
        return ""
    # 去HTML标签
    text = re.sub(r"<[^>]+>", " ", text)
    # 压缩空白
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _truncate(text: str, max_len: int = 220) -> str:
    """限制摘要长度，避免喂给后面Agent太冗长。"""
    if not text:
        return ""
    return text if len(text) <= max_len else text[: max_len - 1] + "…"


def search_google_rss(query: str, days: int = 30, max_items: int = 20):
    url = (
        "https://news.google.com/rss/search"
        f"?q={query}&hl=zh-CN&gl=CN&ceid=CN:zh"
    )

    feed = feedparser.parse(url)

    results = []
    cutoff = datetime.now() - timedelta(days=days)

    for entry in feed.entries:
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            published = datetime.fromtimestamp(time.mktime(entry.published_parsed))
        else:
            continue

        if published < cutoff:
            continue

        # source 可能没有，做个兜底
        source_title = "Google News"
        try:
            source_title = entry.get("source", {}).get("title", "Google News")
        except Exception:
            pass

        # ✅ 过滤低质量来源：雪球
        # 说明：Google News RSS 的 source.title 通常会落为站点名（如“雪球”）。
        # 这里在源头过滤，避免后续 Agent 被低质量/噪声信息污染。
        source_str = (source_title or "").strip()
        if "雪球" in source_str or "xueqiu" in source_str.lower():
            continue

        summary = _truncate(_clean_text(entry.get("summary", "")), max_len=220)

        # ✅ 单条新闻只保留 4 个字段（你要的标准模式）
        results.append({
            "news_time": published.strftime("%Y-%m-%d %H:%M:%S"),
            "title": entry.title,
            "summary": summary,
            "source": source_title,
        })

        if len(results) >= max_items:
            break

    return results
