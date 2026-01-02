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
import shutil
from pathlib import Path
from datetime import datetime


def save_json(path: str, data) -> str:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def make_backup_dir(stock_name: str) -> str:
    ts = datetime.now().strftime("%y%m%d-%H-%M")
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

