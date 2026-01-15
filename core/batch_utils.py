# core/batch_utils.py
"""批量处理工具函数"""
from __future__ import annotations
import csv
from pathlib import Path
from typing import List
from datetime import datetime
from core.schemas import InputPayload, BatchConfig


def load_batch_from_csv(csv_path: str, max_concurrent: int = 3, model_profile: str = "qwen-qvq") -> BatchConfig:
    """
    从 CSV 文件加载批量配置
    
    CSV 格式：
    stock_code,stock_name,end_date,model_profile,news_lookback_days,tushare_lookback_trading_days,tushare_flash_news_lookback_days
    600519.SH,贵州茅台,20251230,qwen-qvq,30,14,30
    
    Args:
        csv_path: CSV文件路径
        max_concurrent: 最大并发数（默认3）
        model_profile: 默认模型配置（CSV中未指定时使用，默认 qwen-qvq）
    """
    stocks = []
    
    with open(csv_path, 'r', encoding='utf-8-sig') as f:  # utf-8-sig 处理BOM
        reader = csv.DictReader(f)
        for idx, row in enumerate(reader, 1):
            # 跳过空行或注释行
            stock_code = row.get('stock_code', '').strip()
            if not stock_code or stock_code.startswith('#'):
                continue
            
            # 解析CSV行
            try:
                payload = InputPayload(
                    stock_code=stock_code,
                    stock_name=row['stock_name'].strip(),
                    end_date=row['end_date'].strip(),
                    model_profile=row.get('model_profile', model_profile).strip() or model_profile,  # 🆕 支持CSV指定模型
                    news_lookback_days=int(row.get('news_lookback_days', 30)),
                    tushare_lookback_trading_days=int(row.get('tushare_lookback_trading_days', 14)),
                    tushare_flash_news_lookback_days=int(row.get('tushare_flash_news_lookback_days', 30)),
                )
                
                # 自动查找图片
                print(f"\n[{idx}] 加载: {payload.stock_name} ({payload.stock_code}) @ {payload.end_date}")
                payload.auto_find_images()
                stocks.append(payload)
                
            except Exception as e:
                print(f"❌ 第{idx}行解析失败: {e}")
                continue
    
    if not stocks:
        raise ValueError(f"CSV文件 {csv_path} 中没有有效的股票数据")
    
    print(f"\n✅ 成功加载 {len(stocks)} 个股票配置")
    return BatchConfig(stocks=stocks, max_concurrent=max_concurrent)


def create_template_csv(output_path: str = None):
    """创建 CSV 模板文件（带时间戳命名）"""
    if output_path is None:
        timestamp = datetime.now().strftime("%y%m%d")
        output_path = f"inputs/batch_config_{timestamp}.csv"
    
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        
        # 写入表头
        writer.writerow([
            'stock_code',
            'stock_name',
            'end_date',
            'model_profile',           # 🆕 模型配置（可选，留空使用默认）
            'news_lookback_days',
            'tushare_lookback_trading_days',
            'tushare_flash_news_lookback_days'
        ])
        
        # 写入示例数据（model_profile 留空表示使用默认）
        writer.writerow(['600519.SH', '贵州茅台', '20251230', '', '30', '14', '30'])
        writer.writerow(['000858.SZ', '五粮液', '20251230', 'qwen-qvq', '30', '14', '30'])
        writer.writerow(['600887.SH', '伊利股份', '20251229', 'deepseek-chat', '30', '14', '30'])
        writer.writerow(['# 注释行示例', '', '', '', '', '', ''])
    
    print(f"✅ CSV模板已创建: {output_path}")
    print(f"\n📝 说明:")
    print(f"  - stock_code: 含交易所代号（如 600519.SH）")
    print(f"  - end_date: 格式 YYYYMMDD（如 20251230）")
    print(f"  - model_profile: 模型配置（留空使用默认 qwen-qvq）")
    print(f"  - news_lookback_days: 默认30天")
    print(f"  - tushare_lookback_trading_days: 默认14个交易日")
    print(f"  - tushare_flash_news_lookback_days: 默认30天")
    print(f"\n📸 图片命名规范:")
    print(f"  inputs/{{股票代码}}_{{end_date}}_{{周期}}.png")
    print(f"  示例: inputs/600519_20251230_day.png")
    print(f"       inputs/600519_20251230_5days.png")
    print(f"       inputs/600519_20251230_120days.png")
    
    return output_path
