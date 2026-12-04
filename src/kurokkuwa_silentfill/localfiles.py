"""Choosing a file on this device by typing its path: `~` expansion and Tab completion. Pure (no Pygame)."""
from __future__ import annotations

import os
from pathlib import Path


def expand(text: str) -> Path:
    return Path(os.path.expanduser(text.strip()))


def complete_path(text: str, listdir=os.listdir) -> str:
    """`text` with Tab pressed: the longest common start of the matching names (a folder gets a trailing `/`).
    Hidden names are offered only once a leading dot is typed."""
    head, _, tail = text.rpartition("/")
    folder = expand(head + "/") if head or text.startswith("/") else Path.cwd()
    try:
        names = [n for n in listdir(folder) if n.startswith(tail) and (tail.startswith(".") or not n.startswith("."))]
    except OSError:
        return text
    if not names:
        return text
    common = os.path.commonprefix(names)
    prefix = text[: len(text) - len(tail)]
    done = prefix + common
    if len(names) == 1 and (folder / common).is_dir():
        done += "/"
    return done


def check_uploadable(path: Path) -> str:
    """Why this path cannot be uploaded: "missing", "folder", "unreadable" or "empty" ("" when it can). The screen
    turns the code into a translated sentence."""
    if not path.exists():
        return "missing"
    if path.is_dir():
        return "folder"
    if not os.access(path, os.R_OK):
        return "unreadable"
    if path.stat().st_size == 0:
        return "empty"
    return ""
