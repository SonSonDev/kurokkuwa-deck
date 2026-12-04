"""Renaming several items at once: the new names are computed first (pure), checked, then applied by the controller.

Modes: `numbering` (a template with {name} {ext} {n} {n:03} {date}), `replace` ("find=>with"), `lower`, `upper`, `title`."""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from .fileops import split_ext, validate_name
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

MODES = ("numbering", "replace", "lower", "upper", "title")
_FIELD = re.compile(r"\{(name|ext|n|date)(?::(0?\d+)d?)?\}")


def apply_template(template: str, stem: str, ext: str, n: int, date: str) -> str:
    def sub(m):
        key, width = m.group(1), m.group(2)
        if key == "name":
            return stem
        if key == "ext":
            return ext
        if key == "date":
            return date
        return str(n).zfill(int(width)) if width else str(n)
    return _FIELD.sub(sub, template)


def new_name(mode: str, arg: str, name: str, index: int, mtime: float = 0.0) -> str:
    stem, ext = split_ext(name)
    if mode == "numbering":
        has_ext = "{ext}" in arg
        out = apply_template(arg, stem, ext, index + 1, time.strftime("%Y-%m-%d", time.localtime(mtime)))
        return out if has_ext or not ext else out + ext
    if mode == "replace":
        find, sep, with_ = arg.partition("=>")
        return name.replace(find, with_) if sep and find else name
    if mode == "lower":
        return stem.lower() + ext.lower()
    if mode == "upper":
        return stem.upper() + ext.lower()
    if mode == "title":
        return " ".join(w[:1].upper() + w[1:].lower() for w in stem.split(" ")) + ext.lower()
    return name


@dataclass(frozen=True)
class Plan:
    pairs: tuple[tuple[Path, str], ...]   # (path, new name) for the items that change
    problem: str = ""                     # "" if it can be applied, else a reason (a key for the user)
    unchanged: int = 0


def plan(paths: list[Path], mode: str, arg: str) -> Plan:
    """New names for `paths` in order. Refuses (problem set) invalid names, duplicates, and names taken by items outside the set."""
    if mode == "numbering" and not arg.strip():
        return Plan((), "invalid")
    pairs, unchanged = [], 0
    for i, p in enumerate(paths):
        try:
            mtime = p.lstat().st_mtime
        except OSError:
            mtime = 0.0
        name = new_name(mode, arg, p.name, i, mtime)
        if name == p.name:
            unchanged += 1
        else:
            pairs.append((p, name))
    problem = ""
    final = [name for _, name in pairs]
    for _, name in pairs:
        if validate_name(name):
            problem = "invalid"
            break
    if not problem and len({n.lower() for n in final}) != len(final):
        problem = "duplicate"
    if not problem:
        moving = {p for p, _ in pairs}
        for p, name in pairs:
            target = p.with_name(name)
            if target not in moving and os.path.lexists(target) and name.lower() != p.name.lower():
                problem = "taken"
                break
    if not problem and not pairs:
        problem = "nothing"
    return Plan(tuple(pairs), problem, unchanged)


def apply(plan_: Plan) -> list[tuple[Path, Path]]:
    """Rename in two steps through temporary names so swaps and shifted numbers (1→2, 2→3) never collide.
    Returns (old, new) pairs done; on an error the ones already done are rolled back and the OSError is raised."""
    stage: list[tuple[Path, Path, Path]] = []
    done: list[tuple[Path, Path]] = []
    try:
        for i, (p, name) in enumerate(plan_.pairs):
            tmp = p.with_name(f".{p.name}.kurokkuwa-rename-{i}")
            os.rename(p, tmp)
            stage.append((p, tmp, p.with_name(name)))
        for p, tmp, final in stage:
            os.rename(tmp, final)
            done.append((p, final))
    except OSError:
        finished = {p for p, _ in done}
        for p, tmp, final in reversed(stage):
            try:
                os.rename(final if p in finished else tmp, p)
            except OSError as exc:
                log.debug("apply: ignored %s", exc)
        raise
    return done
