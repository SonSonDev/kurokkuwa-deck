"""Finding files below a folder, in a worker thread, with results that grow while you watch. Pure (standard library).

`matcher` turns what the user typed into a name test; `ScanSource` walks one or more roots and collects the entries that
pass a predicate (a name search, or "every picture"), up to a cap, skipping hidden folders unless asked, never following
links and ignoring what it may not read. The explorer shows the growing list as a *results* view.
"""
from __future__ import annotations

import fnmatch
import os
import re
import threading
import unicodedata
from collections import deque
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_media.filekinds import kind_of
from .listing import Entry, entry_of
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

_PSEUDO = {"/proc", "/sys", "/dev", "/run", "/snap"}  # never worth walking when the root is "/"
_WILDCARDS = set("*?")
_WORDS = re.compile(r'"([^"]*)"?|([^\s"]+)')
_LIGATURES = str.maketrans({"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE"})


def fold(text: str, accents: bool = True) -> str:
    """`text` as it is compared: composed form (names written either way match), without the accents of Latin and Greek
    letters when `accents` (marks that make another letter, as in Japanese or Korean, stay)."""
    if text.isascii():
        return text
    if accents:
        text = "".join(c for c in unicodedata.normalize("NFKD", text) if not "\u0300" <= c <= "\u036f").translate(_LIGATURES)
    return unicodedata.normalize("NFC", text)


def words(query: str) -> list[str]:
    """What the user typed, cut into the words to find; "double quotes" keep several words together."""
    return [w for quoted, plain in _WORDS.findall(query) if (w := quoted or plain)]


def case_matters(query: str, mode: str) -> bool:
    """`mode`: "ignore", "match", or "smart" (capitals count once one is typed)."""
    return mode == "match" or (mode == "smart" and any(c.isupper() for c in query))


def matcher(query: str, case: bool = False, accents: bool = True) -> Callable[[str], bool]:
    """A name test: every word of the query must be there, in any order. A word with `*` or `?` is a pattern for the whole
    name (`*.jpg`, `IMG_??`); brackets alone are ordinary characters."""
    def norm(text: str) -> str:
        text = fold(text, accents)
        return text if case else text.casefold()

    tests = []
    for word in words(query):
        wanted = norm(word)
        if _WILDCARDS & set(word):
            tests.append(lambda name, w=wanted: fnmatch.fnmatchcase(name, w))
        else:
            tests.append(lambda name, w=wanted: w in name)
    if not tests:
        return lambda name: True

    def test(name: str) -> bool:
        name = norm(name)
        return all(t(name) for t in tests)
    return test


def kind_predicate(kinds: set[str]) -> Callable[[str, bool], bool]:
    return lambda name, is_dir: not is_dir and kind_of(name) in kinds


def name_predicate(query: str, case: bool = False, accents: bool = True) -> Callable[[str, bool], bool]:
    test = matcher(query, case, accents)
    return lambda name, is_dir: test(name)


class ScanSource:
    def __init__(self, roots: list[Path], predicate: Callable[[str, bool], bool], *, include_hidden: bool = False,
                 max_results: int = 3000, recursive: bool = True, is_excluded: Callable[[str], bool] = lambda path: False):
        self.roots = [Path(r) for r in roots]
        self.is_excluded = is_excluded
        self.predicate, self.include_hidden, self.max_results = predicate, include_hidden, max_results
        self.recursive = recursive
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
        queue = deque(str(r) for r in self.roots)           # level by level: the nearest are found first, and kept at the cap
        while queue and not self._cancel.is_set():
            folder = queue.popleft()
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
                        if self.predicate(de.name, is_dir) and not self.is_excluded(de.path):
                            if len(self._entries) >= self.max_results:
                                self.truncated = True
                                return
                            with self._lock:
                                self._entries.append(entry_of(de))
                        if is_dir and self.recursive and not (folder == "/" and de.path in _PSEUDO):
                            children.append(de.path)
            except OSError:
                self.skipped += 1
                continue
            self.scanned += 1
            queue.extend(sorted(children))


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
