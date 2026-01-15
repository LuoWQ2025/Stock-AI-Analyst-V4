import asyncio

from core.schemas import Context, InputPayload
from collectors.news_collector import run_news_collector


def test_news_collector_empty_still_emits_schema():
    ctx = Context(input=InputPayload(stock_code="600519.SH", stock_name="贵州茅台", end_date="20260108"))
    ctx.RSS_Raw_News = None
    ctx.Raw_Flash_News = None

    ctx = asyncio.run(run_news_collector(ctx))

    assert isinstance(ctx.Collected_News, dict)
    assert ctx.Collected_News["schema_version"] == "1.0"
    assert ctx.Collected_News["count"] == 0
    assert ctx.Collected_News["items"] == []


def test_news_collector_normalizes_and_dedupes():
    ctx = Context(input=InputPayload(stock_code="600519.SH", stock_name="贵州茅台", end_date="20260108"))
    ctx.RSS_Raw_News = {
        "schema_version": "1.0",
        "lookback_days": 7,
        "count": 2,
        "items": [
            {
                "news_time": "2026-01-01 10:00:00",
                "title": "A",
                "summary": "S",
                "source": "X",
                "url": "https://example.com/a",
            },
            {
                "news_time": "2026-01-01 10:00:00",
                "title": "A",
                "summary": "S",
                "source": "X",
                "url": "https://example.com/a",
            },
        ],
    }

    ctx = asyncio.run(run_news_collector(ctx))

    assert ctx.Collected_News["count"] == 1
    item = ctx.Collected_News["items"][0]
    assert item["news_time"]
    assert item["title"] == "A"
    assert item["summary"] == "S"
    assert item["source"] == "X"
