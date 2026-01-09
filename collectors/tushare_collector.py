# collectors/tushare_collector.py
from __future__ import annotations
from datetime import datetime, timedelta

from core.schemas import Context
from clients.tushare_client import _to_yyyymmdd, fetch_daily_basic_one_day, fetch_daily_basic_range, fetch_stk_factor_pro_range

DAILY_BASIC_FIELDS = (
    "ts_code,trade_date,close,turnover_rate,turnover_rate_f,volume_ratio,pe,pe_ttm,"
    "pb,ps,ps_ttm,total_share,float_share,free_share,total_mv,circ_mv"
)

STK_FACTOR_PRO_FIELDS = (
    "ts_code,trade_date,"
    "ma_qfq_20,ma_qfq_60,"
    "macd_dif_qfq,macd_dea_qfq,"
    "rsi_qfq_6,"
    "boll_upper_qfq,boll_mid_qfq,boll_lower_qfq,"
    "atr_qfq,"
    "vol,turnover_rate,"
    "kdj_k_qfq"
)


def _tail_sorted_by_trade_date(df, limit: int):
    if df is None or df.empty:
        return df
    if "trade_date" not in df.columns:
        return df
    df = df.sort_values("trade_date", ascending=True).tail(limit)
    return df.sort_values("trade_date", ascending=True).reset_index(drop=True)

async def run_tushare_collector(ctx: Context) -> Context:
    ts_code = ctx.input.stock_code                  # 例如 600519.SH
    end_date_input = ctx.input.end_date             # 可能 YYYY-MM-DD 或 YYYYMMDD

    try:
        # 1) 规范化日期为 YYYYMMDD（tushare需要）
        end_date = _to_yyyymmdd(end_date_input)

        # 2) 25日范围拉取（自然日，不查交易日历）
        lookback_calendar_days = 25
        start_date = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=lookback_calendar_days)).strftime("%Y%m%d")

        # 3) 最多取多少个“交易日数据组”（上限，不是固定值）
        max_trading_days = int(getattr(ctx.input, "tushare_lookback_trading_days", 10) or 10)

        # ---- daily_basic range ----
        df_basic_all = fetch_daily_basic_range(
            ts_code=ts_code,
            start_date=start_date,
            end_date=end_date,
            fields=DAILY_BASIC_FIELDS,
        )

        df_basic = _tail_sorted_by_trade_date(df_basic_all, max_trading_days)
        basic_records = df_basic.to_dict(orient="records") if df_basic is not None and not df_basic.empty else []

        ctx.Raw_Tushare_Daily_Basic_Range = {
            "schema_version": "1.0",
            "api_name": "daily_basic",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "start_date": start_date,
                "end_date": end_date,
                "lookback_calendar_days": lookback_calendar_days,
                "max_trading_days": max_trading_days,
            },
            "fields": DAILY_BASIC_FIELDS,
            "count": len(basic_records),
            "records": basic_records,
        }
        if len(basic_records) == 0:
            ctx.Raw_Tushare_Daily_Basic_Range["error"] = "daily_basic returned empty within lookback range"

        # ---- stk_factor_pro range ----
        df_factor_all = fetch_stk_factor_pro_range(
            ts_code=ts_code,
            start_date=start_date,
            end_date=end_date,
            fields=STK_FACTOR_PRO_FIELDS,
        )

        df_factor = _tail_sorted_by_trade_date(df_factor_all, max_trading_days)
        factor_records = df_factor.to_dict(orient="records") if df_factor is not None and not df_factor.empty else []

        ctx.Raw_Tushare_Stk_Factor_Pro_Range = {
            "schema_version": "1.0",
            "api_name": "stk_factor_pro",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "start_date": start_date,
                "end_date": end_date,
                "lookback_calendar_days": lookback_calendar_days,
                "max_trading_days": max_trading_days,
            },
            "fields": STK_FACTOR_PRO_FIELDS,
            "count": len(factor_records),
            "records": factor_records,
        }
        if len(factor_records) == 0:
            ctx.Raw_Tushare_Stk_Factor_Pro_Range["error"] = "stk_factor_pro returned empty within lookback range"

        # 兼容旧字段：仍保留一个“最新交易日单日快照”给旧prompt/旧备份使用
        if len(basic_records) > 0:
            latest = basic_records[-1]
            ctx.Raw_Tushare_Daily_Data = {
                "schema_version": "1.0",
                "api_name": "daily_basic",
                "ts_code": ts_code,
                "end_date_input": end_date_input,
                "end_date_yyyymmdd": end_date,
                "request_params": {
                    "start_date": latest.get("trade_date"),
                    "end_date": latest.get("trade_date"),
                },
                "fields": DAILY_BASIC_FIELDS,
                "count": 1,
                "records": [latest],
            }
        else:
            ctx.Raw_Tushare_Daily_Data = {
                "schema_version": "1.0",
                "api_name": "daily_basic",
                "ts_code": ts_code,
                "end_date_input": end_date_input,
                "end_date_yyyymmdd": end_date,
                "fields": DAILY_BASIC_FIELDS,
                "count": 0,
                "records": [],
                "error": "daily_basic returned empty within lookback range",
            }

        # ---- 给分析师Agent的对齐JSON（标准JSON，按 trade_date 升序）----
        factor_map = {r.get("trade_date"): r for r in factor_records if r.get("trade_date")}
        trade_dates = [r.get("trade_date") for r in basic_records if r.get("trade_date")]
        rows = []

        for r in basic_records:
            td = r.get("trade_date")
            if not td:
                continue

            # daily_basic：仅对齐输出裁剪（Raw不裁剪）
            daily_basic_clean = dict(r)
            daily_basic_clean.pop("ts_code", None)
            daily_basic_clean.pop("turnover_rate", None)
            daily_basic_clean.pop("turnover_rate_f", None)

            # stk_factor_pro：允许缺失；对齐输出去掉 ts_code（避免重复）
            factor = factor_map.get(td)
            factor_clean = None
            if isinstance(factor, dict):
                factor_clean = dict(factor)
                factor_clean.pop("ts_code", None)

            rows.append({
                "trade_date": td,
                "daily_basic": daily_basic_clean,
                "stk_factor_pro": factor_clean,
            })

        rows.sort(key=lambda x: x.get("trade_date", ""))
        trade_dates_sorted = sorted(set(trade_dates))

        warnings = []
        if len(trade_dates_sorted) < max_trading_days:
            warnings.append("获取信息不足10条")

        ctx.Analyst_Aligned_10D = {
            "schema_version": "1.0",
            "end_date_yyyymmdd": end_date,
            "lookback_calendar_days": lookback_calendar_days,
            "max_trading_days": max_trading_days,
            "basis": "daily_basic",
            "trade_dates": trade_dates_sorted,
            "rows": rows,
            "warnings": warnings,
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
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.Raw_Tushare_Daily_Basic_Range = {
            "schema_version": "1.0",
            "api_name": "daily_basic",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "fields": DAILY_BASIC_FIELDS,
            "count": 0,
            "records": [],
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.Raw_Tushare_Stk_Factor_Pro_Range = {
            "schema_version": "1.0",
            "api_name": "stk_factor_pro",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "fields": STK_FACTOR_PRO_FIELDS,
            "count": 0,
            "records": [],
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.Analyst_Aligned_10D = {
            "schema_version": "1.0",
            "end_date_yyyymmdd": _to_yyyymmdd(end_date_input),
            "lookback_calendar_days": 25,
            "max_trading_days": int(getattr(ctx.input, "tushare_lookback_trading_days", 10) or 10),
            "basis": "daily_basic",
            "trade_dates": [],
            "rows": [],
            "warnings": ["获取信息不足10条"],
        }
        ctx.errors.append(f"[tushare_range] {type(e).__name__}: {e}")

    # ========== PR-2 新增：KLine Fitting Data（分离分钟线和日线调用，容错处理） ==========
    
    # 初始化结果容器
    intraday_30min_records = []
    days_1hour_records = []
    days_120d_records = []
    kline_warnings = []
    
    # 🔹 第一部分：120 日日K线（使用 pro.daily，不受分钟线权限限制）
    try:
        from clients.tushare_client import fetch_120days_daily
        
        start_120d = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=180)).strftime("%Y%m%d")
        df_120d = fetch_120days_daily(ts_code, start_120d, end_date)
        df_120d_tail = _tail_sorted_by_trade_date(df_120d, 120) if df_120d is not None else None
        days_120d_records = df_120d_tail.to_dict(orient="records") if df_120d_tail is not None and not df_120d_tail.empty else []
        
        if len(days_120d_records) < 120:
            kline_warnings.append(f"120日日K不足（仅 {len(days_120d_records)} 根）")
        elif len(days_120d_records) == 0:
            kline_warnings.append("120日日K为空")
    
    except Exception as e:
        kline_warnings.append(f"120日K线获取失败: {type(e).__name__}: {e}")
        ctx.errors.append(f"[kline_fitting_120d] {type(e).__name__}: {e}")
    
    # 🔹 第二部分：分钟线（需要高级权限，可能失败）
    try:
        from clients.tushare_client import fetch_intraday_30min, fetch_5days_1hour
        
        # 日内 30 分钟K线
        df_30min = fetch_intraday_30min(ts_code, end_date)
        intraday_30min_records = df_30min.to_dict(orient="records") if df_30min is not None and not df_30min.empty else []
        
        if len(intraday_30min_records) == 0:
            kline_warnings.append("日内 30min K线为空")
        
        # 5 日 1 小时K线
        start_5d = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=10)).strftime("%Y%m%d")
        df_1hour = fetch_5days_1hour(ts_code, start_5d, end_date)
        days_1hour_records = df_1hour.to_dict(orient="records") if df_1hour is not None and not df_1hour.empty else []
        
        if len(days_1hour_records) < 20:
            kline_warnings.append(f"5日 1h K线不足（仅 {len(days_1hour_records)} 根）")
    
    except Exception as e:
        # 分钟线失败时，给出友好提示
        error_msg = str(e)
        if "每天最多访问该接口" in error_msg or "权限" in error_msg:
            kline_warnings.append("⚠️ 分钟线接口权限不足（需积分≥2000），已跳过日内和5日K线")
        else:
            kline_warnings.append(f"分钟线获取失败: {type(e).__name__}: {e}")
        ctx.errors.append(f"[kline_fitting_mins] {type(e).__name__}: {e}")
    
    # 🔹 组装最终输出
    ctx.KLine_Fitting_Data = {
        "schema_version": "1.0",
        "ts_code": ts_code,
        "end_date_yyyymmdd": end_date,
        "intraday_30min": {
            "trade_date": end_date,
            "freq": "30min",
            "count": len(intraday_30min_records),
            "records": intraday_30min_records,
        },
        "5days_1hour": {
            "start_date": (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=10)).strftime("%Y%m%d"),
            "end_date": end_date,
            "freq": "60min",
            "count": len(days_1hour_records),
            "records": days_1hour_records,
        },
        "120days_daily": {
            "start_date": (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=180)).strftime("%Y%m%d"),
            "end_date": end_date,
            "freq": "daily",
            "count": len(days_120d_records),
            "records": days_120d_records,
        },
        "warnings": kline_warnings,
    }

    return ctx
