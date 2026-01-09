# core/aggregator.py
"""
数据聚合器：整理、去杂、清晰化三个数据源
目标：把 Tushare/News/KeyPoint 三个来源的数据整理成统一的、结构清晰的格式
"""
from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Optional
from core.schemas import Context


async def run_data_aggregator(ctx: Context) -> Context:
    """
    数据聚合器主函数
    
    输入依赖：
    - ctx.Analyst_Aligned_10D（Tushare 对齐数据）
    - ctx.Raw_News（RSS 新闻）
    - ctx.Raw_KeyPoint_Analysis（K线关键点分析）
    
    输出：
    - ctx.AggregatedData（聚合后的标准化数据）
    """
    try:
        stock_name = ctx.input.stock_name
        stock_code = ctx.input.stock_code
        end_date = ctx.input.end_date
        
        # 1) 检查数据源状态
        data_sources = _check_data_sources(ctx)
        
        # 2) 整理三个数据源
        market_data = _aggregate_market_data(getattr(ctx, "Analyst_Aligned_10D", None))
        news_data = _aggregate_news_data(getattr(ctx, "Raw_News", None), end_date)
        kline_analysis = _aggregate_kline_analysis(getattr(ctx, "Raw_KeyPoint_Analysis", None))
        
        # 3) 收集全局警告
        global_warnings = []
        global_warnings.extend(market_data.get("warnings", []))
        global_warnings.extend(news_data.get("warnings", []))
        global_warnings.extend(kline_analysis.get("warnings", []))
        
        # 4) 汇总输出
        ctx.AggregatedData = {
            "schema_version": "1.0",
            "aggregated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "stock_info": {
                "name": stock_name,
                "code": stock_code,
                "end_date": end_date,
            },
            "data_sources": data_sources,
            "market_data": market_data,
            "news_data": news_data,
            "kline_analysis": kline_analysis,
            "global_warnings": global_warnings,
            "global_errors": [],
        }
        
    except Exception as e:
        ctx.AggregatedData = {
            "schema_version": "1.0",
            "aggregated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "stock_info": {
                "name": ctx.input.stock_name,
                "code": ctx.input.stock_code,
                "end_date": ctx.input.end_date,
            },
            "global_errors": [f"{type(e).__name__}: {e}"],
        }
        ctx.errors.append(f"[data_aggregator] {type(e).__name__}: {e}")
    
    return ctx


def _check_data_sources(ctx: Context) -> Dict[str, Any]:
    """
    检查三个数据源的可用性
    
    Returns:
        data_sources: 各数据源的状态信息
    """
    tushare_data = getattr(ctx, "Analyst_Aligned_10D", None)
    news_data = getattr(ctx, "Raw_News", None)
    keypoint_data = getattr(ctx, "Raw_KeyPoint_Analysis", None)
    
    # Tushare 状态
    tushare_available = bool(tushare_data and isinstance(tushare_data, dict) and tushare_data.get("rows"))
    tushare_count = len(tushare_data.get("rows", [])) if tushare_data and isinstance(tushare_data, dict) else 0
    tushare_dates = tushare_data.get("trade_dates", []) if tushare_data and isinstance(tushare_data, dict) else []
    
    # News 状态
    news_available = bool(news_data and isinstance(news_data, dict) and news_data.get("items"))
    news_count = news_data.get("count", 0) if news_data and isinstance(news_data, dict) else 0
    news_items = news_data.get("items", []) if news_data and isinstance(news_data, dict) else []
    
    # KeyPoint 状态
    keypoint_available = bool(keypoint_data and isinstance(keypoint_data, dict))
    has_image = False
    overall_trend = None
    if keypoint_data and isinstance(keypoint_data, dict):
        inputs = keypoint_data.get("inputs", {})
        if isinstance(inputs, dict):
            images = inputs.get("images", {})
            if isinstance(images, dict):
                has_image = bool(images.get("day_Line"))
        
        overall = keypoint_data.get("overall_trend", {})
        if isinstance(overall, dict):
            overall_trend = overall.get("bias")
    
    return {
        "tushare": {
            "available": tushare_available,
            "trading_days_count": tushare_count,
            "date_range": [tushare_dates[0], tushare_dates[-1]] if len(tushare_dates) >= 2 else [],
            "latest_trade_date": tushare_dates[-1] if tushare_dates else None,
        },
        "news": {
            "available": news_available,
            "count": news_count,
            "date_range": [
                news_items[-1].get("news_time", "")[:10] if news_items else None,
                news_items[0].get("news_time", "")[:10] if news_items else None,
            ] if news_items else [],
            "latest_news_date": news_items[0].get("news_time", "")[:10] if news_items else None,
        },
        "kline_keypoints": {
            "available": keypoint_available,
            "has_image_evidence": has_image,
            "overall_trend_bias": overall_trend,
        }
    }


def _aggregate_market_data(tushare_data: Optional[Dict]) -> Dict[str, Any]:
    """
    整理 Tushare 市场数据
    
    功能：
    1. 提取最新一日快照
    2. 计算周期统计摘要
    3. 标记关键交易日
    
    Args:
        tushare_data: ctx.Analyst_Aligned_10D
    
    Returns:
        market_data: 整理后的市场数据
    """
    if not tushare_data or not isinstance(tushare_data, dict):
        return {"available": False, "warnings": ["Tushare 数据缺失"]}
    
    rows = tushare_data.get("rows", [])
    if not rows:
        return {"available": False, "warnings": ["Tushare 数据为空"]}
    
    # 最新一日快照
    latest = rows[-1] if rows else {}
    
    # 计算周期统计
    closes = [r.get("close") for r in rows if r.get("close") is not None]
    turnover_rates = [r.get("turnover_rate") for r in rows if r.get("turnover_rate") is not None]
    pct_chgs = [r.get("pct_chg") for r in rows if r.get("pct_chg") is not None]
    
    period_summary = {
        "max_close": max(closes) if closes else None,
        "min_close": min(closes) if closes else None,
        "avg_close": round(sum(closes) / len(closes), 2) if closes else None,
        "total_pct_chg": round(sum(pct_chgs), 2) if pct_chgs else None,
        "max_single_day_pct_chg": round(max(pct_chgs), 2) if pct_chgs else None,
        "min_single_day_pct_chg": round(min(pct_chgs), 2) if pct_chgs else None,
        "avg_turnover_rate": round(sum(turnover_rates) / len(turnover_rates), 3) if turnover_rates else None,
    }
    
    # 标记关键日
    key_days = []
    
    # 涨幅最大日
    if pct_chgs:
        max_pct_chg = max(pct_chgs)
        for r in rows:
            if r.get("pct_chg") == max_pct_chg:
                key_days.append({
                    "trade_date": r.get("trade_date"),
                    "tag": "涨幅最大日",
                    "pct_chg": max_pct_chg,
                })
                break
    
    # 跌幅最大日（如果有负值）
    if pct_chgs and min(pct_chgs) < 0:
        min_pct_chg = min(pct_chgs)
        for r in rows:
            if r.get("pct_chg") == min_pct_chg:
                key_days.append({
                    "trade_date": r.get("trade_date"),
                    "tag": "跌幅最大日",
                    "pct_chg": min_pct_chg,
                })
                break
    
    # 换手率最高日
    if turnover_rates:
        max_turnover = max(turnover_rates)
        for r in rows:
            if r.get("turnover_rate") == max_turnover:
                key_days.append({
                    "trade_date": r.get("trade_date"),
                    "tag": "换手率最高日",
                    "turnover_rate": max_turnover,
                })
                break
    
    return {
        "available": True,
        "basis": tushare_data.get("basis", "daily_basic + stk_factor_pro"),
        "lookback_days": len(rows),
        "latest_snapshot": latest,
        "historical_days": rows,
        "period_summary": period_summary,
        "key_days": key_days,
        "warnings": tushare_data.get("warnings", []),
    }


def _aggregate_news_data(news_data: Optional[Dict], end_date: str) -> Dict[str, Any]:
    """
    整理新闻数据
    
    功能：
    1. 给每条新闻增加优先级标签（high/medium/low）
    2. 计算时间分布统计
    3. 统计来源分布
    
    Args:
        news_data: ctx.Raw_News
        end_date: 复盘日期（YYYYMMDD）
    
    Returns:
        news_data: 整理后的新闻数据
    """
    if not news_data or not isinstance(news_data, dict):
        return {"available": False, "warnings": ["新闻数据缺失"]}
    
    items = news_data.get("items", [])
    if not items:
        return {"available": False, "warnings": ["新闻数据为空"]}
    
    try:
        end_date_dt = datetime.strptime(end_date, "%Y%m%d")
    except ValueError:
        # 如果日期格式错误，尝试其他格式
        try:
            end_date_dt = datetime.strptime(end_date, "%Y-%m-%d")
        except ValueError:
            return {"available": False, "warnings": [f"日期格式错误: {end_date}"]}
    
    # 给每条新闻增加 priority 和 days_ago
    for item in items:
        news_time_str = item.get("news_time", "")
        if news_time_str:
            try:
                news_dt = datetime.strptime(news_time_str, "%Y-%m-%d %H:%M:%S")
                days_ago = (end_date_dt - news_dt).days
                item["days_ago"] = days_ago
                
                # 简单优先级规则
                source = item.get("source", "").lower()
                if days_ago <= 3:
                    item["priority"] = "high"
                elif days_ago <= 7:
                    item["priority"] = "medium"
                else:
                    item["priority"] = "low"
                
                # 权威来源提升优先级
                if any(k in source for k in ["证券时报", "财经网", "新华社", "中国证券报", "上海证券报"]):
                    if item["priority"] == "medium":
                        item["priority"] = "high"
                    elif item["priority"] == "low":
                        item["priority"] = "medium"
            except ValueError:
                item["priority"] = "low"
                item["days_ago"] = None
        else:
            item["priority"] = "low"
            item["days_ago"] = None
    
    # 时间分布统计
    temporal_dist = {
        "last_3_days": sum(1 for it in items if it.get("days_ago") is not None and it["days_ago"] <= 3),
        "last_7_days": sum(1 for it in items if it.get("days_ago") is not None and it["days_ago"] <= 7),
        "last_30_days": len(items),
    }
    
    # 来源统计
    source_dist = {}
    for it in items:
        src = it.get("source", "未知来源")
        source_dist[src] = source_dist.get(src, 0) + 1
    
    return {
        "available": True,
        "lookback_days": news_data.get("lookback_days", 30),
        "total_count": len(items),
        "items": items,
        "temporal_distribution": temporal_dist,
        "source_distribution": source_dist,
        "warnings": [],
    }


def _aggregate_kline_analysis(keypoint_data: Optional[Dict]) -> Dict[str, Any]:
    """
    整理 K线关键点分析
    
    功能：
    1. 保留原始结构（已经很清晰）
    2. 增加元信息（是否有图片证据）
    
    Args:
        keypoint_data: ctx.Raw_KeyPoint_Analysis
    
    Returns:
        kline_analysis: 整理后的关键点分析
    """
    if not keypoint_data or not isinstance(keypoint_data, dict):
        return {"available": False, "warnings": ["KeyPoint 分析缺失"]}
    
    # 检查是否有图片证据
    has_image = False
    inputs = keypoint_data.get("inputs", {})
    if isinstance(inputs, dict):
        images = inputs.get("images", {})
        if isinstance(images, dict):
            has_image = bool(images.get("day_Line"))
    
    # 尝试解析 raw_text（如果是 JSON 字符串）
    raw_text = keypoint_data.get("raw_text", "")
    timeframes = {}
    overall_trend = {}
    notes_for_analyst = ""
    
    if raw_text:
        try:
            import json
            parsed = json.loads(raw_text)
            timeframes = parsed.get("timeframes", {})
            overall_trend = parsed.get("overall_trend", {})
            notes_for_analyst = parsed.get("notes_for_analyst", "")
        except (json.JSONDecodeError, TypeError):
            # 如果解析失败，保留原始文本
            notes_for_analyst = raw_text
    
    return {
        "available": True,
        "has_image_evidence": has_image,
        "timeframes": timeframes,
        "overall_trend": overall_trend,
        "notes_for_analyst": notes_for_analyst,
        "warnings": [],
    }
