# collectors/tushare_collector.py
from __future__ import annotations
from core.schemas import Context
from clients.tushare_client import _to_yyyymmdd, fetch_daily_basic_one_day

DAILY_BASIC_FIELDS = (
    "ts_code,trade_date,close,turnover_rate,turnover_rate_f,volume_ratio,pe,pe_ttm,"
    "pb,ps,ps_ttm,total_share,float_share,free_share,total_mv,circ_mv"
)

async def run_tushare_collector(ctx: Context) -> Context:
    ts_code = ctx.input.stock_code                  # 例如 600519.SH
    end_date_input = ctx.input.end_date             # 可能 YYYY-MM-DD 或 YYYYMMDD

    try:
        # 1) 规范化日期为 YYYYMMDD（tushare需要）
        end_date = _to_yyyymmdd(end_date_input)

        # 2) 只抓当天：start_date=end_date=end_date
        request_start_date = end_date
        request_end_date = end_date

        df = fetch_daily_basic_one_day(
            ts_code=ts_code,
            trade_date=end_date,
            fields=DAILY_BASIC_FIELDS
        )

        # 3) 当天没数据就直接报错（你要求：可能 tushare 未更新）
        if df is None or df.empty:
            raise RuntimeError(
                f"daily_basic is empty for ts_code={ts_code} on end_date={end_date}. "
                f"Possible reason: Tushare not updated yet (or non-trading day)."
            )

        records = df.to_dict(orient="records")

        ctx.Raw_Tushare_Daily_Data = {
            "schema_version": "1.0",
            "api_name": "daily_basic",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "start_date": request_start_date,
                "end_date": request_end_date
            },
            "fields": DAILY_BASIC_FIELDS,
            "count": len(records),
            "records": records
        }

    except Exception as e:
        ctx.Raw_Tushare_Daily_Data = {
            "schema_version": "1.0",
            "api_name": "daily_basic",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "fields": DAILY_BASIC_FIELDS,
            "count": 0,
            "records": [],
            "error": f"{type(e).__name__}: {e}"
        }
        ctx.errors.append(f"[tushare_daily_basic] {type(e).__name__}: {e}")

    return ctx
