# clients/tushare_client.py
from __future__ import annotations
import os
import tushare as ts
import pandas as pd
from datetime import datetime, timedelta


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

    # 按文档（doc_id=370）：start_date/end_date 可传入完整时间，直接锁定 end_date 当天盘中区间。
    # 这样比“按日取数再过滤”更简单、返回更小、也更不容易误判跨日数据。
    day = _yyyymmdd_to_dash(d)
    start_dt = f"{day} 09:00:00"
    end_dt = f"{day} 19:00:00"

    try:
        df = pro.stk_mins(
            ts_code=ts_code,
            start_date=start_dt,
            end_date=end_dt,
            freq="30min",
            fields="ts_code,trade_time,open,high,low,close,vol",
        )
    except TypeError:
        # 兼容：若当前 tushare 版本不接受带时间的 start/end，则退回 trade_date 参数。
        df = pro.stk_mins(
            ts_code=ts_code,
            trade_date=d,
            freq="30min",
            fields="ts_code,trade_time,open,high,low,close,vol",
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


# ========== Stage5 新增：快讯（Flash News，best-effort） ==========

def _yyyymmdd_to_dash(date_str: str) -> str:
    """Convert YYYYMMDD -> YYYY-MM-DD; passthrough if already dashed."""
    s = date_str.strip()
    if "-" in s:
        return s
    s2 = _to_yyyymmdd(s)
    return f"{s2[0:4]}-{s2[4:6]}-{s2[6:8]}"


def fetch_flash_news_range(
    *,
    ts_code: str | None,
    start_date: str,
    end_date: str,
    fields: str | None = None,
    keyword: str | None = None,
) -> pd.DataFrame:
    """Fetch flash/news data with best-effort fallbacks.

    说明：Tushare 的 news 接口在不同账号/版本下参数与字段可能略有差异。
    这里采取 best-effort：
      - 同时尝试 YYYY-MM-DD 与 YYYYMMDD
      - 同时尝试 pro.news 与 pro.query('news')
      - ts_code 参数若不被支持则自动移除

    返回：可能为空 DataFrame（调用方需容错）。
    """

    pro = _get_pro()

    def _call(api: str, params: dict, *, with_fields: bool) -> pd.DataFrame:
        call_params = dict(params)
        if with_fields and fields:
            call_params["fields"] = fields

        fn = getattr(pro, api, None)
        if callable(fn):
            return fn(**call_params)
        return pro.query(api, **call_params)

    # 优先按 Tushare 文档常见：news 使用 YYYY-MM-DD
    candidates = [
        {
            "start_date": _yyyymmdd_to_dash(start_date),
            "end_date": _yyyymmdd_to_dash(end_date),
        },
        {
            "start_date": _to_yyyymmdd(start_date),
            "end_date": _to_yyyymmdd(end_date),
        },
    ]

    last_error: Exception | None = None
    for params in candidates:
        # 有些版本可能支持 ts_code，有些不支持
        if ts_code:
            params_with_code = dict(params)
            params_with_code["ts_code"] = ts_code
        else:
            params_with_code = params

        for call_params in (params_with_code, params):
            try:
                # 先带 fields 调用；若 fields 不兼容则重试不带 fields
                try:
                    df = _call("news", call_params, with_fields=True)
                    used_fields = bool(fields)
                except Exception as e:
                    last_error = e
                    df = _call("news", call_params, with_fields=False)
                    used_fields = False

                if df is None:
                    df = pd.DataFrame()

                # 记录“本次成功调用实际使用的参数/策略”，供 collector 写入 Raw 便于排查
                try:
                    df.attrs["_tushare_news_used_ts_code"] = bool(ts_code) and ("ts_code" in call_params)
                    df.attrs["_tushare_news_used_fields"] = used_fields
                    df.attrs["_tushare_news_used_params"] = dict(call_params)
                except Exception:
                    pass

                # Raw 语义：不做本地关键词过滤（避免误过滤导致看起来“接口为空”）
                return df
            except TypeError as e:
                # unexpected keyword argument 等：继续尝试下一个参数组合
                last_error = e
                continue
            except Exception as e:
                last_error = e
                continue

    # 全部失败：抛出真实错误（由调用方捕获并写入 Raw_*.error）
    if last_error is not None:
        raise last_error
    return pd.DataFrame()


# ========== Stage4 新增：券商研报（Other Data） ==========

def calc_start_date_by_days(end_date: str, days: int = 180) -> str:
    """计算自然日回溯窗口的 start_date（YYYYMMDD）。"""
    e = _to_yyyymmdd(end_date)
    return (datetime.strptime(e, "%Y%m%d") - timedelta(days=int(days))).strftime("%Y%m%d")


def _query_pro_with_fallbacks(api_name: str, *, fields: str | None = None, **params) -> pd.DataFrame:
    """Query tushare pro with best-effort fallbacks.

    不同接口对日期参数命名可能不同：start_date/begin_date 等。
    这里尽量兼容，避免一次小的命名差异导致整条链路崩。
    """

    pro = _get_pro()

    def _do_query(**kw):
        if fields:
            kw["fields"] = fields
        # 兼容两种调用方式：pro.<api>() 或 pro.query(api_name, ...)
        fn = getattr(pro, api_name, None)
        if callable(fn):
            return fn(**kw)
        return pro.query(api_name, **kw)

    try:
        return _do_query(**params)
    except TypeError as e:
        # 处理 “unexpected keyword argument 'start_date'” 这类情况
        msg = str(e)
        if "start_date" in params and "start_date" in msg and "unexpected" in msg:
            alt = dict(params)
            alt["begin_date"] = alt.pop("start_date")
            return _do_query(**alt)
        raise


def fetch_other_data_range(
    api_name: str,
    *,
    ts_code: str,
    start_date: str,
    end_date: str,
    fields: str | None = None,
) -> pd.DataFrame:
    """Generic range fetcher for Tushare endpoints used as "Other Data".

    目的：让 Other Data 的 endpoint 可配置（避免 doc_id=292 并非 report_rc 时对不上）。
    约定：优先用 start_date/end_date，必要时自动 fallback 到 begin_date。
    """

    s = _to_yyyymmdd(start_date)
    e = _to_yyyymmdd(end_date)

    # 先带 fields 调用；若 fields 不兼容则重试不带 fields
    try:
        return _query_pro_with_fallbacks(api_name, ts_code=ts_code, start_date=s, end_date=e, fields=fields)
    except Exception:
        if fields:
            return _query_pro_with_fallbacks(api_name, ts_code=ts_code, start_date=s, end_date=e, fields=None)
        raise


def fetch_broker_reports_range(ts_code: str, start_date: str, end_date: str, fields: str | None = None) -> pd.DataFrame:
    """券商研报（近半年窗口）。

    计划对齐：doc_id=292。
    说明：Tushare 的研报接口字段/参数可能因账号权限或版本略有差异；此处使用 best-effort 的 pro.query/参数名兜底。
    """

    df = fetch_other_data_range(
        "report_rc",
        ts_code=ts_code,
        start_date=start_date,
        end_date=end_date,
        fields=fields,
    )

    # 尽量按日期降序（字段名不确定，先做若存在则排序）
    for col in ("report_date", "rpt_date", "ann_date", "pub_date"):
        if df is not None and not df.empty and col in df.columns:
            df = df.sort_values(col, ascending=False).reset_index(drop=True)
            break

    return df
