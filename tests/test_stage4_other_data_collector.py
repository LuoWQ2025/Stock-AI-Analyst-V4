import asyncio

from collectors.other_data_collector import run_other_data_collector
from core.schemas import Context, InputPayload


def _payload() -> InputPayload:
    return InputPayload(stock_code="600519.SH", stock_name="贵州茅台", end_date="20260108")


def test_other_data_collector_empty_emits_schema():
    ctx = Context(input=_payload())
    ctx.Raw_Other_Data = None

    ctx = asyncio.run(run_other_data_collector(ctx))

    assert isinstance(ctx.Collected_Other_Data, dict)
    assert ctx.Collected_Other_Data["schema_version"] == "1.0"
    assert ctx.Collected_Other_Data["count"] == 0
    assert ctx.Collected_Other_Data["records"] == []


def test_other_data_collector_sorts_by_report_date_desc():
    ctx = Context(input=_payload())
    ctx.Raw_Other_Data = {
        "schema_version": "1.0",
        "api_name": "report_rc",
        "ts_code": "600519.SH",
        "request_params": {"lookback_days": 180},
        "count": 3,
        "records": [
            {"rpt_date": "20251201", "title": "old"},
            {"report_date": "20260101", "title": "new"},
            {"ann_date": "20251215", "title": "mid"},
        ],
    }

    ctx = asyncio.run(run_other_data_collector(ctx))

    records = ctx.Collected_Other_Data["records"]
    assert [r["title"] for r in records] == ["new", "mid", "old"]
    assert ctx.Collected_Other_Data["latest_report_date"] == "20260101"
