# core/schemas.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from pathlib import Path


class InputPayload(BaseModel):
    # 你在 Dify 里已有的字段名（严格沿用）
    stock_name: str
    stock_code: str

    # 你这里给了多个图字段名：K_Lines + day_Line + 5days_Line + 120days_KLine
    # 注意：Python变量不能以数字开头，所以内部用 five_days_Line 来存，导入/导出时再映射成 "5days_Line"
    K_Lines: Optional[str] = None          # 可放一个总的路径或描述
    day_Line: Optional[str] = None         # 图片路径（建议）
    five_days_Line: Optional[str] = Field(default=None, alias="5days_Line")  # alias映射
    one_twenty_days_KLine: Optional[str] = Field(default=None, alias="120days_KLine")

    end_date: str  # 复盘日期（建议格式 YYYY-MM-DD 或 YYYYMMDD）
    
    model_profile: str = "qwen-qvq"  # 🆕 模型配置名（默认通义千问多模态）

    # 新闻范围可调：默认30天
    news_lookback_days: int = 30
    # Tushare 范围可调：默认end_date当天
    tushare_lookback_trading_days: int = 14
    # Tushare 快讯范围可调：默认30天（与新闻一致）
    tushare_flash_news_lookback_days: int = 30

    # Other Data（默认研报 report_rc）；若你确认 doc_id=292 为其它 endpoint，可直接覆盖
    tushare_other_data_api_name: str = "report_rc"
    # 可选：指定 fields；为空则不带 fields 调用（避免字段不匹配导致接口报错）
    tushare_other_data_fields: Optional[str] = None

    class Config:
        populate_by_name = True
    
    def _normalize_date(self, date_str: str) -> str:
        """标准化日期格式为 YYYYMMDD"""
        date_str = date_str.replace("-", "").replace("/", "")
        return date_str
    
    def _extract_code(self) -> str:
        """提取纯股票代码（去除交易所后缀）"""
        # 600519.SH -> 600519
        return self.stock_code.split('.')[0]
    
    def auto_find_images(self, base_dir: str = "inputs") -> None:
        """
        根据命名规范自动查找图片：
        格式: {股票代码}_{end_date(YYYYMMDD)}_{时间周期}.png
        例如: 600519_20251230_day.png
        """
        base = Path(base_dir)
        code = self._extract_code()
        date_str = self._normalize_date(self.end_date)
        
        # 定义查找模式
        patterns = {
            'day_Line': [
                f"{code}_{date_str}_day.png",
                f"{code}_{date_str}_day.jpg"
            ],
            'five_days_Line': [
                f"{code}_{date_str}_5days.png",
                f"{code}_{date_str}_5days.jpg"
            ],
            'one_twenty_days_KLine': [
                f"{code}_{date_str}_120days.png",
                f"{code}_{date_str}_120days.jpg"
            ]
        }
        
        for field, file_patterns in patterns.items():
            if getattr(self, field) is None:  # 仅当未手动指定时才自动查找
                for pattern in file_patterns:
                    img_path = base / pattern
                    if img_path.exists():
                        setattr(self, field, str(img_path))
                        print(f"  ✓ 找到图片: {pattern}")
                        break


class BatchConfig(BaseModel):
    """批量处理配置"""
    stocks: List[InputPayload]
    max_concurrent: int = 3  # 默认并发数为3


class Context(BaseModel):
    """
    Context 就像“共享内存”：每个模块往这里写结果。
    """
    # 输入
    input: InputPayload

    # 第二步并行三路输出（字段名严格沿用）
    # Tushare 25日范围拉取（全字段备份用）
    Raw_Tushare_Daily_Basic_Range: Optional[Any] = None
    Raw_Tushare_Stk_Factor_Pro_Range: Optional[Any] = None

    # Phase A Raw（最终契约占位：阶段1先允许为 None）
    Raw_Kline_Intraday_30min: Optional[Any] = None
    Raw_Kline_5days_1hour: Optional[Any] = None
    Raw_Kline_120days_daily: Optional[Any] = None
    Raw_Flash_News: Optional[Any] = None
    Raw_Other_Data: Optional[Any] = None
    RSS_Raw_News: Optional[Any] = None

    # Phase B Collector（最终契约占位：阶段1先允许为 None）
    Collected_News: Optional[Any] = None
    Collected_Other_Data: Optional[Any] = None
    # 给分析师Agent的对齐数据（标准JSON、按日、可直接喂模型）
    Analyst_Aligned_10D: Optional[Any] = None

    # PR-2 新增：K线拟合数据（日内 30min + 5日 1h + 120日日K，用于模拟K线图）
    KLine_Fitting_Data: Optional[Any] = None
    # PR-2 新增：从 KLine_Fitting_Data 提取的硬证据
    KLineDataKeyPoints: Optional[Any] = None
    # PR-5 新增：数据聚合器输出（整理后的标准化数据，给 Analyst 使用）
    AggregatedData: Optional[Any] = None

    # 第三步分析师输出
    Raw_Market_Analysis: Optional[Any] = None

    # 第四步合规输出（最终发布）
    Market_Analysis: Optional[Any] = None

    # 运行信息（方便排错）
    errors: List[str] = Field(default_factory=list)
    meta: Dict[str, Any] = Field(default_factory=dict)
