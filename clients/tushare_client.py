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


def fetch_daily_basic_range(ts_code: str, start_date: str, end_date: str, fields: str) -> pd.DataFrame:
    """按日期区间拉取 daily_basic（不查交易日历）。"""
    pro = _get_pro()
    s = _to_yyyymmdd(start_date)
    e = _to_yyyymmdd(end_date)

    df = pro.daily_basic(
        ts_code=ts_code,
        start_date=s,
        end_date=e,
        fields=fields,
    )

    if df is not None and not df.empty and "trade_date" in df.columns:
        df = df.sort_values("trade_date", ascending=True).reset_index(drop=True)

    return df


def fetch_stk_factor_pro_range(ts_code: str, start_date: str, end_date: str, fields: str) -> pd.DataFrame:
    """按日期区间拉取 stk_factor_pro（不查交易日历）。"""
    pro = _get_pro()
    s = _to_yyyymmdd(start_date)
    e = _to_yyyymmdd(end_date)

    df = pro.stk_factor_pro(
        ts_code=ts_code,
        start_date=s,
        end_date=e,
        fields=fields,
    )

    if df is not None and not df.empty and "trade_date" in df.columns:
        df = df.sort_values("trade_date", ascending=True).reset_index(drop=True)

    return df


# ========== PR-2 新增：分钟线/日K数据接口（用于 KLine_Fitting_Data） ==========

def fetch_intraday_30min(ts_code: str, trade_date: str) -> pd.DataFrame:
    """
    抓取某一天的日内 30 分钟K线
    
    Tushare API: pro.stk_mins
    参数：
    - ts_code: 股票代码（例如 600519.SH）
    - trade_date: 交易日（YYYYMMDD）
    - freq: 30min（30分钟）
    
    返回字段：ts_code, trade_time, open, high, low, close, vol（成交量）
    """
    pro = _get_pro()
    d = _to_yyyymmdd(trade_date)
    
    df = pro.stk_mins(
        ts_code=ts_code,
        trade_date=d,
        freq='30min',
        fields='ts_code,trade_time,open,high,low,close,vol'
    )
    
    # 按时间升序排列
    if df is not None and not df.empty and "trade_time" in df.columns:
        df = df.sort_values("trade_time", ascending=True).reset_index(drop=True)
    else:
        # 数据为空时的提醒
        print(f"⚠️  [Tushare] 日内30min K线数据未成功获取（{ts_code} @ {trade_date}）")
    
    return df


def fetch_5days_1hour(ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """
    抓取过去 5 个交易日的 1 小时K线
    
    Tushare API: pro.stk_mins
    参数：
    - freq: 60min（1小时）
    - start_date / end_date: 日期区间（YYYYMMDD）
    
    返回字段：ts_code, trade_time, open, high, low, close, vol
    """
    pro = _get_pro()
    s = _to_yyyymmdd(start_date)
    e = _to_yyyymmdd(end_date)
    
    df = pro.stk_mins(
        ts_code=ts_code,
        start_date=s,
        end_date=e,
        freq='60min',
        fields='ts_code,trade_time,open,high,low,close,vol'
    )
    
    # 按时间升序排列
    if df is not None and not df.empty and "trade_time" in df.columns:
        df = df.sort_values("trade_time", ascending=True).reset_index(drop=True)
    else:
        # 数据为空时的提醒
        print(f"⚠️  [Tushare] 5日1h K线数据未成功获取（{ts_code} {start_date}~{end_date}）")
    
    return df


def fetch_120days_daily(ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
    """
    抓取过去 120 个交易日的日K线（OHLC + 成交量）
    
    Tushare API: pro.daily（注意不是 daily_basic）
    参数：
    - ts_code, start_date, end_date
    
    返回字段：ts_code, trade_date, open, high, low, close, vol（成交量）
    """
    pro = _get_pro()
    s = _to_yyyymmdd(start_date)
    e = _to_yyyymmdd(end_date)
    
    df = pro.daily(
        ts_code=ts_code,
        start_date=s,
        end_date=e,
        fields='ts_code,trade_date,open,high,low,close,vol'
    )
    
    # 按日期升序排列
    if df is not None and not df.empty and "trade_date" in df.columns:
        df = df.sort_values("trade_date", ascending=True).reset_index(drop=True)
    else:
        # 数据为空时的提醒
        print(f"⚠️  [Tushare] 120日K线数据未成功获取（{ts_code} {start_date}~{end_date}）")
    
    return df
