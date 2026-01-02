# core/schemas.py
from __future__ import annotations
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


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

    end_date: str  # 复盘日期（建议格式 YYYY-MM-DD）

    # 新闻范围可调：默认30天
    news_lookback_days: int = 30
    # Tushare 范围可调：默认end_date当天
    tushare_lookback_trading_days: int = 1


    class Config:
        populate_by_name = True


class Context(BaseModel):
    """
    Context 就像“共享内存”：每个模块往这里写结果。
    """
    # 输入
    input: InputPayload

    # 第二步并行三路输出（字段名严格沿用）
    Raw_KeyPoint_Analysis: Optional[Any] = None
    Raw_Tushare_Daily_Data: Optional[Any] = None
    Raw_News: Optional[Any] = None

    # 第三步分析师输出
    Raw_Market_Analysis: Optional[str] = None

    # 第四步合规输出（最终发布）
    Market_Analysis: Optional[str] = None

    # 运行信息（方便排错）
    errors: List[str] = []
    meta: Dict[str, Any] = {}
