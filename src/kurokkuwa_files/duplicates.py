"""Finding identical files: group by size, then by a hash of the first and last blocks, then by a hash of everything.
Only files that survive each step are read further, so a card full of different photos is cheap to go through.
Pure standard library; runs in a worker with progress and cancellation; never deletes anything."""
from __future__ import annotations

import hashlib
import os
import threading
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field

BLOCK = 64 * 1024


@dataclass(frozen=True)
class Group:
    size: int
    paths: tuple[str, ...]          # oldest first

    @property
    def wasted(self) -> int:
        return self.size * (len(self.paths) - 1)


@dataclass
class Scan:
    groups: list[Group] = field(default_factory=list)
    files: int = 0                  # files looked at
    skipped: int = 0                # folders or files that could not be read
    cancelled: bool = False

    @property
    def wasted(self) -> int:
        return sum(g.wasted for g in self.groups)


def _hash(path: str, whole: bool, size: int, cancel: threading.Event) -> str | None:
    h = hashlib.blake2b(digest_size=16)
    try:
        with open(path, "rb") as f:
            if whole or size <= 2 * BLOCK:
                while chunk := f.read(1 << 20):
                    if cancel.is_set():
                        return None
                    h.update(chunk)
            else:
                h.update(f.read(BLOCK))
                f.seek(size - BLOCK)
                h.update(f.read(BLOCK))
    except OSError:
        return None
    return h.hexdigest()


def find_duplicates(roots: list[str], *, is_excluded: Callable[[str], bool] = lambda p: False, min_size: int = 1,
                    include_hidden: bool = False, by: str = "content", cancel: threading.Event | None = None,
                    progress: Callable[[str, int], None] = lambda phase, n: None) -> Scan:
    cancel = cancel or threading.Event()
    scan = Scan()
    by_size: dict[int, list[str]] = defaultdict(list)
    stack = [os.path.abspath(r) for r in reversed(roots)]
    seen: set[tuple[int, int]] = set()
    while stack and not cancel.is_set():
        folder = stack.pop()
        if is_excluded(folder):
            continue
        try:
            with os.scandir(folder) as it:
                for de in it:
                    if not include_hidden and de.name.startswith("."):
                        continue
                    try:
                        if de.is_symlink():
                            continue
                        if de.is_dir(follow_symlinks=False):
                            stack.append(de.path)
                        elif de.is_file(follow_symlinks=False) and not is_excluded(de.path):
                            st = de.stat(follow_symlinks=False)
                            key = (st.st_dev, st.st_ino)
                            if st.st_size >= min_size and key not in seen:    # hard links to one file are not duplicates
                                seen.add(key)
                                by_size[st.st_size].append(de.path)
                                scan.files += 1
                    except OSError:
                        scan.skipped += 1
        except OSError:
            scan.skipped += 1
        progress("listing", scan.files)
    if by == "name_size":                                     # fast and approximate: same name and size, content not read
        names: dict[tuple[str, int], list[str]] = defaultdict(list)
        for size, paths in by_size.items():
            for p in paths:
                names[(os.path.basename(p), size)].append(p)
        for (name, size), same in names.items():
            if len(same) > 1:
                scan.groups.append(Group(size, tuple(sorted(same, key=lambda q: (_mtime(q), q)))))
        scan.groups.sort(key=lambda g: -g.wasted)
        return scan
    candidates = {s: p for s, p in by_size.items() if len(p) > 1}
    done = 0
    for size, paths in sorted(candidates.items(), reverse=True):
        if cancel.is_set():
            break
        partial: dict[str, list[str]] = defaultdict(list)
        for p in paths:
            h = _hash(p, False, size, cancel)
            if h is None:
                scan.skipped += 1
            else:
                partial[h].append(p)
        for same in partial.values():
            if len(same) < 2:
                continue
            full: dict[str, list[str]] = defaultdict(list)
            for p in same:
                h = _hash(p, True, size, cancel)
                if h is None:
                    if not cancel.is_set():
                        scan.skipped += 1
                else:
                    full[h].append(p)
            for ident in full.values():
                if len(ident) > 1:
                    scan.groups.append(Group(size, tuple(sorted(ident, key=lambda q: (_mtime(q), q)))))
        done += len(paths)
        progress("comparing", done)
    scan.cancelled = cancel.is_set()
    scan.groups.sort(key=lambda g: -g.wasted)
    return scan


def _mtime(path: str) -> float:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return 0.0


def pick_to_remove(group: Group, keep: str) -> list[str]:
    """Everything in the group except `keep`; `keep` is a rule ("oldest", "newest", "first") or a path."""
    if keep == "oldest":
        keep = group.paths[0]
    elif keep == "newest":
        keep = group.paths[-1]
    elif keep == "first":
        keep = sorted(group.paths)[0]
    return [p for p in group.paths if p != keep]
