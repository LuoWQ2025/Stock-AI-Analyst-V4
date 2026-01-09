# extractors/data_keypoint_extractor.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from core.schemas import Context


async def run_data_keypoint_extractor(ctx: Context) -> Context:
    """
    从 ctx.KLine_Fitting_Data 提取硬证据 → ctx.KLineDataKeyPoints
    
    输入依赖：ctx.KLine_Fitting_Data（由 tushare_collector 产出）
    输出：ctx.KLineDataKeyPoints
    """
    try:
        fitting_data = ctx.KLine_Fitting_Data
        
        # 1. 检查输入是否有效
        if not fitting_data or not isinstance(fitting_data, dict):
            ctx.KLineDataKeyPoints = _make_error_output(
                error="KLine_Fitting_Data 为空或格式错误"
            )
            return ctx
        
        # 2. 提取硬证据（调用核心函数）
        keypoints = _extract_keypoints_from_klines(fitting_data)
        
        # 3. 输出到 ctx
        ctx.KLineDataKeyPoints = keypoints
        
    except Exception as e:
        ctx.KLineDataKeyPoints = _make_error_output(
            error=f"{type(e).__name__}: {e}"
        )
        ctx.errors.append(f"[data_keypoint_extractor] {e}")
    
    return ctx


def _extract_keypoints_from_klines(fitting_data: Dict) -> Dict[str, Any]:
    """
    核心提取逻辑（纯 Python 计算）
    
    输入：KLine_Fitting_Data（包含三类K线）
    输出：KLineDataKeyPoints 结构
    """
    end_date = fitting_data.get("end_date_yyyymmdd")
    
    # 提取三类K线数据
    intraday_30min = fitting_data.get("intraday_30min", {}).get("records", [])
    days_1hour = fitting_data.get("5days_1hour", {}).get("records", [])
    days_120d = fitting_data.get("120days_daily", {}).get("records", [])
    
    # 分别提取每类K线的关键点
    intraday_keypoints = _analyze_intraday_30min(intraday_30min)
    days_5_keypoints = _analyze_5days_1hour(days_1hour)
    days_120_keypoints = _analyze_120days_daily(days_120d)
    
    # 汇总输出
    return {
        "schema_version": "1.0",
        "end_date_yyyymmdd": end_date,
        "timeframes": {
            "intraday_30min": intraday_keypoints,
            "5days_1hour": days_5_keypoints,
            "120days_daily": days_120_keypoints,
        },
        "warnings": fitting_data.get("warnings", []),
    }


def _analyze_intraday_30min(records: List[Dict]) -> Dict[str, Any]:
    """
    分析日内 30 分钟K线：识别"快速拉升/下跌、放量/缩量"
    
    简单策略（PR-2 目标：跑通，不追求精准）：
    - 找最大涨幅的一根K线（开盘到收盘涨幅 > 3%）
    - 找成交量最大的一根K线（vol > 平均的 2 倍）
    """
    if not records or len(records) < 2:
        return {
            "detected": False,
            "key_points": [],
            "summary": "数据不足",
        }
    
    key_points = []
    
    # 计算每根K线的涨跌幅和成交量
    for r in records:
        open_price = r.get("open")
        close_price = r.get("close")
        vol = r.get("vol")
        trade_time = r.get("trade_time")
        
        if open_price and close_price and open_price > 0:
            change_pct = (close_price - open_price) / open_price * 100
            
            # 关键点 1：单根K线大涨（> 3%）
            if change_pct > 3:
                key_points.append({
                    "type": "快速拉升",
                    "position": trade_time,
                    "value": f"+{change_pct:.2f}%",
                    "evidence": f"30min K线：开盘 {open_price} → 收盘 {close_price}",
                })
            
            # 关键点 2：单根K线大跌（< -3%）
            if change_pct < -3:
                key_points.append({
                    "type": "快速下跌",
                    "position": trade_time,
                    "value": f"{change_pct:.2f}%",
                    "evidence": f"30min K线：开盘 {open_price} → 收盘 {close_price}",
                })
    
    # 计算平均成交量
    vols = [r.get("vol") for r in records if r.get("vol")]
    avg_vol = sum(vols) / len(vols) if vols else 0
    
    for r in records:
        vol = r.get("vol")
        trade_time = r.get("trade_time")
        if vol and avg_vol > 0 and vol > avg_vol * 2:
            key_points.append({
                "type": "成交量异常",
                "position": trade_time,
                "value": f"{vol:.0f}（平均 {avg_vol:.0f}）",
                "evidence": f"成交量是平均的 {vol/avg_vol:.1f} 倍",
            })
    
    return {
        "detected": True,
        "key_points": key_points[:3],  # 最多保留 3 个
        "summary": f"日内共 {len(records)} 根 30min K线，识别到 {len(key_points)} 个关键点",
    }


def _analyze_5days_1hour(records: List[Dict]) -> Dict[str, Any]:
    """
    分析 5 日 1 小时K线：识别"连续拉升/阴跌、放量突破"
    
    简单策略：
    - 找最近一天的最高价/最低价
    - 判断是否突破前期高点
    """
    if not records or len(records) < 5:
        return {
            "detected": False,
            "key_points": [],
            "summary": "数据不足",
        }
    
    key_points = []
    
    # 取最近一根K线
    latest = records[-1]
    close = latest.get("close")
    high = latest.get("high")
    vol = latest.get("vol")
    
    # 取前期最高价
    prev_highs = [r.get("high") for r in records[:-1] if r.get("high")]
    prev_max_high = max(prev_highs) if prev_highs else 0
    
    # 关键点：突破前期高点
    if high and prev_max_high > 0 and high > prev_max_high:
        key_points.append({
            "type": "突破前期高点",
            "position": latest.get("trade_time"),
            "value": f"最高 {high}（前期高点 {prev_max_high}）",
            "evidence": f"当前K线最高价突破前期 {len(records)-1} 根K线的最高点",
        })
    
    return {
        "detected": True,
        "key_points": key_points[:3],
        "summary": f"5日共 {len(records)} 根 1h K线",
    }


def _analyze_120days_daily(records: List[Dict]) -> Dict[str, Any]:
    """
    分析 120 日日K线：识别"趋势方向、高低位、支撑压力"
    
    简单策略：
    - 当前价格在 120 日内的位置（百分位）
    - 是否在高位/低位
    """
    if not records or len(records) < 30:
        return {
            "detected": False,
            "key_points": [],
            "summary": "数据不足",
        }
    
    key_points = []
    
    # 取最新一天的收盘价
    latest = records[-1]
    close = latest.get("close")
    
    # 取 120 日内的最高价和最低价
    closes = [r.get("close") for r in records if r.get("close")]
    max_close = max(closes) if closes else 0
    min_close = min(closes) if closes else 0
    
    # 计算百分位
    if max_close > min_close and close:
        percentile = (close - min_close) / (max_close - min_close) * 100
        
        # 关键点：高位/低位判断
        if percentile > 80:
            key_points.append({
                "type": "高位运行",
                "position": latest.get("trade_date"),
                "value": f"百分位 {percentile:.1f}%",
                "evidence": f"当前价格 {close} 处于 120日区间的高位（最高 {max_close}，最低 {min_close}）",
            })
        elif percentile < 20:
            key_points.append({
                "type": "低位运行",
                "position": latest.get("trade_date"),
                "value": f"百分位 {percentile:.1f}%",
                "evidence": f"当前价格 {close} 处于 120日区间的低位",
            })
    
    return {
        "detected": True,
        "key_points": key_points[:3],
        "summary": f"120日共 {len(records)} 根日K",
    }


def _make_error_output(end_date: str = None, error: str = "") -> Dict[str, Any]:
    """当数据异常时，仍输出结构化的 error，避免下游崩溃"""
    return {
        "schema_version": "1.0",
        "end_date_yyyymmdd": end_date,
        "timeframes": {
            "intraday_30min": {"detected": False, "key_points": [], "summary": ""},
            "5days_1hour": {"detected": False, "key_points": [], "summary": ""},
            "120days_daily": {"detected": False, "key_points": [], "summary": ""},
        },
        "warnings": [],
        "error": error,
    }
