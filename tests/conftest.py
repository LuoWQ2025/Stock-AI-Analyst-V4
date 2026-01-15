from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def backup_dir(tmp_path: Path) -> str:
    d = tmp_path / "backup"
    d.mkdir(parents=True, exist_ok=True)
    return str(d)
