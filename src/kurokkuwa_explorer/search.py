"""Finding files below a folder, in a worker thread, with results that grow while you watch. Pure (standard library).

`matcher` turns what the user typed into a name test; `ScanSource` walks one or more roots and collects the entries that
pass a predicate (a name search, or "every picture"), up to a cap, skipping hidden folders unless asked, never following
links and ignoring what it may not read. The explorer shows the growing list as a *results* view.
"""
from __future__ import annotations

import fnmatch
import os
import threading
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_media.filekinds import kind_of
from .listing import Entry, entry_of
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

_PSEUDO = {"/proc", "/sys", "/dev", "/run", "/snap"}  # never worth walking when the root is "/"
_WILDCARDS = set("*?[")


def matcher(query: str, case: bool = False) -> Callable[[str], bool]:
    """A name test: wildcards (`*.jpg`, `IMG_??`) if the query has any, else "contains"; case-insensitive unless `case`."""
    q = query.strip()
    if not q:
        return lambda name: True
    if _WILDCARDS & set(q):
        pattern = q if case else q.lower()
        return (lambda name: fnmatch.fnmatchcase(name, pattern)) if case else (lambda name: fnmatch.fnmatchcase(name.lower(), pattern))
    return (lambda name: q in name) if case else (lambda name, low=q.lower(): low in name.lower())


def kind_predicate(kinds: set[str]) -> Callable[[str, bool], bool]:
    return lambda name, is_dir: not is_dir and kind_of(name) in kinds


def name_predicate(query: str, case: bool = False) -> Callable[[str, bool], bool]:
    test = matcher(query, case)
    return lambda name, is_dir: test(name)


class ScanSource:
    def __init__(self, roots: list[Path], predicate: Callable[[str, bool], bool], *, include_hidden: bool = False,
                 max_results: int = 3000, is_excluded: Callable[[str], bool] = lambda path: False):
        self.roots = [Path(r) for r in roots]
        self.is_excluded = is_excluded
        self.predicate, self.include_hidden, self.max_results = predicate, include_hidden, max_results
        self._entries: list[Entry] = []
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self.scanned = 0            # folders looked into
        self.truncated = False      # stopped at the cap
        self.skipped = 0            # folders that could not be read

    # --- control
    def start(self) -> "ScanSource":
        self._thread = threading.Thread(target=self._run, daemon=True, name="scan")
        self._thread.start()
        return self

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, timeout: float = 10.0) -> bool:
        if self._thread:
            self._thread.join(timeout)
        return not self.running

    def snapshot(self) -> list[Entry]:
        with self._lock:
            return list(self._entries)

    # --- the walk
    def _run(self) -> None:
        stack = [str(r) for r in reversed(self.roots)]
        while stack and not self._cancel.is_set():
            folder = stack.pop()
            if self.is_excluded(folder):
                continue
            try:
                with os.scandir(folder) as it:
                    children = []
                    for de in it:
                        if self._cancel.is_set():
                            return
                        hidden = de.name.startswith(".")
                        try:
                            is_dir = de.is_dir(follow_symlinks=False)
                        except OSError:
                            is_dir = False
                        if hidden and not self.include_hidden:
                            continue
                        if self.predicate(de.name, is_dir):
                            if len(self._entries) >= self.max_results:
                                self.truncated = True
                                return
                            with self._lock:
                                self._entries.append(entry_of(de))
                        if is_dir and not (folder == "/" and de.path in _PSEUDO):
                            children.append(de.path)
            except OSError:
                self.skipped += 1
                continue
            self.scanned += 1
            stack.extend(sorted(children, reverse=True))   # depth first, in name order


class StaticSource:
    """Results that are already known (favourites, everything with a tag): same interface as ScanSource, nothing to wait for."""
    running = False
    truncated = False
    skipped = 0

    def __init__(self, paths: list[str]):
        self._entries: list[Entry] = []
        for p in paths:
            try:
                with os.scandir(os.path.dirname(p)) as it:
                    for de in it:
                        if de.path == p:
                            self._entries.append(entry_of(de))
                            break
            except OSError as exc:
                log.debug("__init__: ignored %s", exc)
                continue
        self.missing = len(paths) - len(self._entries)

    def snapshot(self) -> list[Entry]:
        return list(self._entries)

    def cancel(self) -> None:
        pass
