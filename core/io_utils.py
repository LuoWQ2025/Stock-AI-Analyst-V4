# core/io_utils.py
from __future__ import annotations
from pathlib import Path
from datetime import datetime


def ensure_dir(path: str) -> None:
    Path(path).mkdir(parents=True, exist_ok=True)


def save_text(output_dir: str, filename: str, content: str) -> str:
    ensure_dir(output_dir)
    out_path = Path(output_dir) / filename
    out_path.write_text(content, encoding="utf-8")
    return str(out_path)


def make_default_filename(stock_code: str, end_date: str) -> str:
    # 文件名尽量稳定好找
    ts = datetime.now().strftime("%H%M%S")
    safe_date = end_date.replace("-", "")
    return f"{safe_date}_{stock_code}_{ts}.md"


# core/io_utils.py
import json
import math
import shutil
from pathlib import Path
from datetime import datetime


def _sanitize_for_json(obj):
    """将 NaN/Infinity 等不可序列化为标准 JSON 的值转换为 None。

    备注：pandas/numpy 的 to_dict 结果可能包含 numpy 标量与 NaN。
    这里做一次递归清洗，保证落盘 JSON 可被严格解析。
    """

    try:
        import numpy as np  # type: ignore

        numpy_floating = (np.floating,)
        numpy_integer = (np.integer,)
        numpy_bool = (np.bool_,)
    except Exception:
        numpy_floating = ()
        numpy_integer = ()
        numpy_bool = ()

    if obj is None:
        return None

    if isinstance(obj, bool):
        return obj
    if numpy_bool and isinstance(obj, numpy_bool):
        return bool(obj)

    if isinstance(obj, int):
        return obj
    if numpy_integer and isinstance(obj, numpy_integer):
        return int(obj)

    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if numpy_floating and isinstance(obj, numpy_floating):
        v = float(obj)
        if math.isnan(v) or math.isinf(v):
            return None
        return v

    if isinstance(obj, dict):
        return {str(k): _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, tuple):
        return [_sanitize_for_json(v) for v in obj]

    return obj


def save_json(path: str, data) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = _sanitize_for_json(data)
    path.write_text(
        json.dumps(clean, ensure_ascii=False, indent=2, allow_nan=False, default=str),
        encoding="utf-8",
    )
    return str(path)


def make_backup_dir(stock_name: str) -> str:
    ts = datetime.now().strftime("%y%m%d-%H%M")
    safe_name = stock_name.replace(" ", "_")
    backup_dir = Path("Backup") / f"{ts}_{safe_name}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    return str(backup_dir)


def copy_if_exists(src: str, dst_dir: str):
    if not src:
        return
    src_path = Path(src)
    if src_path.exists():
        shutil.copy(src_path, Path(dst_dir) / src_path.name)


def extract_pure_code(stock_code: str) -> str:
    """
    提取纯股票代码（去除交易所后缀）
    
    示例:
        600519.SH → 600519
        000858.SZ → 000858
    """
    return stock_code.split('.')[0]


def save_json_with_prefix(
    backup_dir: str,
    filename: str,
    data,
    stock_code: str,
    timestamp: str
) -> str:
    """
    保存JSON文件，自动添加前缀
    
    Args:
        backup_dir: 备份目录
        filename: 原始文件名（如 "Raw_News.json"）
        data: 要保存的数据
        stock_code: 股票代码（会自动提取纯代码部分）
        timestamp: 时间戳（格式: YYMMDD-HHMM）
    
    Returns:
        完整文件路径
    
    示例:
        save_json_with_prefix("Backup/251230-2038_贵州茅台", "Raw_News.json", 
                              data, "600519.SH", "251230-2038")
        → Backup/251230-2038_贵州茅台/600519_251230-2038_Raw_News.json
    """
    pure_code = extract_pure_code(stock_code)
    prefixed_filename = f"{pure_code}_{timestamp}_{filename}"
    full_path = Path(backup_dir) / prefixed_filename
    
    full_path.parent.mkdir(parents=True, exist_ok=True)
    full_path.write_text(
        json.dumps(_sanitize_for_json(data), ensure_ascii=False, indent=2, allow_nan=False, default=str),
        encoding="utf-8"
    )
    return str(full_path)


def save_markdown_backup(
    backup_dir: str,
    base_filename: str,
    data: dict,
    stock_code: str,
    timestamp: str,
    text_field_priority: list = None
) -> str:
    """
    将JSON数据保存为Markdown格式（带YAML元数据头）
    格式与现有 Market_Analysis.md 保持一致
    
    Args:
        backup_dir: 备份目录
        base_filename: 基础文件名（如 "Raw_Market_Analysis"）
        data: 包含分析文本的字典
        stock_code: 股票代码
        timestamp: 时间戳
        text_field_priority: 文本字段查找优先级列表
    
    Returns:
        完整文件路径，如果生成失败则返回 None
    """
    if not isinstance(data, dict):
        print(f"⚠️  {base_filename} 不是dict类型，跳过Markdown生成")
        return None
    
    # 查找文本内容（按优先级）
    if text_field_priority is None:
        text_field_priority = ["final_text", "raw_text", "text", "analysis"]
    
    content_text = None
    for field in text_field_priority:
        if field in data and data[field]:
            content_text = data[field]
            break
    
    if not content_text:
        print(f"⚠️  {base_filename} 中未找到文本内容，跳过Markdown生成")
        return None
    
    # 构建元数据头（与现有格式保持一致）
    model_name = data.get("model", "unknown-model")
    gen_time = data.get("generated_at", "unknown-time")
    
    # 组装Markdown内容（格式与现有代码一致）
    md_content = f"""---
model: {model_name}
generated_at: {gen_time}
---

{content_text}
"""
    
    # 保存文件
    pure_code = extract_pure_code(stock_code)
    md_filename = f"{pure_code}_{timestamp}_{base_filename}.md"
    full_path = Path(backup_dir) / md_filename
    
    full_path.write_text(md_content, encoding="utf-8")
    print(f"  ✓ Markdown备份: {md_filename}")
    return str(full_path)


def copy_with_prefix(
    src: str,
    dst_dir: str,
    stock_code: str,
    timestamp: str
) -> None:
    """
    复制文件并添加前缀
    
    Args:
        src: 源文件路径
        dst_dir: 目标目录
        stock_code: 股票代码
        timestamp: 时间戳（格式: YYMMDD-HHMM）
    
    示例:
        copy_with_prefix("inputs/day.png", "Backup/251230-2038_贵州茅台",
                        "600519.SH", "251230-2038")
        → Backup/251230-2038_贵州茅台/600519_251230-2038_day.png
    """
    if not src:
        return
    
    src_path = Path(src)
    if not src_path.exists():
        print(f"⚠️  图片文件不存在: {src}")
        return
    
    pure_code = extract_pure_code(stock_code)
    new_filename = f"{pure_code}_{timestamp}_{src_path.name}"
    dst_path = Path(dst_dir) / new_filename
    
    shutil.copy(src_path, dst_path)
    print(f"  ✓ 图片备份: {new_filename}")

