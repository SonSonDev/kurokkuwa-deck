"""Atomic JSON files: a crash never leaves a half-written settings file."""
from __future__ import annotations

import json
from pathlib import Path

from .atomic import write_atomic


def write_json(path: Path, data) -> None:
    write_atomic(path, json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def read_json(path: Path):
    """The parsed file, or None when it does not exist. Raises ValueError/OSError when it is unreadable."""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
