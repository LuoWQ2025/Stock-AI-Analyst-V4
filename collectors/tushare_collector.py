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


# Stage5：快讯/资讯（best-effort；接口字段可能因账号/版本不同）
FLASH_NEWS_FIELDS = "datetime,title,content,source,url"


# Stage4：券商研报（Other Data）字段（best-effort；不同账号/版本可能返回字段略有差异）
# 说明：以下新增的预测字段可能因接口/权限/版本差异返回为空（允许为空值）。
# - quarter: 预测报告期
# - op_rt: 预测营业收入（万元）
# - op_pr: 预测营业利润（万元）
# - tp: 预测利润总额（万元）
# - np: 预测净利润（万元）
# - eps: 预测每股收益（元）
# - pe: 预测市盈率
# - max_price: 预测最高目标价
# - min_price: 预测最低目标价
BROKER_REPORT_FIELDS = (
    "ts_code,report_date,rpt_date,ann_date,pub_date,org_name,author,title,summary,"
    "rating,grade,report_type,url,"
    "quarter,op_rt,op_pr,tp,np,eps,pe,max_price,min_price"
)

SELL_SIDE_FORECAST_FIELDS = (
    "quarter",
    "op_rt",
    "op_pr",
    "tp",
    "np",
    "eps",
    "pe",
    "max_price",
    "min_price",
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

    # 先做日期规范化，确保后续 raw K 线逻辑也可用
    end_date = _to_yyyymmdd(end_date_input)

    try:
        # 1) daily_basic：25日范围拉取（自然日，不查交易日历）
        lookback_calendar_days = 25
        start_date_basic = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=lookback_calendar_days)).strftime("%Y%m%d")

        # 2) stk_factor_pro：为后续 120 日K线趋势指标准备，窗口与 120 日K线一致
        lookback_calendar_days_factor = 180
        start_date_factor = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=lookback_calendar_days_factor)).strftime("%Y%m%d")

        # 3) 最多取多少个“交易日数据组”（上限，不是固定值）
        max_trading_days = int(getattr(ctx.input, "tushare_lookback_trading_days", 14) or 14)

        # ---- daily_basic range ----
        df_basic_all = fetch_daily_basic_range(
            ts_code=ts_code,
            start_date=start_date_basic,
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
                "start_date": start_date_basic,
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
            start_date=start_date_factor,
            end_date=end_date,
            fields=STK_FACTOR_PRO_FIELDS,
        )

        # 注意：此处不再 tail 到 max_trading_days（默认 14），以确保覆盖 120 个交易日
        df_factor = df_factor_all
        if df_factor is not None and not df_factor.empty and "trade_date" in df_factor.columns:
            df_factor = df_factor.sort_values("trade_date", ascending=True).reset_index(drop=True)
        factor_records = df_factor.to_dict(orient="records") if df_factor is not None and not df_factor.empty else []

        ctx.Raw_Tushare_Stk_Factor_Pro_Range = {
            "schema_version": "1.0",
            "api_name": "stk_factor_pro",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "start_date": start_date_factor,
                "end_date": end_date,
                "lookback_calendar_days": lookback_calendar_days_factor,
                "max_trading_days": max_trading_days,
            },
            "fields": STK_FACTOR_PRO_FIELDS,
            "count": len(factor_records),
            "records": factor_records,
        }
        if len(factor_records) == 0:
            ctx.Raw_Tushare_Stk_Factor_Pro_Range["error"] = "stk_factor_pro returned empty within lookback range"

    except Exception as e:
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
        ctx.errors.append(f"[tushare_range] {type(e).__name__}: {e}")

    # ========== Stage5：Flash News Raw（best-effort；不让流水线中断） ==========
    try:
        from clients.tushare_client import fetch_flash_news_range

        lookback_days = int(getattr(ctx.input, "tushare_flash_news_lookback_days", 30) or 30)
        start_date_flash = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=lookback_days)).strftime("%Y%m%d")

        df_flash = fetch_flash_news_range(
            ts_code=ts_code,
            start_date=start_date_flash,
            end_date=end_date,
            fields=FLASH_NEWS_FIELDS,
            # Raw 语义：不做本地关键词过滤（避免误过滤导致看起来“接口为空”）
            keyword=None,
        )

        records = df_flash.to_dict(orient="records") if df_flash is not None and not df_flash.empty else []

        attrs = getattr(df_flash, "attrs", {}) if df_flash is not None else {}
        used_params = attrs.get("_tushare_news_used_params")
        used_ts_code = attrs.get("_tushare_news_used_ts_code")
        used_fields = attrs.get("_tushare_news_used_fields")

        ctx.Raw_Flash_News = {
            "schema_version": "1.0",
            "api_name": "news",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "start_date": start_date_flash,
                "end_date": end_date,
                "lookback_days": lookback_days,
                "keyword": None,
            },
            "fields": FLASH_NEWS_FIELDS,
            "count": len(records),
            "records": records,
            "warnings": [],
        }
        if len(records) == 0:
            ctx.Raw_Flash_News["error"] = "news returned empty within lookback range (or not available)"

    except Exception as e:
        ctx.Raw_Flash_News = {
            "schema_version": "1.0",
            "api_name": "news",
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "end_date": end_date,
                "lookback_days": int(getattr(ctx.input, "tushare_flash_news_lookback_days", 30) or 30),
            },
            "fields": FLASH_NEWS_FIELDS,
            "count": 0,
            "records": [],
            "warnings": [],
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[flash_news_raw] {type(e).__name__}: {e}")

    # ========== Stage4：Other Data Raw（券商研报，近半年，原始列表为主） ==========
    try:
        from clients.tushare_client import calc_start_date_by_days, fetch_broker_reports_range, fetch_other_data_range

        lookback_days = 180
        start_date_reports = calc_start_date_by_days(end_date, lookback_days)

        other_api = str(getattr(ctx.input, "tushare_other_data_api_name", "report_rc") or "report_rc").strip()
        other_fields_input = getattr(ctx.input, "tushare_other_data_fields", None)
        other_fields = str(other_fields_input).strip() if other_fields_input else None

        # 兼容默认研报：不给 fields 时，使用本项目已验证过的字段集合
        if other_api == "report_rc" and not other_fields:
            other_fields = BROKER_REPORT_FIELDS

        if other_api == "report_rc":
            df_reports = fetch_broker_reports_range(
                ts_code=ts_code,
                start_date=start_date_reports,
                end_date=end_date,
                fields=other_fields,
            )
        else:
            # 非研报 endpoint：不强行套用研报字段，避免 fields 不匹配
            df_reports = fetch_other_data_range(
                other_api,
                ts_code=ts_code,
                start_date=start_date_reports,
                end_date=end_date,
                fields=other_fields,
            )

        # 确保 records 中包含预测字段（允许为空值），便于下游统一解析。
        if df_reports is not None:
            for col in SELL_SIDE_FORECAST_FIELDS:
                if col not in df_reports.columns:
                    df_reports[col] = None

        report_records = df_reports.to_dict(orient="records") if df_reports is not None and not df_reports.empty else []

        ctx.Raw_Other_Data = {
            "schema_version": "1.0",
            "api_name": other_api,
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "start_date": start_date_reports,
                "end_date": end_date,
                "lookback_days": lookback_days,
            },
            "fields": other_fields,
            "count": len(report_records),
            "records": report_records,
            "warnings": [],
        }
        if len(report_records) == 0:
            ctx.Raw_Other_Data["error"] = f"{other_api} returned empty within lookback range"

    except Exception as e:
        ctx.Raw_Other_Data = {
            "schema_version": "1.0",
            "api_name": str(getattr(ctx.input, "tushare_other_data_api_name", "report_rc") or "report_rc").strip(),
            "ts_code": ts_code,
            "end_date_input": end_date_input,
            "end_date_yyyymmdd": end_date,
            "request_params": {
                "end_date": end_date,
                "lookback_days": 180,
            },
            "fields": BROKER_REPORT_FIELDS,
            "count": 0,
            "records": [],
            "warnings": [],
            "error": f"{type(e).__name__}: {e}",
        }
        ctx.errors.append(f"[other_data_raw] {type(e).__name__}: {e}")

    # ========== Stage2：K线 Raw 化（分离分钟线和日线调用，容错处理） ==========
    
    # 初始化结果容器
    intraday_30min_records = []
    days_1hour_records = []
    days_120d_records = []

    intraday_warnings = []
    five_days_warnings = []
    days_120d_warnings = []

    intraday_error = None
    five_days_error = None
    days_120d_error = None
    
    # 🔹 第一部分：120 日日K线（使用 pro.daily，不受分钟线权限限制）
    try:
        from clients.tushare_client import fetch_120days_daily
        
        start_120d = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=180)).strftime("%Y%m%d")
        df_120d = fetch_120days_daily(ts_code, start_120d, end_date)
        df_120d_tail = _tail_sorted_by_trade_date(df_120d, 120) if df_120d is not None else None
        days_120d_records = df_120d_tail.to_dict(orient="records") if df_120d_tail is not None and not df_120d_tail.empty else []
        
        if len(days_120d_records) < 120:
            days_120d_warnings.append(f"120日日K不足（仅 {len(days_120d_records)} 根）")
        elif len(days_120d_records) == 0:
            days_120d_warnings.append("120日日K为空")
    
    except Exception as e:
        days_120d_error = f"{type(e).__name__}: {e}"
        days_120d_warnings.append(f"120日K线获取失败: {days_120d_error}")
        ctx.errors.append(f"[kline_fitting_120d] {type(e).__name__}: {e}")
    
    # 🔹 第二部分：分钟线（需要高级权限，可能失败）
    # 重要：将两类分钟线拆成两次独立调用，避免一个接口异常导致另一段未执行。

    # 2.1) 日内 30 分钟K线
    try:
        from clients.tushare_client import fetch_intraday_30min

        df_30min = fetch_intraday_30min(ts_code, end_date)
        intraday_30min_records = df_30min.to_dict(orient="records") if df_30min is not None and not df_30min.empty else []

        if len(intraday_30min_records) == 0:
            intraday_warnings.append("日内 30min K线为空")

    except Exception as e:
        error_msg = str(e)
        if "每天最多访问该接口" in error_msg or "权限" in error_msg:
            intraday_error = "权限不足（需积分≥2000）"
            intraday_warnings.append("⚠️ 30min 分钟线接口权限不足（需积分≥2000），已跳过日内30minK线")
        else:
            intraday_error = f"{type(e).__name__}: {e}"
            intraday_warnings.append(f"30min 分钟线获取失败: {intraday_error}")
        ctx.errors.append(f"[kline_fitting_30min] {type(e).__name__}: {e}")

    # 2.2) 5 日 1 小时K线
    try:
        from clients.tushare_client import fetch_5days_1hour

        start_5d = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=10)).strftime("%Y%m%d")
        df_1hour = fetch_5days_1hour(ts_code, start_5d, end_date)
        days_1hour_records = df_1hour.to_dict(orient="records") if df_1hour is not None and not df_1hour.empty else []

        if len(days_1hour_records) == 0:
            five_days_warnings.append("5日 1h K线为空")
        elif len(days_1hour_records) < 20:
            five_days_warnings.append(f"5日 1h K线不足（仅 {len(days_1hour_records)} 根）")

    except Exception as e:
        error_msg = str(e)
        if "每天最多访问该接口" in error_msg or "权限" in error_msg:
            five_days_error = "权限不足（需积分≥2000）"
            five_days_warnings.append("⚠️ 5日1h 分钟线接口权限不足（需积分≥2000），已跳过5日1hK线")
        else:
            five_days_error = f"{type(e).__name__}: {e}"
            five_days_warnings.append(f"5日1h 分钟线获取失败: {five_days_error}")
        ctx.errors.append(f"[kline_fitting_1hour] {type(e).__name__}: {e}")

    start_5d_final = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=10)).strftime("%Y%m%d")
    start_120d_final = (datetime.strptime(end_date, "%Y%m%d") - timedelta(days=180)).strftime("%Y%m%d")

    ctx.Raw_Kline_Intraday_30min = {
        "schema_version": "1.0",
        "ts_code": ts_code,
        "end_date_yyyymmdd": end_date,
        "trade_date": end_date,
        "freq": "30min",
        "count": len(intraday_30min_records),
        "records": intraday_30min_records,
        "warnings": intraday_warnings,
    }
    if intraday_error:
        ctx.Raw_Kline_Intraday_30min["error"] = intraday_error

    ctx.Raw_Kline_5days_1hour = {
        "schema_version": "1.0",
        "ts_code": ts_code,
        "end_date_yyyymmdd": end_date,
        "start_date": start_5d_final,
        "end_date": end_date,
        "freq": "60min",
        "count": len(days_1hour_records),
        "records": days_1hour_records,
        "warnings": five_days_warnings,
    }
    if five_days_error:
        ctx.Raw_Kline_5days_1hour["error"] = five_days_error

    ctx.Raw_Kline_120days_daily = {
        "schema_version": "1.0",
        "ts_code": ts_code,
        "end_date_yyyymmdd": end_date,
        "start_date": start_120d_final,
        "end_date": end_date,
        "freq": "daily",
        "count": len(days_120d_records),
        "records": days_120d_records,
        "warnings": days_120d_warnings,
    }
    if days_120d_error:
        ctx.Raw_Kline_120days_daily["error"] = days_120d_error

    return ctx
