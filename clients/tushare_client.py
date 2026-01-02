# clients/tushare_client.py
from __future__ import annotations
import os
import tushare as ts
import pandas as pd


def _get_pro():
    token = os.getenv("TUSHARE_TOKEN")
    if not token:
        raise RuntimeError("Missing TUSHARE_TOKEN. Please set it in .env")
    ts.set_token(token)
    return ts.pro_api()


def _to_yyyymmdd(date_str: str) -> str:
    """
    输入支持 YYYY-MM-DD 或 YYYYMMDD
    输出必须是 YYYYMMDD（tushare要求）
    """
    s = date_str.strip().replace("-", "")
    if len(s) != 8 or not s.isdigit():
        raise ValueError(f"Invalid date format: {date_str}. Expect YYYY-MM-DD or YYYYMMDD.")
    return s


def fetch_daily_basic_one_day(ts_code: str, trade_date: str, fields: str) -> pd.DataFrame:
    """
    只抓某一天的 daily_basic（用 start_date=end_date=trade_date）
    """
    pro = _get_pro()
    d = _to_yyyymmdd(trade_date)

    df = pro.daily_basic(
        ts_code=ts_code,
        start_date=d,
        end_date=d,
        fields=fields
    )

    # 整理顺序（虽然只有一天）
    if df is not None and not df.empty and "trade_date" in df.columns:
        df = df.sort_values("trade_date", ascending=True).reset_index(drop=True)

    return df
