# extractors/data_keypoint_extractor.py
from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional, Tuple

from core.schemas import Context


THRESHOLDS_USED: Dict[str, Any] = {
    # 空间位置阈值（分位）
    "pos_high": 0.80,
    "pos_low": 0.20,
    # 放量阈值：> 1.5 × 近20日均量
    "volume_spike_multiple_20d": 1.5,
    # 放量天占比阈值（近20日）
    "hi_vol_days_ratio_20_high": 0.25,
    # 波动分层（ATR20%）
    "atr20_pct_low": 1.5,
    "atr20_pct_high": 3.0,
    # 风险提示阈值（最大回撤%）
    "max_drawdown20_high_risk": -10.0,

    # Stage2：回调段识别（Option A）
    "pullback_threshold_pct_5d": 5.0,
    # Stage2：日内急涨急跌阈值（单根30min）
    "intraday_bar_spike_pct": 2.0,
    # Stage2：日内放量阈值（相对当日30min均量）
    "intraday_vol_spike_multiple": 2.0,
    # Stage3：跳空分档阈值（相对 prev_close）
    "gap_small_pct": 0.3,
    "gap_large_pct": 2.0,
    # Stage3：尾盘窗口（最后 N 根30min）
    "tail_window_bars": 2,
    # Stage3：尾盘行为阈值（相对 tail_window 起点 open）
    "tail_return_pct": 0.5,
    "tail_flat_return_pct": 0.2,
    "tail_vol_ratio": 1.2,
    # Stage3：事件列表保留数量（按得分截断）
    "intraday_event_max_keep": 10,
    # Stage3：新闻驱动波动判断阈值（|bar_return|均值）
    "news_driven_spikes_min_avg_bar_return_abs_pct": 0.6,
    # Stage2：成交密集区桶数
    "volume_profile_bins": 10,
    # Stage2：小时线趋势斜率阈值（每bar的%变化阈值）
    "hourly_trend_slope_pct_per_bar_threshold": 0.05,
}


OUTPUT_SCHEMA_VERSION = "3.1"
OUTPUT_FLOAT_DIGITS = 4


async def run_data_keypoint_extractor(ctx: Context) -> Context:
    """Stage1：KLine_Fitting_Data → KLineDataKeyPoints（全新 schema，不兼容旧格式）

    实现：UPGRADE 节奏 0 + 节奏 1
    - 节奏0：输入规范 & 时间轴校验（记录 data_quality_log，不因自然缺失报错）
    - 节奏1：120日（日线）趋势 + 空间 + 风险粗估 + 量能健康度（量化输出）

    输出关键点：
    - evidence 按 block 分组（evidence_by_block）
    - thresholds_used 顶层集中（THRESHOLDS_USED）
    """

    fitting_data = getattr(ctx, "KLine_Fitting_Data", None)
    end_date = None
    try:
        if isinstance(fitting_data, dict):
            end_date = fitting_data.get("end_date_yyyymmdd")

        if not isinstance(fitting_data, dict):
            ctx.KLineDataKeyPoints = _make_error_output(
                end_date_yyyymmdd=end_date,
                error="KLine_Fitting_Data 为空或格式错误",
            )
            return ctx

        normalized, data_quality_log = _validate_and_normalize_fitting_data(fitting_data)

        daily_records = normalized.get("daily_120d", [])
        hourly_records = normalized.get("hourly_5d", [])
        intraday_records = normalized.get("intraday_30m", [])

        # prev_close（用于当日跳空/日涨跌幅）：取“end_date 的前一交易日收盘价”。
        # 说明：120days_daily.records 是“交易日序列”，因此用 < target_trade_date 的最后一条即可覆盖周一回到上周五、节假日等场景。
        intraday_meta = fitting_data.get("intraday_30min") if isinstance(fitting_data.get("intraday_30min"), dict) else None
        target_trade_date = (intraday_meta or {}).get("trade_date") or end_date
        daily_prev_close = _resolve_prev_close_from_daily(daily_records=daily_records, target_trade_date=target_trade_date)
        daily_block, _daily_evidence = _build_daily_trend_block(
            daily_records=daily_records,
            thresholds=THRESHOLDS_USED,
            end_date_yyyymmdd=end_date,
        )

        short_term_block, _short_term_evidence = _build_short_term_block(
            hourly_records=hourly_records,
            thresholds=THRESHOLDS_USED,
            end_date_yyyymmdd=end_date,
        )

        intraday_block, _intraday_evidence = _build_intraday_block(
            intraday_records=intraday_records,
            thresholds=THRESHOLDS_USED,
            end_date_yyyymmdd=end_date,
            daily_prev_close=daily_prev_close,
        )

        out = _make_base_output(end_date_yyyymmdd=end_date)

        # 为 AI 提供精简、字段稳定的视图（不新增计算，仅做筛选与整理）
        # 备注：ai_compact 需要依赖 blocks 内的 explanations，因此先构建 ai_compact，再裁剪 blocks。
        out["ai_compact"] = _build_ai_compact_view(
            daily_block=daily_block,
            short_term_block=short_term_block,
            intraday_block=intraday_block,
            end_date_yyyymmdd=end_date,
        )

        out["thresholds_used"] = dict(THRESHOLDS_USED)
        out["data_quality_log"] = data_quality_log
        out["daily_trend_block"] = daily_block
        out["short_term_block"] = short_term_block
        out["intraday_block"] = intraday_block
        out["warnings"] = fitting_data.get("warnings", []) if isinstance(fitting_data.get("warnings"), list) else []

        _strip_verbose_fields_inplace(out)
        out = _round_floats(out, digits=OUTPUT_FLOAT_DIGITS)

        ctx.KLineDataKeyPoints = out

    except Exception as e:
        ctx.KLineDataKeyPoints = _make_error_output(
            end_date_yyyymmdd=end_date,
            error=f"{type(e).__name__}: {e}",
        )
        ctx.errors.append(f"[data_keypoint_extractor] {type(e).__name__}: {e}")

    return ctx


def _make_base_output(end_date_yyyymmdd: Optional[str]) -> Dict[str, Any]:
    return {
        # ai_compact 放在最前面，方便下游 AI/分析链路优先读取
        "ai_compact": None,
        "schema_version": OUTPUT_SCHEMA_VERSION,
        "source": "data_keypoint_extractor",
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "daily_trend_block": None,
        "short_term_block": None,
        "intraday_block": None,
        "thresholds_used": {},
        "data_quality_log": {},
        "warnings": [],
        "error": None,
    }


def _make_error_output(end_date_yyyymmdd: Optional[str], error: str) -> Dict[str, Any]:
    out = _make_base_output(end_date_yyyymmdd=end_date_yyyymmdd)
    out["error"] = error
    out["daily_trend_block"] = {
        "core_metrics": {},
        "derived_signals": {},
    }
    out["short_term_block"] = {
        "core_metrics": {},
        "derived_signals": {},
    }
    out["intraday_block"] = {
        "core_metrics": {},
        "derived_signals": {},
        "spike_events": [],
        "data_warning": [],
    }
    out["thresholds_used"] = dict(THRESHOLDS_USED)

    # 错误/空数据时也输出同构 ai_compact，方便下游写死读取逻辑
    out["ai_compact"] = _build_ai_compact_view(
        daily_block=out.get("daily_trend_block") or {},
        short_term_block=out.get("short_term_block") or {},
        intraday_block=out.get("intraday_block") or {},
        end_date_yyyymmdd=end_date_yyyymmdd,
    )

    out = _round_floats(out, digits=OUTPUT_FLOAT_DIGITS)
    return out


def _round_floats(obj: Any, digits: int = 4) -> Any:
    """递归 round 所有 float，减少长小数冗余。

    备注：保留数值类型（不转字符串），避免影响后续计算/筛选。
    """

    if obj is None:
        return None
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, int):
        return obj
    if isinstance(obj, float):
        if obj != obj or math.isinf(obj):
            return None
        return round(obj, digits)
    if isinstance(obj, dict):
        return {k: _round_floats(v, digits=digits) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round_floats(v, digits=digits) for v in obj]
    if isinstance(obj, tuple):
        return [_round_floats(v, digits=digits) for v in obj]
    return obj


def _strip_verbose_fields_inplace(out: Dict[str, Any]) -> None:
    """仅保留 ai_compact 的解释文本；blocks 内去掉 explanations/thresholds_used 以减少冗余。"""

    for block_key in ("daily_trend_block", "short_term_block", "intraday_block"):
        block = out.get(block_key)
        if not isinstance(block, dict):
            continue
        if "explanations" in block:
            del block["explanations"]
        if "thresholds_used" in block:
            del block["thresholds_used"]


def _as_records_list(value: Any) -> List[Dict[str, Any]]:
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]
    return []


def _is_sorted_unique(items: List[Dict[str, Any]], key: str) -> Tuple[bool, int]:
    values: List[str] = []
    duplicates = 0
    for r in items:
        v = r.get(key)
        if v is None:
            continue
        values.append(str(v))
    seen = set()
    for v in values:
        if v in seen:
            duplicates += 1
        else:
            seen.add(v)
    is_sorted = values == sorted(values)
    return is_sorted and duplicates == 0, duplicates


def _validate_and_normalize_fitting_data(fitting_data: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """节奏0：不做字段别名（用户确认 records 字段命名固定），只做顺序/重复/缺失记录。"""
    intraday = _as_records_list(fitting_data.get("intraday_30min", {}).get("records"))
    hourly = _as_records_list(fitting_data.get("5days_1hour", {}).get("records"))
    daily = _as_records_list(fitting_data.get("120days_daily", {}).get("records"))

    log: Dict[str, Any] = {
        "counts": {
            "intraday_30m": len(intraday),
            "hourly_5d": len(hourly),
            "daily_120d": len(daily),
        },
        "ordering": {},
        "notes": [],
    }

    # 顺序校验（必要时排序，并记录）
    intraday_ok, intraday_dup = _is_sorted_unique(intraday, "trade_time")
    hourly_ok, hourly_dup = _is_sorted_unique(hourly, "trade_time")
    daily_ok, daily_dup = _is_sorted_unique(daily, "trade_date")
    log["ordering"] = {
        "intraday_30m_sorted_unique": intraday_ok,
        "intraday_30m_duplicates": intraday_dup,
        "hourly_5d_sorted_unique": hourly_ok,
        "hourly_5d_duplicates": hourly_dup,
        "daily_120d_sorted_unique": daily_ok,
        "daily_120d_duplicates": daily_dup,
    }

    if not intraday_ok:
        intraday = sorted(intraday, key=lambda r: str(r.get("trade_time") or ""))
        log["notes"].append("intraday_30m not sorted/unique; sorted in extractor")
    if not hourly_ok:
        hourly = sorted(hourly, key=lambda r: str(r.get("trade_time") or ""))
        log["notes"].append("hourly_5d not sorted/unique; sorted in extractor")
    if not daily_ok:
        daily = sorted(daily, key=lambda r: str(r.get("trade_date") or ""))
        log["notes"].append("daily_120d not sorted/unique; sorted in extractor")

    if len(daily) < 60:
        log["notes"].append(f"daily_120d records < 60 (got {len(daily)}) may weaken metrics")
    elif len(daily) < 120:
        log["notes"].append(f"daily_120d records < 120 (got {len(daily)})")

    return {
        "intraday_30m": intraday,
        "hourly_5d": hourly,
        "daily_120d": daily,
    }, log


def _safe_float(x: Any) -> Optional[float]:
    try:
        if x is None:
            return None
        v = float(x)
        if v != v:  # NaN
            return None
        return v
    except Exception:
        return None


def _resolve_prev_close_from_daily(
    *,
    daily_records: List[Dict[str, Any]],
    target_trade_date: Optional[str],
) -> Optional[float]:
    """Resolve previous trading day's close for a given target trade_date.

    Assumptions:
    - daily_records is a trading-day sequence (no weekends/holidays).
    - trade_date is comparable as string in YYYYMMDD.
    """

    if not daily_records or not target_trade_date:
        return None

    target = str(target_trade_date)
    prev: Optional[Dict[str, Any]] = None
    for r in daily_records:
        td = r.get("trade_date")
        if td is None:
            continue
        if str(td) < target:
            prev = r
        else:
            break

    return _safe_float(prev.get("close")) if prev else None


def _mean(values: List[float]) -> Optional[float]:
    if not values:
        return None
    return sum(values) / len(values)


def _pct_change(a: float, b: float) -> Optional[float]:
    if b == 0:
        return None
    return (a - b) / b * 100.0


def _rolling_ma(values: List[float], window: int) -> Optional[float]:
    if window <= 0 or len(values) < window:
        return None
    return sum(values[-window:]) / window


def _compute_atr_pct(daily_records: List[Dict[str, Any]], window: int = 20) -> Optional[float]:
    if len(daily_records) < window + 1:
        return None
    trs: List[float] = []
    for i in range(len(daily_records) - window, len(daily_records)):
        r = daily_records[i]
        prev = daily_records[i - 1]
        high = _safe_float(r.get("high"))
        low = _safe_float(r.get("low"))
        prev_close = _safe_float(prev.get("close"))
        if high is None or low is None or prev_close is None:
            continue
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        trs.append(tr)
    atr = _mean(trs)
    last_close = _safe_float(daily_records[-1].get("close"))
    if atr is None or last_close is None or last_close == 0:
        return None
    return atr / last_close * 100.0


def _compute_max_drawdown_pct(closes: List[float]) -> Optional[float]:
    if len(closes) < 2:
        return None
    peak = closes[0]
    max_dd = 0.0
    for c in closes[1:]:
        if c > peak:
            peak = c
        if peak > 0:
            dd = (c - peak) / peak * 100.0
            if dd < max_dd:
                max_dd = dd
    return max_dd


def _compute_daily_core_metrics(daily_records: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str]]:
    notes: List[str] = []
    n = len(daily_records)

    trade_dates = [str(r.get("trade_date")) for r in daily_records if r.get("trade_date") is not None]
    data_start_date = trade_dates[0] if trade_dates else None
    data_end_date = trade_dates[-1] if trade_dates else None

    closes_all = [_safe_float(r.get("close")) for r in daily_records]
    closes = [c for c in closes_all if c is not None]

    last_close = _safe_float(daily_records[-1].get("close")) if daily_records else None
    if last_close is None:
        notes.append("latest close missing")

    max_close = max(closes) if closes else None
    min_close = min(closes) if closes else None

    pos_120d = None
    dist_from_high_pct = None
    dist_from_low_pct = None
    if last_close is not None and max_close is not None and min_close is not None and max_close > min_close:
        pos_120d = (last_close - min_close) / (max_close - min_close)
        dist_from_high_pct = (max_close - last_close) / last_close * 100.0 if last_close != 0 else None
        dist_from_low_pct = (last_close - min_close) / last_close * 100.0 if last_close != 0 else None

    ret_20d_pct = None
    ret_60d_pct = None
    if last_close is not None and len(closes_all) >= 21:
        base = _safe_float(daily_records[-21].get("close"))
        if base is not None:
            ret_20d_pct = _pct_change(last_close, base)
    else:
        notes.append("not enough data for ret_20d_pct")
    if last_close is not None and len(closes_all) >= 61:
        base = _safe_float(daily_records[-61].get("close"))
        if base is not None:
            ret_60d_pct = _pct_change(last_close, base)
    else:
        notes.append("not enough data for ret_60d_pct")

    # 尝试读取外部指标（stk_factor_pro），若缺失则回退到本地计算
    latest_factor = None
    if daily_records and isinstance(daily_records[-1].get("stk_factor_pro"), dict):
        latest_factor = daily_records[-1].get("stk_factor_pro")

    ma20 = _safe_float(latest_factor.get("ma_qfq_20")) if isinstance(latest_factor, dict) else None
    ma60 = _safe_float(latest_factor.get("ma_qfq_60")) if isinstance(latest_factor, dict) else None
    if ma20 is None:
        ma20 = _rolling_ma([c for c in closes_all if c is not None], 20)
    if ma60 is None:
        ma60 = _rolling_ma([c for c in closes_all if c is not None], 60)

    atr20_pct = None
    atr_qfq = _safe_float(latest_factor.get("atr_qfq")) if isinstance(latest_factor, dict) else None
    if atr_qfq is not None and last_close is not None and last_close != 0:
        atr20_pct = atr_qfq / last_close * 100.0
    else:
        atr20_pct = _compute_atr_pct(daily_records, window=20)

    max_drawdown20_pct = None
    if n >= 20:
        closes_20 = [_safe_float(r.get("close")) for r in daily_records[-20:]]
        closes_20 = [c for c in closes_20 if c is not None]
        max_drawdown20_pct = _compute_max_drawdown_pct(closes_20)
    else:
        notes.append("not enough data for max_drawdown20_pct")

    # 量能健康度：上涨日/下跌日均量（以 close vs prev_close 划分）
    up_vols: List[float] = []
    down_vols: List[float] = []
    daily_returns: List[float] = []
    for i in range(1, n):
        c0 = _safe_float(daily_records[i - 1].get("close"))
        c1 = _safe_float(daily_records[i].get("close"))
        v1 = _safe_float(daily_records[i].get("vol"))
        if c0 is None or c1 is None:
            continue
        if c0 != 0:
            daily_returns.append((c1 - c0) / c0 * 100.0)
        if v1 is None:
            continue
        if c1 >= c0:
            up_vols.append(v1)
        else:
            down_vols.append(v1)

    avg_up_vol = _mean(up_vols)
    avg_down_vol = _mean(down_vols)
    up_vs_down_vol_ratio = None
    if avg_up_vol is not None and avg_down_vol is not None and avg_down_vol != 0:
        up_vs_down_vol_ratio = avg_up_vol / avg_down_vol

    # 最近 20 日放量日比例（> 1.5 × 20 日均量）
    recent_20 = daily_records[-20:] if n >= 20 else daily_records
    recent_vols = [_safe_float(r.get("vol")) for r in recent_20]
    recent_vols_clean = [v for v in recent_vols if v is not None]
    vol_mean_20 = _mean(recent_vols_clean)
    big_vol_days = 0
    big_vol_up_days = 0
    big_vol_down_days = 0
    if vol_mean_20 is not None and recent_20:
        thr = vol_mean_20 * float(THRESHOLDS_USED["volume_spike_multiple_20d"])
        for i in range(1, len(recent_20)):
            r0 = recent_20[i - 1]
            r1 = recent_20[i]
            c0 = _safe_float(r0.get("close"))
            c1 = _safe_float(r1.get("close"))
            v1 = _safe_float(r1.get("vol"))
            if c0 is None or c1 is None or v1 is None:
                continue
            if v1 > thr:
                big_vol_days += 1
                if c1 >= c0:
                    big_vol_up_days += 1
                else:
                    big_vol_down_days += 1
    big_vol_days_ratio = None
    denom = max(1, len(recent_20) - 1)
    if vol_mean_20 is not None and recent_20:
        big_vol_days_ratio = big_vol_days / denom

    max_single_day_drop20_pct = min(daily_returns[-20:]) if len(daily_returns) >= 1 else None

    core_metrics: Dict[str, Any] = {
        "n_days": n,
        "data_start_date": data_start_date,
        "data_end_date": data_end_date,
        "close_last": last_close,
        "high_120": max_close,
        "low_120": min_close,
        "close_pos_120d": pos_120d,
        "dist_from_120d_high_pct": dist_from_high_pct,
        "dist_from_120d_low_pct": dist_from_low_pct,
        "ret_20d_pct": ret_20d_pct,
        "ret_60d_pct": ret_60d_pct,
        "ma20": ma20,
        "ma60": ma60,
        "atr20_pct": atr20_pct,
        "max_drawdown20_pct": max_drawdown20_pct,
        "max_single_day_drop20_pct": max_single_day_drop20_pct,
        "avg_up_vol": avg_up_vol,
        "avg_down_vol": avg_down_vol,
        "up_vs_down_vol_ratio": up_vs_down_vol_ratio,
        "vol_mean_20": vol_mean_20,
        "hi_vol_days_20": big_vol_days,
        "hi_vol_up_days_20": big_vol_up_days,
        "hi_vol_down_days_20": big_vol_down_days,
        "hi_vol_days_ratio_20": big_vol_days_ratio,
    }
    return core_metrics, notes


def _derive_daily_signals(core_metrics: Dict[str, Any], thresholds: Dict[str, Any]) -> Dict[str, Any]:
    last_close = _safe_float(core_metrics.get("close_last"))
    ma20 = _safe_float(core_metrics.get("ma20"))
    ma60 = _safe_float(core_metrics.get("ma60"))
    ret60 = _safe_float(core_metrics.get("ret_60d_pct"))
    pos = _safe_float(core_metrics.get("close_pos_120d"))

    trend_regime = "Unknown"
    if ma20 is not None and ma60 is not None and ret60 is not None:
        if ma20 > ma60 and ret60 > 0:
            trend_regime = "Uptrend"
        elif ma20 < ma60 and ret60 < 0:
            trend_regime = "Downtrend"
        else:
            trend_regime = "Range"

    trend_phase = "Unknown"
    if trend_regime == "Uptrend" and pos is not None:
        if pos < 0.40:
            trend_phase = "Start"
        elif pos < 0.75:
            trend_phase = "Mid"
        else:
            trend_phase = "Late"
    elif trend_regime == "Downtrend" and pos is not None:
        if pos > 0.60:
            trend_phase = "Start"
        elif pos > 0.25:
            trend_phase = "Mid"
        else:
            trend_phase = "Late"
    elif trend_regime == "Range":
        trend_phase = "Range"

    atr20_pct = _safe_float(core_metrics.get("atr20_pct"))
    volatility_level = "Unknown"
    if atr20_pct is not None:
        if atr20_pct < float(thresholds["atr20_pct_low"]):
            volatility_level = "Low"
        elif atr20_pct < float(thresholds["atr20_pct_high"]):
            volatility_level = "Normal"
        else:
            volatility_level = "High"

    volume_health = "Unknown"
    ratio = _safe_float(core_metrics.get("up_vs_down_vol_ratio"))
    if ratio is not None:
        if ratio >= 1.10:
            volume_health = "Up_Dominant"
        elif ratio <= 0.90:
            volume_health = "Down_Dominant"
        else:
            volume_health = "Balanced"

    max_dd = _safe_float(core_metrics.get("max_drawdown20_pct"))
    risk_flag = "Unknown"
    if max_dd is not None and pos is not None:
        if max_dd <= float(thresholds["max_drawdown20_high_risk"]):
            risk_flag = "High_Risk"
        elif pos >= float(thresholds["pos_high"]):
            risk_flag = "Caution_High_Position"
        elif pos <= float(thresholds["pos_low"]):
            risk_flag = "Caution_Low_Position"
        else:
            risk_flag = "Normal"

    above_ma20 = None
    above_ma60 = None
    if last_close is not None and ma20 is not None:
        above_ma20 = last_close >= ma20
    if last_close is not None and ma60 is not None:
        above_ma60 = last_close >= ma60

    return {
        "trend_regime": trend_regime,
        "trend_phase": trend_phase,
        "volatility_level": volatility_level,
        "volume_health": volume_health,
        "risk_flag": risk_flag,
        "above_ma20": above_ma20,
        "above_ma60": above_ma60,
    }


def _fmt_num(x: Any, digits: int = 2) -> str:
    v = _safe_float(x)
    if v is None:
        return "NA"
    return f"{v:.{digits}f}"


def _fmt_ratio_pct(x_ratio: Any, digits: int = 1) -> str:
    v = _safe_float(x_ratio)
    if v is None:
        return "NA"
    return f"{v * 100.0:.{digits}f}%"


def _render_daily_explanations(core_metrics: Dict[str, Any], derived_signals: Dict[str, Any], thresholds: Dict[str, Any]) -> Dict[str, Any]:
    last_close = core_metrics.get("close_last")
    pos = core_metrics.get("close_pos_120d")
    ret20 = core_metrics.get("ret_20d_pct")
    ret60 = core_metrics.get("ret_60d_pct")
    ma20 = core_metrics.get("ma20")
    ma60 = core_metrics.get("ma60")
    dist_high = core_metrics.get("dist_from_120d_high_pct")
    dist_low = core_metrics.get("dist_from_120d_low_pct")
    atr20_pct = core_metrics.get("atr20_pct")
    max_dd = core_metrics.get("max_drawdown20_pct")
    avg_up_vol = core_metrics.get("avg_up_vol")
    avg_down_vol = core_metrics.get("avg_down_vol")
    ratio = core_metrics.get("up_vs_down_vol_ratio")
    hi_vol_ratio = core_metrics.get("hi_vol_days_ratio_20")
    hi_up = core_metrics.get("hi_vol_up_days_20")
    hi_down = core_metrics.get("hi_vol_down_days_20")

    trend_regime = derived_signals.get("trend_regime")
    trend_phase = derived_signals.get("trend_phase")
    volatility_level = derived_signals.get("volatility_level")
    volume_health = derived_signals.get("volume_health")
    risk_flag = derived_signals.get("risk_flag")

    pos_pct = None
    if _safe_float(pos) is not None:
        pos_pct = float(pos) * 100.0

    trend_explain = (
        f"近60日累计涨跌幅={_fmt_num(ret60, 2)}%，近20日累计涨跌幅={_fmt_num(ret20, 2)}%；"
        f"收盘价={_fmt_num(last_close, 2)}，MA20={_fmt_num(ma20, 2)}，MA60={_fmt_num(ma60, 2)}；"
        f"120日位置分位={_fmt_num(pos_pct, 1)}%，距离120日高点={_fmt_num(dist_high, 1)}%，距离120日低点={_fmt_num(dist_low, 1)}%；"
        f"据此判定：trend_regime={trend_regime}，trend_phase={trend_phase}。"
    )

    volume_thr = float(thresholds["volume_spike_multiple_20d"])
    hi_vol_ratio_thr = float(thresholds.get("hi_vol_days_ratio_20_high", 0.25))
    volume_explain = (
        f"上涨日均量={_fmt_num(avg_up_vol, 0)}，下跌日均量={_fmt_num(avg_down_vol, 0)}，比值={_fmt_num(ratio, 2)}；"
        f"近20日放量阈值=>{volume_thr:.1f}×20日均量，放量天占比={_fmt_ratio_pct(hi_vol_ratio, 1)}（高占比阈值>={hi_vol_ratio_thr * 100:.0f}%），"
        f"其中放量上涨={hi_up if hi_up is not None else 'NA'}天、放量下跌={hi_down if hi_down is not None else 'NA'}天；"
        f"据此判定：volume_health={volume_health}。"
    )

    risk_explain = (
        f"ATR20占比={_fmt_num(atr20_pct, 2)}%，近20日最大回撤={_fmt_num(max_dd, 2)}%；"
        f"位置分位阈值：高位>{float(thresholds['pos_high'])*100:.0f}% / 低位<{float(thresholds['pos_low'])*100:.0f}%；"
        f"回撤高风险阈值={float(thresholds['max_drawdown20_high_risk']):.1f}%；"
        f"据此判定：volatility_level={volatility_level}，risk_flag={risk_flag}。"
    )

    tags: List[str] = []
    if trend_regime in ("Uptrend", "Downtrend", "Range"):
        tags.append(f"Trend:{trend_regime}/{trend_phase}")
    if volatility_level in ("Low", "Normal", "High"):
        tags.append(f"Vol:{volatility_level}")
    if volume_health in ("Up_Dominant", "Down_Dominant", "Balanced"):
        tags.append(f"Volume:{volume_health}")
    if isinstance(risk_flag, str) and risk_flag != "Unknown":
        tags.append(f"Risk:{risk_flag}")
    if pos_pct is not None:
        if pos_pct >= float(thresholds["pos_high"]) * 100:
            tags.append("Pos:High")
        elif pos_pct <= float(thresholds["pos_low"]) * 100:
            tags.append("Pos:Low")

    return {
        "trend_explain_zh": trend_explain,
        "volume_explain_zh": volume_explain,
        "risk_explain_zh": risk_explain,
        "tags_zh": tags,
    }


def _build_daily_trend_block(
    daily_records: List[Dict[str, Any]],
    thresholds: Dict[str, Any],
    end_date_yyyymmdd: Optional[str],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    core_metrics, notes = _compute_daily_core_metrics(daily_records)
    derived_signals = _derive_daily_signals(core_metrics, thresholds)
    explanations = _render_daily_explanations(core_metrics, derived_signals, thresholds)

    block: Dict[str, Any] = {
        "core_metrics": core_metrics,
        "derived_signals": derived_signals,
        "explanations": explanations,
        "thresholds_used": dict(thresholds),
        "notes": notes,
    }

    evidence: List[Dict[str, Any]] = []
    source_slice = {
        "timeframe": "daily_120d",
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "data_start_date": core_metrics.get("data_start_date"),
        "data_end_date": core_metrics.get("data_end_date"),
        "n_records": core_metrics.get("n_days"),
    }
    for metric, unit, window, threshold, comparator in [
        ("ret_20d_pct", "%", 20, None, "close[-1] vs close[-21]"),
        ("ret_60d_pct", "%", 60, None, "close[-1] vs close[-61]"),
        ("close_pos_120d", "ratio", 120, None, "(close-min)/(max-min)"),
        ("dist_from_120d_high_pct", "%", 120, None, "(high-close)/close"),
        ("dist_from_120d_low_pct", "%", 120, None, "(close-low)/close"),
        ("ma20", "price", 20, None, "provided or rolling mean"),
        ("ma60", "price", 60, None, "provided or rolling mean"),
        ("atr20_pct", "%", 20, None, "ATR20/close"),
        ("max_drawdown20_pct", "%", 20, thresholds.get("max_drawdown20_high_risk"), "<= high risk threshold"),
        ("up_vs_down_vol_ratio", "ratio", 120, None, "avg_up_vol/avg_down_vol"),
        (
            "hi_vol_days_ratio_20",
            "ratio",
            20,
            thresholds.get("hi_vol_days_ratio_20_high"),
            f"count(vol>={float(thresholds['volume_spike_multiple_20d']):.1f}×avg_vol_20)/20 >= thr_ratio",
        ),
    ]:
        if metric not in core_metrics:
            continue
        evidence.append(
            {
                "id": f"daily.{metric}",
                "metric": metric,
                "value": core_metrics.get(metric),
                "unit": unit,
                "window": window,
                "threshold": threshold,
                "comparator": comparator,
                "source_slice": source_slice,
            }
        )

    for metric in [
        "trend_regime",
        "trend_phase",
        "volatility_level",
        "volume_health",
        "risk_flag",
    ]:
        evidence.append(
            {
                "id": f"daily.signal.{metric}",
                "metric": metric,
                "value": derived_signals.get(metric),
                "unit": "label",
                "window": 120,
                "threshold": None,
                "comparator": "rule-based",
                "source_slice": source_slice,
            }
        )

    return block, evidence


def _linear_regression_slope(values: List[float]) -> Tuple[Optional[float], Optional[float]]:
    """返回 (slope, r2)，x=0..n-1。"""
    n = len(values)
    if n < 2:
        return None, None
    xs = list(range(n))
    x_mean = sum(xs) / n
    y_mean = sum(values) / n
    num = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, values))
    den = sum((x - x_mean) ** 2 for x in xs)
    if den == 0:
        return None, None
    slope = num / den
    # r2
    ss_tot = sum((y - y_mean) ** 2 for y in values)
    if ss_tot == 0:
        return slope, 1.0
    ss_res = sum((y - (y_mean + slope * (x - x_mean))) ** 2 for x, y in zip(xs, values))
    r2 = 1.0 - ss_res / ss_tot
    return slope, r2


def _volume_profile_nodes(
    closes: List[float],
    vols: List[float],
    bins: int,
) -> List[float]:
    if not closes or not vols or len(closes) != len(vols) or bins <= 1:
        return []
    c_min = min(closes)
    c_max = max(closes)
    if c_max <= c_min:
        return [c_min]
    bucket_vols = [0.0 for _ in range(bins)]
    width = (c_max - c_min) / bins
    for c, v in zip(closes, vols):
        if width == 0:
            idx = 0
        else:
            idx = int((c - c_min) / width)
        idx = max(0, min(bins - 1, idx))
        bucket_vols[idx] += v
    top = sorted(range(bins), key=lambda i: bucket_vols[i], reverse=True)[:2]
    nodes = [c_min + (i + 0.5) * width for i in top if bucket_vols[i] > 0]
    return nodes


def _build_short_term_block(
    hourly_records: List[Dict[str, Any]],
    thresholds: Dict[str, Any],
    end_date_yyyymmdd: Optional[str],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    # core metrics
    times = [str(r.get("trade_time")) for r in hourly_records if r.get("trade_time") is not None]
    closes_all = [_safe_float(r.get("close")) for r in hourly_records]
    closes = [c for c in closes_all if c is not None]
    vols_all = [_safe_float(r.get("vol")) for r in hourly_records]

    n = len(hourly_records)
    last_close = _safe_float(hourly_records[-1].get("close")) if hourly_records else None
    high_5d = None
    low_5d = None
    if hourly_records:
        highs = [_safe_float(r.get("high")) for r in hourly_records]
        lows = [_safe_float(r.get("low")) for r in hourly_records]
        highs = [h for h in highs if h is not None]
        lows = [l for l in lows if l is not None]
        high_5d = max(highs) if highs else None
        low_5d = min(lows) if lows else None

    close_pos_5d_range = None
    if last_close is not None and high_5d is not None and low_5d is not None and high_5d > low_5d:
        close_pos_5d_range = (last_close - low_5d) / (high_5d - low_5d)

    short_term_position = "Unknown"
    if close_pos_5d_range is not None:
        if close_pos_5d_range >= float(thresholds["pos_high"]):
            short_term_position = "High"
        elif close_pos_5d_range <= float(thresholds["pos_low"]):
            short_term_position = "Low"
        else:
            short_term_position = "Mid"

    slope, r2 = _linear_regression_slope(closes)
    slope_pct_per_bar = None
    if slope is not None and closes:
        base = _mean(closes)
        if base and base != 0:
            slope_pct_per_bar = slope / base * 100.0

    thr_slope = float(thresholds["hourly_trend_slope_pct_per_bar_threshold"])
    hourly_trend = "Unknown"
    if slope_pct_per_bar is not None:
        if slope_pct_per_bar > thr_slope:
            hourly_trend = "Up"
        elif slope_pct_per_bar < -thr_slope:
            hourly_trend = "Down"
        else:
            hourly_trend = "Range"

    # pullback (Option A): peak->trough drawdown > 5%
    pullback_threshold = float(thresholds["pullback_threshold_pct_5d"])
    peak_price = None
    peak_idx = None
    trough_price = None
    trough_idx = None
    max_dd_pct = 0.0
    cur_peak = None
    cur_peak_idx = None
    for i, r in enumerate(hourly_records):
        c = _safe_float(r.get("close"))
        if c is None:
            continue
        if cur_peak is None or c > cur_peak:
            cur_peak = c
            cur_peak_idx = i
        if cur_peak and cur_peak != 0:
            dd = (c - cur_peak) / cur_peak * 100.0
            if dd < max_dd_pct:
                max_dd_pct = dd
                peak_price = cur_peak
                peak_idx = cur_peak_idx
                trough_price = c
                trough_idx = i

    pullback_detected = max_dd_pct <= -pullback_threshold
    pullback_segment = None
    pullback_quality = "Unknown"
    pullback_vol_ratio = None
    if pullback_detected and peak_idx is not None and trough_idx is not None and peak_idx < trough_idx:
        peak_time = str(hourly_records[peak_idx].get("trade_time"))
        trough_time = str(hourly_records[trough_idx].get("trade_time"))
        pullback_segment = {
            "peak_time": peak_time,
            "peak_close": peak_price,
            "trough_time": trough_time,
            "trough_close": trough_price,
            "pullback_pct": max_dd_pct,
        }
        # volume compare: upswing before peak (lookback up to 10 bars) vs pullback segment
        lookback = min(10, peak_idx)
        up_start_idx = max(0, peak_idx - lookback)
        up_segment = hourly_records[up_start_idx : peak_idx + 1]
        down_segment = hourly_records[peak_idx : trough_idx + 1]
        up_vols = [_safe_float(r.get("vol")) for r in up_segment]
        down_vols = [_safe_float(r.get("vol")) for r in down_segment]
        up_avg = _mean([v for v in up_vols if v is not None])
        down_avg = _mean([v for v in down_vols if v is not None])
        if up_avg is not None and down_avg is not None and up_avg != 0:
            pullback_vol_ratio = down_avg / up_avg
            if pullback_vol_ratio <= 0.80:
                pullback_quality = "Pullbacks_on_lower_volume"
            elif pullback_vol_ratio >= 1.20:
                pullback_quality = "Pullbacks_on_higher_volume"
            else:
                pullback_quality = "Pullbacks_on_mixed_volume"

    bins = int(thresholds["volume_profile_bins"])
    nodes = _volume_profile_nodes(
        closes=[c for c in closes_all if c is not None],
        vols=[v for v in vols_all if v is not None],
        bins=bins,
    )

    core_metrics: Dict[str, Any] = {
        "n_bars": n,
        "data_start_time": times[0] if times else None,
        "data_end_time": times[-1] if times else None,
        "close_last": last_close,
        "short_term_high": high_5d,
        "short_term_low": low_5d,
        "close_pos_5d_range": close_pos_5d_range,
        "trend_slope_per_bar": slope,
        "trend_slope_pct_per_bar": slope_pct_per_bar,
        "trend_fit_r2": r2,
        "max_drawdown_pct_from_peak": max_dd_pct,
        "pullback_detected": pullback_detected,
        "pullback_segment": pullback_segment,
        "pullback_vol_ratio": pullback_vol_ratio,
        "volume_nodes": nodes,
    }

    derived_signals = {
        "hourly_trend": hourly_trend,
        "pullback_quality": pullback_quality,
        "short_term_position": short_term_position,
    }

    nodes_str = "、".join(_fmt_num(x, 2) for x in nodes) if nodes else "NA"
    explain = (
        f"5日小时线样本={n}根，区间高={_fmt_num(high_5d,2)}、区间低={_fmt_num(low_5d,2)}、最新收盘={_fmt_num(last_close,2)}，"
        f"收盘在区间内分位={_fmt_ratio_pct(close_pos_5d_range,1)}（short_term_position={short_term_position}）；"
        f"线性趋势斜率={_fmt_num(slope,4)}（约{_fmt_num(slope_pct_per_bar,3)}%/bar，阈值±{thr_slope:.2f}%/bar，R²={_fmt_num(r2,2)}），"
        f"判定hourly_trend={hourly_trend}；"
        f"峰值到低点最大回撤={_fmt_num(max_dd_pct,2)}%（阈值>{pullback_threshold:.1f}%），"
        f"pullback_detected={pullback_detected}，pullback_quality={pullback_quality}（回调量能/上攻量能={_fmt_num(pullback_vol_ratio,2)}）；"
        f"成交密集区节点Top2/{bins}桶={nodes_str}。"
    )

    tags: List[str] = []
    if hourly_trend != "Unknown":
        tags.append(f"HourlyTrend:{hourly_trend}")
    if pullback_detected:
        tags.append("Pullback:Detected")
    if nodes:
        tags.append("VolumeNodes:Yes")

    block: Dict[str, Any] = {
        "core_metrics": core_metrics,
        "derived_signals": derived_signals,
        "explanations": {
            "short_term_explain_zh": explain,
            "tags_zh": tags,
        },
        "thresholds_used": dict(thresholds),
    }

    source_slice = {
        "timeframe": "hourly_5d",
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "data_start_time": core_metrics.get("data_start_time"),
        "data_end_time": core_metrics.get("data_end_time"),
        "n_records": core_metrics.get("n_bars"),
    }

    evidence: List[Dict[str, Any]] = []
    for metric, unit, window, threshold, comparator in [
        ("trend_slope_pct_per_bar", "%/bar", 5, thresholds.get("hourly_trend_slope_pct_per_bar_threshold"), "abs(slope_pct_per_bar) vs threshold"),
        ("trend_fit_r2", "ratio", 5, None, "linear fit R2"),
        ("short_term_high", "price", 5, None, "max(high)"),
        ("short_term_low", "price", 5, None, "min(low)"),
        ("close_pos_5d_range", "ratio", 5, None, "(close-low)/(high-low)"),
        ("max_drawdown_pct_from_peak", "%", 5, -pullback_threshold, "<= -threshold means pullback"),
        ("pullback_vol_ratio", "ratio", 5, 1.0, "down_avg_vol / up_avg_vol"),
    ]:
        evidence.append(
            {
                "id": f"short_term.{metric}",
                "metric": metric,
                "value": core_metrics.get(metric),
                "unit": unit,
                "window": window,
                "threshold": threshold,
                "comparator": comparator,
                "source_slice": source_slice,
            }
        )

    for metric in ["hourly_trend", "pullback_quality", "short_term_position"]:
        evidence.append(
            {
                "id": f"short_term.signal.{metric}",
                "metric": metric,
                "value": derived_signals.get(metric),
                "unit": "label",
                "window": 5,
                "threshold": None,
                "comparator": "rule-based",
                "source_slice": source_slice,
            }
        )

    evidence.append(
        {
            "id": "short_term.volume_nodes",
            "metric": "volume_nodes",
            "value": core_metrics.get("volume_nodes"),
            "unit": "list",
            "window": 5,
            "threshold": None,
            "comparator": "top2 price nodes by volume profile",
            "source_slice": source_slice,
        }
    )

    return block, evidence


def _build_intraday_block(
    intraday_records: List[Dict[str, Any]],
    thresholds: Dict[str, Any],
    end_date_yyyymmdd: Optional[str],
    daily_prev_close: Optional[float],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    times = [str(r.get("trade_time")) for r in intraday_records if r.get("trade_time") is not None]
    n = len(intraday_records)
    first = intraday_records[0] if intraday_records else {}
    last = intraday_records[-1] if intraday_records else {}

    data_warning: List[str] = []

    first_open = _safe_float(first.get("open"))
    last_close = _safe_float(last.get("close"))

    # prev_close：使用日线“前一交易日收盘价”（由 run_data_keypoint_extractor 从 120d 日线按日期对齐传入）
    prev_close = _safe_float(daily_prev_close)
    if prev_close is None:
        data_warning.append("missing_prev_close_in_daily_120d")

    gap_pct = None
    if prev_close is not None and first_open is not None and prev_close != 0:
        gap_pct = (first_open - prev_close) / prev_close * 100.0

    day_return_pct = None
    if prev_close is not None and last_close is not None and prev_close != 0:
        day_return_pct = (last_close - prev_close) / prev_close * 100.0
    elif first_open is not None and last_close is not None and first_open != 0:
        # 兜底：缺 prev_close 时，退化为相对首开
        day_return_pct = (last_close - first_open) / first_open * 100.0
        data_warning.append("day_return_pct_fallback_to_first_open")

    highs = [_safe_float(r.get("high")) for r in intraday_records]
    lows = [_safe_float(r.get("low")) for r in intraday_records]
    highs = [h for h in highs if h is not None]
    lows = [l for l in lows if l is not None]
    day_high = max(highs) if highs else None
    day_low = min(lows) if lows else None

    denom_ref = prev_close or first_open or last_close
    intraday_range_pct = None
    if denom_ref is not None and denom_ref != 0 and day_high is not None and day_low is not None:
        intraday_range_pct = (day_high - day_low) / denom_ref * 100.0

    close_pos_intraday = None
    if last_close is not None and day_high is not None and day_low is not None and day_high > day_low:
        close_pos_intraday = (last_close - day_low) / (day_high - day_low)

    vols_all = [_safe_float(r.get("vol")) for r in intraday_records]
    vols = [v for v in vols_all if v is not None]
    avg_vol = _mean(vols) or 0.0

    # VWAP：优先 amount/vol，否则用 typical_price*vol
    sum_vol = sum(v for v in vols if v is not None)
    sum_amount = 0.0
    amount_ok = True
    for r in intraday_records:
        a = _safe_float(r.get("amount"))
        v = _safe_float(r.get("vol"))
        if a is None or v is None:
            amount_ok = False
            break
        sum_amount += a
    vwap = None
    if amount_ok and sum_vol > 0:
        vwap = sum_amount / sum_vol
    elif sum_vol > 0:
        wsum = 0.0
        for r in intraday_records:
            v = _safe_float(r.get("vol"))
            if v is None:
                continue
            h = _safe_float(r.get("high"))
            l = _safe_float(r.get("low"))
            c = _safe_float(r.get("close"))
            if c is None:
                continue
            if h is not None and l is not None:
                tp = (h + l + c) / 3.0
            else:
                tp = c
            wsum += tp * v
        if wsum > 0:
            vwap = wsum / sum_vol
    else:
        data_warning.append("missing_volume_for_vwap")

    close_vs_vwap_pct = None
    if vwap is not None and last_close is not None and vwap != 0:
        close_vs_vwap_pct = (last_close - vwap) / vwap * 100.0

    bar_spike_pct_thr = float(thresholds["intraday_bar_spike_pct"])
    vol_spike_mult_thr = float(thresholds["intraday_vol_spike_multiple"])

    up_bar_count = 0
    down_bar_count = 0
    large_up_bar_count = 0
    large_down_bar_count = 0
    bar_returns: List[float] = []
    abs_bar_returns: List[float] = []

    spike_events: List[Dict[str, Any]] = []
    max_bar_return_pct = None
    max_vol_ratio = None

    for idx, r in enumerate(intraday_records):
        o = _safe_float(r.get("open"))
        c = _safe_float(r.get("close"))
        v = _safe_float(r.get("vol"))
        t = r.get("trade_time")

        bar_return_pct = None
        if o is not None and c is not None and o != 0:
            bar_return_pct = (c - o) / o * 100.0
            bar_returns.append(bar_return_pct)
            abs_bar_returns.append(abs(bar_return_pct))
            if max_bar_return_pct is None or abs(bar_return_pct) > abs(max_bar_return_pct):
                max_bar_return_pct = bar_return_pct

            if bar_return_pct >= 0:
                up_bar_count += 1
            else:
                down_bar_count += 1
            if bar_return_pct >= bar_spike_pct_thr:
                large_up_bar_count += 1
            elif bar_return_pct <= -bar_spike_pct_thr:
                large_down_bar_count += 1

        vol_ratio = None
        if v is not None and avg_vol > 0:
            vol_ratio = v / avg_vol
            if max_vol_ratio is None or vol_ratio > max_vol_ratio:
                max_vol_ratio = vol_ratio

        # 事件触发：OR；仅放量时单列 VolumeSpike
        bar_spike = bar_return_pct is not None and abs(bar_return_pct) >= bar_spike_pct_thr
        vol_spike = vol_ratio is not None and vol_ratio >= vol_spike_mult_thr
        if bar_spike or vol_spike:
            if bar_spike and bar_return_pct is not None:
                evt_type = "SurgeUp" if bar_return_pct >= 0 else "SurgeDown"
            else:
                evt_type = "VolumeSpike"
            spike_events.append(
                {
                    "index": idx,
                    "time": str(t),
                    "type": evt_type,
                    "bar_return_pct": bar_return_pct,
                    "vol": v,
                    "vol_ratio": vol_ratio,
                    "flags": {"bar_spike": bar_spike, "vol_spike": vol_spike},
                }
            )

    avg_bar_return_pct = _mean(bar_returns)
    avg_bar_return_abs_pct = _mean(abs_bar_returns)

    spike_up_count = sum(1 for e in spike_events if e.get("type") == "SurgeUp")
    spike_down_count = sum(1 for e in spike_events if e.get("type") == "SurgeDown")
    volume_spike_count = sum(1 for e in spike_events if e.get("type") == "VolumeSpike")

    # events: keep topN by (abs(bar_return_pct), vol_ratio)
    def _evt_score(e: Dict[str, Any]) -> Tuple[float, float]:
        c = _safe_float(e.get("bar_return_pct"))
        vr = _safe_float(e.get("vol_ratio"))
        return (abs(c) if c is not None else 0.0, vr if vr is not None else 0.0)

    max_keep = int(thresholds.get("intraday_event_max_keep", 10) or 10)
    spike_events_sorted = sorted(spike_events, key=_evt_score, reverse=True)[: max(0, max_keep)]

    # gap_type
    gap_type = "Unknown"
    gap_small = float(thresholds["gap_small_pct"])
    gap_large = float(thresholds["gap_large_pct"])
    if gap_pct is not None:
        if abs(gap_pct) < gap_small:
            gap_type = "NoGap"
        elif gap_pct >= gap_large:
            gap_type = "GapUp_Large"
        elif gap_pct > 0:
            gap_type = "GapUp_Small"
        elif gap_pct <= -gap_large:
            gap_type = "GapDown_Large"
        else:
            gap_type = "GapDown_Small"

    # tail window
    tail_window = int(thresholds.get("tail_window_bars", 2) or 2)
    tail_window = max(1, min(tail_window, n))
    tail_slice = intraday_records[-tail_window:] if intraday_records else []
    tail_return_pct = None
    tail_vol_ratio = None
    tail_behavior = "Neutral"

    if tail_slice:
        tail_open = _safe_float(tail_slice[0].get("open"))
        tail_close = _safe_float(tail_slice[-1].get("close"))
        if tail_open is not None and tail_close is not None and tail_open != 0:
            tail_return_pct = (tail_close - tail_open) / tail_open * 100.0
        tail_vols = [_safe_float(r.get("vol")) for r in tail_slice]
        tail_vols = [v for v in tail_vols if v is not None]
        if tail_vols and avg_vol > 0:
            tail_avg_vol = sum(tail_vols) / len(tail_vols)
            tail_vol_ratio = tail_avg_vol / avg_vol

        thr_tail_ret = float(thresholds["tail_return_pct"])
        thr_tail_flat = float(thresholds["tail_flat_return_pct"])
        thr_tail_vol = float(thresholds["tail_vol_ratio"])
        if tail_return_pct is not None:
            if abs(tail_return_pct) <= thr_tail_flat:
                tail_behavior = "Tail_Flat"
            elif tail_vol_ratio is not None and tail_vol_ratio >= thr_tail_vol and tail_return_pct >= thr_tail_ret:
                tail_behavior = "Tail_Buying"
            elif tail_vol_ratio is not None and tail_vol_ratio >= thr_tail_vol and tail_return_pct <= -thr_tail_ret:
                tail_behavior = "Tail_Selling"

    # intraday_pattern（简化版：用 gap + day_return + close_pos + 振幅）
    intraday_pattern = "Unknown"
    if day_return_pct is not None and close_pos_intraday is not None:
        flat_range = day_return_pct is not None and abs(day_return_pct) < 0.5 and (intraday_range_pct is not None and intraday_range_pct < 2.0)
        if flat_range:
            intraday_pattern = "Flat_Range"
        elif gap_pct is not None and gap_pct >= gap_small and day_return_pct < -0.3:
            intraday_pattern = "GapUp_Selloff"
        elif gap_pct is not None and gap_pct <= -gap_small and day_return_pct > 0.3:
            intraday_pattern = "GapDown_Rebound"
        elif day_return_pct > 0 and close_pos_intraday >= 0.7:
            intraday_pattern = "Close_Near_High"
        elif day_return_pct < 0 and close_pos_intraday <= 0.3:
            intraday_pattern = "Close_Near_Low"
        else:
            intraday_pattern = "Range_Mid"

    # intraday_mood（简化版：强弱/波动/事件驱动）
    intraday_mood = "Neutral"
    news_thr = float(thresholds.get("news_driven_spikes_min_avg_bar_return_abs_pct", 0.6))
    if day_return_pct is not None:
        if day_return_pct >= 1.0 and (close_vs_vwap_pct is None or close_vs_vwap_pct >= 0) and up_bar_count > down_bar_count:
            intraday_mood = "Strong_Buying"
        elif day_return_pct <= -1.0 and (close_vs_vwap_pct is None or close_vs_vwap_pct <= 0) and down_bar_count > up_bar_count:
            intraday_mood = "Strong_Selling"
        elif avg_bar_return_abs_pct is not None and avg_bar_return_abs_pct >= 1.0 and (spike_up_count + spike_down_count) >= 2:
            intraday_mood = "Two_Way_Volatile"
        elif (abs(day_return_pct) < 0.3) and (avg_bar_return_abs_pct is not None and avg_bar_return_abs_pct < 0.5) and not spike_events:
            intraday_mood = "Calm_Neutral"
        elif spike_events and (avg_bar_return_abs_pct is not None and avg_bar_return_abs_pct >= news_thr):
            intraday_mood = "News_Driven_Spikes"

    core_metrics: Dict[str, Any] = {
        "n_bars": n,
        "data_start_time": times[0] if times else None,
        "data_end_time": times[-1] if times else None,
        "prev_close": prev_close,
        "first_open": first_open,
        "last_close": last_close,
        "gap_pct": gap_pct,
        "day_return_pct": day_return_pct,
        "day_high": day_high,
        "day_low": day_low,
        "intraday_range_pct": intraday_range_pct,
        "close_pos_intraday": close_pos_intraday,
        "vwap": vwap,
        "close_vs_vwap_pct": close_vs_vwap_pct,
        "avg_vol_30m": avg_vol,
        "up_bar_count": up_bar_count,
        "down_bar_count": down_bar_count,
        "large_up_bar_count": large_up_bar_count,
        "large_down_bar_count": large_down_bar_count,
        "avg_bar_return_pct": avg_bar_return_pct,
        "avg_bar_return_abs_pct": avg_bar_return_abs_pct,
        "max_bar_return_pct": max_bar_return_pct,
        "max_vol_ratio": max_vol_ratio,
        "spike_event_count": len(spike_events),
        "spike_up_count": spike_up_count,
        "spike_down_count": spike_down_count,
        "volume_spike_count": volume_spike_count,
        "tail_window_bars": tail_window,
        "tail_return_pct": tail_return_pct,
        "tail_vol_ratio": tail_vol_ratio,
    }

    derived_signals = {
        "gap_type": gap_type,
        "intraday_pattern": intraday_pattern,
        "intraday_mood": intraday_mood,
        "tail_behavior": tail_behavior,
    }

    gap_explain = (
        f"prev_close(日线前一交易日close)={_fmt_num(prev_close,2)}，首开={_fmt_num(first_open,2)}，gap={_fmt_num(gap_pct,2)}%（阈值：小>{gap_small:.1f}%/大>{gap_large:.1f}%），gap_type={gap_type}。"
    )
    pattern_explain = (
        f"尾收={_fmt_num(last_close,2)}，相对前收日涨跌={_fmt_num(day_return_pct,2)}%，振幅={_fmt_num(intraday_range_pct,2)}%，收盘区间位置={_fmt_ratio_pct(close_pos_intraday,1)}，"
        f"判定intraday_pattern={intraday_pattern}。"
    )
    spike_explain = (
        f"事件触发规则=单bar(|return|>=±{bar_spike_pct_thr:.1f}%) OR (vol_ratio>={vol_spike_mult_thr:.1f}×均量)；"
        f"最大单bar波动={_fmt_num(max_bar_return_pct,2)}%，最大vol_ratio={_fmt_num(max_vol_ratio,2)}；"
        f"事件计数：SurgeUp={spike_up_count}，SurgeDown={spike_down_count}，VolumeSpike={volume_spike_count}，共{len(spike_events)}。"
    )
    tail_ret_thr = float(thresholds["tail_return_pct"])
    tail_vol_thr = float(thresholds["tail_vol_ratio"])
    tail_flat_thr = float(thresholds["tail_flat_return_pct"])
    tail_explain = (
        f"尾盘窗口={tail_window}根，tail_return={_fmt_num(tail_return_pct,2)}%（平盘阈值±{tail_flat_thr:.1f}%/强势阈值±{tail_ret_thr:.1f}%），"
        f"tail_vol_ratio={_fmt_num(tail_vol_ratio,2)}（阈值>={tail_vol_thr:.1f}），tail_behavior={tail_behavior}。"
    )
    mood_explain = (
        f"bar统计：上涨{up_bar_count}根/下跌{down_bar_count}根，|bar_return|均值={_fmt_num(avg_bar_return_abs_pct,2)}%；"
        f"close_vs_vwap={_fmt_num(close_vs_vwap_pct,2)}%；"
        f"News_Driven_Spikes条件：spike_events>=1 且 |bar_return|均值>={news_thr:.1f}%；intraday_mood={intraday_mood}。"
    )
    summary_explain = (
        f"日内总结：gap_type={gap_type}，pattern={intraday_pattern}，mood={intraday_mood}，tail={tail_behavior}；"
        f"关键量化：day_return={_fmt_num(day_return_pct,2)}%，range={_fmt_num(intraday_range_pct,2)}%，events={len(spike_events)}。"
    )

    tags: List[str] = []
    if gap_type != "Unknown":
        tags.append(f"Gap:{gap_type}")
    if intraday_pattern != "Unknown":
        tags.append(f"Pattern:{intraday_pattern}")
    if intraday_mood != "Neutral":
        tags.append(f"Mood:{intraday_mood}")
    if tail_behavior != "Neutral":
        tags.append(f"Tail:{tail_behavior}")
    if spike_events_sorted:
        tags.append("Events:Yes")

    block: Dict[str, Any] = {
        "core_metrics": core_metrics,
        "derived_signals": derived_signals,
        "spike_events": spike_events_sorted,
        "explanations": {
            "pattern_explain_zh": pattern_explain,
            "gap_explain_zh": gap_explain,
            "spike_explain_zh": spike_explain,
            "tail_explain_zh": tail_explain,
            "mood_explain_zh": mood_explain,
            "summary_explain_zh": summary_explain,
            "tags_zh": tags,
        },
        "data_warning": data_warning,
    }

    source_slice = {
        "timeframe": "intraday_30m",
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "data_start_time": core_metrics.get("data_start_time"),
        "data_end_time": core_metrics.get("data_end_time"),
        "n_records": core_metrics.get("n_bars"),
    }

    evidence: List[Dict[str, Any]] = []
    for metric, unit, window, threshold, comparator in [
        ("gap_pct", "%", 1, None, "(first_open-prev_close)/prev_close"),
        ("day_return_pct", "%", 1, None, "(last_close-prev_close)/prev_close"),
        ("intraday_range_pct", "%", 1, None, "(high-low)/ref_price"),
        ("close_pos_intraday", "ratio", 1, None, "(close-low)/(high-low)"),
        ("vwap", "price", 1, None, "sum(amount)/sum(vol) or sum(tp*vol)/sum(vol)"),
        ("close_vs_vwap_pct", "%", 1, None, "(close-vwap)/vwap"),
        ("avg_bar_return_abs_pct", "%", 1, None, "mean(abs((close-open)/open))"),
        ("max_bar_return_pct", "%", 1, thresholds.get("intraday_bar_spike_pct"), "abs(bar_return)>=thr"),
        ("max_vol_ratio", "ratio", 1, thresholds.get("intraday_vol_spike_multiple"), "vol_ratio>=thr"),
        ("tail_return_pct", "%", 1, thresholds.get("tail_return_pct"), ">= thr_tail_return"),
        ("tail_vol_ratio", "ratio", 1, thresholds.get("tail_vol_ratio"), ">= thr_tail_vol"),
        ("spike_event_count", "count", 1, 1, ">=1 means has events"),
    ]:
        evidence.append(
            {
                "id": f"intraday.{metric}",
                "metric": metric,
                "value": core_metrics.get(metric),
                "unit": unit,
                "window": window,
                "threshold": threshold,
                "comparator": comparator,
                "source_slice": source_slice,
            }
        )
    for metric in ["gap_type", "intraday_pattern", "intraday_mood", "tail_behavior"]:
        evidence.append(
            {
                "id": f"intraday.signal.{metric}",
                "metric": metric,
                "value": derived_signals.get(metric),
                "unit": "label",
                "window": 1,
                "threshold": None,
                "comparator": "rule-based",
                "source_slice": source_slice,
            }
        )

    if spike_events_sorted:
        evidence.append(
            {
                "id": "intraday.spike_events",
                "metric": "spike_events",
                "value": spike_events_sorted,
                "unit": "list",
                "window": 1,
                "threshold": None,
                "comparator": "filters: abs(bar_return_pct)>=thr OR vol_ratio>=thr (VolumeSpike separated)",
                "source_slice": source_slice,
            }
        )

    return block, evidence


def _as_str_or_empty(x: Any) -> str:
    if isinstance(x, str):
        return x
    return ""


def _build_ai_compact_view(
    daily_block: Dict[str, Any],
    short_term_block: Dict[str, Any],
    intraday_block: Dict[str, Any],
    end_date_yyyymmdd: Optional[str],
) -> Dict[str, Any]:
    """基于现有三个 block，构建一个给 AI 用的精简视图。

    约束：
    - 不新增任何计算，只做字段筛选 + 整理
    - summary_zh 缺失时统一输出空串
    - key_metrics 使用 _safe_float 过滤 NaN/非数值为 None
    """

    # ---- 日线（120d） ----
    d_core = (daily_block.get("core_metrics") if isinstance(daily_block, dict) else None) or {}
    d_sig = (daily_block.get("derived_signals") if isinstance(daily_block, dict) else None) or {}
    d_exp = (daily_block.get("explanations") if isinstance(daily_block, dict) else None) or {}

    daily_view: Dict[str, Any] = {
        "timeframe": "1d",
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "signals": {
            "trend_regime": d_sig.get("trend_regime"),
            "trend_phase": d_sig.get("trend_phase"),
            "volatility_level": d_sig.get("volatility_level"),
            "volume_health": d_sig.get("volume_health"),
            "risk_flag": d_sig.get("risk_flag"),
        },
        "key_metrics": {
            "close_last": _safe_float(d_core.get("close_last")),
            "ret_20d_pct": _safe_float(d_core.get("ret_20d_pct")),
            "ret_60d_pct": _safe_float(d_core.get("ret_60d_pct")),
            "close_pos_120d": _safe_float(d_core.get("close_pos_120d")),
            "dist_from_120d_high_pct": _safe_float(d_core.get("dist_from_120d_high_pct")),
            "dist_from_120d_low_pct": _safe_float(d_core.get("dist_from_120d_low_pct")),
            "atr20_pct": _safe_float(d_core.get("atr20_pct")),
            "max_drawdown20_pct": _safe_float(d_core.get("max_drawdown20_pct")),
        },
        "summary_zh": {
            "trend": _as_str_or_empty(d_exp.get("trend_explain_zh")),
            "volume": _as_str_or_empty(d_exp.get("volume_explain_zh")),
            "risk": _as_str_or_empty(d_exp.get("risk_explain_zh")),
        },
        "tags_zh": list(d_exp.get("tags_zh") or []) if isinstance(d_exp.get("tags_zh"), list) else [],
    }

    # ---- 短期（5日1小时） ----
    s_core = (short_term_block.get("core_metrics") if isinstance(short_term_block, dict) else None) or {}
    s_sig = (short_term_block.get("derived_signals") if isinstance(short_term_block, dict) else None) or {}
    s_exp = (short_term_block.get("explanations") if isinstance(short_term_block, dict) else None) or {}

    short_term_view: Dict[str, Any] = {
        "timeframe": "1h_5d",
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "signals": {
            "hourly_trend": s_sig.get("hourly_trend"),
            "short_term_position": s_sig.get("short_term_position"),
            "pullback_quality": s_sig.get("pullback_quality"),
            "pullback_detected": s_core.get("pullback_detected"),
        },
        "key_metrics": {
            "close_last": _safe_float(s_core.get("close_last")),
            "close_pos_5d_range": _safe_float(s_core.get("close_pos_5d_range")),
            "trend_slope_pct_per_bar": _safe_float(s_core.get("trend_slope_pct_per_bar")),
            "trend_fit_r2": _safe_float(s_core.get("trend_fit_r2")),
            "max_drawdown_pct_from_peak": _safe_float(s_core.get("max_drawdown_pct_from_peak")),
        },
        "summary_zh": {
            "short_term": _as_str_or_empty(s_exp.get("short_term_explain_zh")),
        },
        "tags_zh": list(s_exp.get("tags_zh") or []) if isinstance(s_exp.get("tags_zh"), list) else [],
    }

    # ---- 日内（当日30min） ----
    i_core = (intraday_block.get("core_metrics") if isinstance(intraday_block, dict) else None) or {}
    i_sig = (intraday_block.get("derived_signals") if isinstance(intraday_block, dict) else None) or {}
    i_exp = (intraday_block.get("explanations") if isinstance(intraday_block, dict) else None) or {}

    intraday_view: Dict[str, Any] = {
        "timeframe": "30m_intraday",
        "end_date_yyyymmdd": end_date_yyyymmdd,
        "signals": {
            "gap_type": i_sig.get("gap_type"),
            "intraday_pattern": i_sig.get("intraday_pattern"),
            "intraday_mood": i_sig.get("intraday_mood"),
            "tail_behavior": i_sig.get("tail_behavior"),
        },
        "key_metrics": {
            "gap_pct": _safe_float(i_core.get("gap_pct")),
            "day_return_pct": _safe_float(i_core.get("day_return_pct")),
            "intraday_range_pct": _safe_float(i_core.get("intraday_range_pct")),
            "close_pos_intraday": _safe_float(i_core.get("close_pos_intraday")),
            "close_vs_vwap_pct": _safe_float(i_core.get("close_vs_vwap_pct")),
            "spike_event_count": _safe_float(i_core.get("spike_event_count")),
        },
        "summary_zh": {
            "gap": _as_str_or_empty(i_exp.get("gap_explain_zh")),
            "pattern": _as_str_or_empty(i_exp.get("pattern_explain_zh")),
            "spike": _as_str_or_empty(i_exp.get("spike_explain_zh")),
            "tail": _as_str_or_empty(i_exp.get("tail_explain_zh")),
            "mood": _as_str_or_empty(i_exp.get("mood_explain_zh")),
            "summary": _as_str_or_empty(i_exp.get("summary_explain_zh")),
        },
        "tags_zh": list(i_exp.get("tags_zh") or []) if isinstance(i_exp.get("tags_zh"), list) else [],
    }

    global_tags: List[str] = []
    for tags in (daily_view.get("tags_zh") or [], short_term_view.get("tags_zh") or [], intraday_view.get("tags_zh") or []):
        if not isinstance(tags, list):
            continue
        for t in tags:
            if not isinstance(t, str):
                continue
            if t not in global_tags:
                global_tags.append(t)

    return {
        "schema_version": "1.0",
        "daily": daily_view,
        "short_term": short_term_view,
        "intraday": intraday_view,
        "global_tags_zh": global_tags,
    }
