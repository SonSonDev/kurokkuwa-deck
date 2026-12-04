"""Finding the media of the chosen folders and keeping the index up to date, in a background thread.

`describe()` turns a path into an index item from its name and its folders only (no file is opened: title, series and number
from patterns such as "Title 12", "Show S01E02", the album and artist from the folders), so the screen has something to show
at once. The walk is incremental: a file whose size and modification time are unchanged is skipped; what vanished from the
disk is forgotten, unless its folder itself cannot be read (an unplugged drive must not empty the library). The thread opens
its own connection (an SQLite connection belongs to the thread that made it). Pure: no Pygame."""
from __future__ import annotations

import os
import re
import threading
from collections.abc import Callable
from pathlib import Path

from .filekinds import kind_of
from .index import KINDS, Item, MediaIndex
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

ARCHIVE_EXTENSIONS = (".zip", ".rar", ".7z")   # plain archives a comics library may also list (see `Scanner(archives=True)`)
FILE_KIND = {"comics": "comic", "pictures": "image", "music": "audio", "videos": "video"}   # index kind -> filekinds kind
BATCH = 100                                   # items written per transaction
_EPISODE = re.compile(r"^(?P<series>.*?)[\s._-]*[Ss](?P<season>\d{1,2})[\s._-]*[Ee](?P<number>\d{1,3})\b[\s._-]*(?P<rest>.*)$")
_NUMBERED = re.compile(r"^(?P<series>.*?\D)[\s._-]*(?:#|v(?:ol)?\.?\s*|ch(?:apter)?\.?\s*|no\.?\s*)?(?P<number>\d{1,4}(?:\.\d)?)$",
                       re.IGNORECASE)
_GROUP = re.compile(r"\[[^\[\](){}]*\]|\([^\[\](){}]*\)|\{[^\[\](){}]*\}")
_STRAY = re.compile(r"[\[\](){}]")
DESCRIBE_VERSION = "2"        # bump when the naming rules change: the titles already in the index are made again (see `Scanner`)


def strip_groups(text: str) -> str:
    """Remove what is between [], () and {}, nested ones too (`[Group (x)] Title (Digital)` is `Title`); a bracket left without its
    mate is dropped as well. When nothing but brackets would be left, their content is kept (`[Only]` is `Only`)."""
    plain = text
    while True:
        shorter = _GROUP.sub(" ", plain)
        if shorter == plain:
            break
        plain = shorter
    plain = _STRAY.sub(" ", plain)
    return plain if _clean(plain) else _STRAY.sub(" ", text)


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("_", " ")).strip(" .-")


def describe(kind: str, path: str, root: str, size: int, mtime: float) -> Item:
    """An index item for `path` (below `root`) from its name and its folders; nothing is read from the file."""
    stem = os.path.splitext(os.path.basename(path))[0]
    if " " not in stem and stem.count(".") >= 2:               # "show.name.s01e10": dots are the spaces
        stem = stem.replace(".", " ")
    relative = os.path.relpath(path, root).split(os.sep)
    folders = [f for f in relative[:-1] if f]
    item = Item(path, kind, root, size, mtime, title=_clean(stem) or stem)
    if kind == "videos":
        m = _EPISODE.match(_clean(stem))
        if m and _clean(m["series"]):
            item.series, item.number = _clean(m["series"]), float(int(m["number"]))
            item.meta["season"] = int(m["season"])
            if _clean(m["rest"]):
                item.title = _clean(m["rest"])
        elif folders:
            item.series = _clean(folders[-1])
    elif kind == "comics":
        plain = _clean(strip_groups(stem))                      # "[Group] Title 03 (Digital)" -> "Title 03"
        m = _NUMBERED.match(plain)
        if m and _clean(m["series"]):
            item.series, item.number = _clean(m["series"]), float(m["number"])
        elif folders:
            item.series = _clean(folders[-1])
        item.title = plain or item.title
    elif kind == "music":
        if folders:
            item.series = _clean(folders[-1])                 # the album folder
            if len(folders) >= 2:
                item.meta["artist"] = _clean(folders[-2])
        track = re.match(r"^(\d{1,3})[\s._-]+(.+)$", _clean(stem))
        if track:
            item.number, item.title = float(int(track[1])), _clean(track[2])
    elif folders:                                              # pictures: the folder is the album
        item.series = _clean(folders[-1])
    return item


class Scanner:
    def __init__(self, index_path: str | Path, kind: str, roots: list[str] | None = None, *, include_hidden: bool = False,
                 is_excluded: Callable[[str], bool] = lambda path: False, archives: bool = False):
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        self.index_path, self.kind, self.roots = str(index_path), kind, roots
        self.include_hidden, self.is_excluded = include_hidden, is_excluded
        self.archives = archives and kind == "comics"           # also .zip, .rar and .7z: the app keeps those that hold pages
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self.seen = self.added = self.updated = self.removed = 0
        self.unreadable: list[str] = []                        # roots that could not be read (their items are kept)
        self.moves: list[tuple[str, str]] = []                 # (old path, new path) of files found again somewhere else
        self._gone: dict[str, tuple[int, float]] = {}          # vanished paths of this run and their (size, mtime)
        self._added: dict[str, tuple[int, float]] = {}         # new paths of this run and their (size, mtime)
        self.error = ""

    # --- control
    def start(self) -> "Scanner":
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"scan-{self.kind}")
        self._thread.start()
        return self

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, timeout: float = 30.0) -> bool:
        if self._thread:
            self._thread.join(timeout)
        return not self.running

    # --- the walk
    def _redescribe(self, index: MediaIndex) -> None:
        """The naming rules changed since these titles were made: make them again from the names, keeping what was read from the files."""
        key = f"describe-{self.kind}"
        if index.meta_get(key) == DESCRIBE_VERSION:
            return
        batch: list[Item] = []
        for it in index.items(self.kind):
            fresh = describe(self.kind, it.path, it.root, it.size, it.mtime)
            it.title, it.series, it.number = fresh.title, fresh.series, fresh.number
            batch.append(it)
            if len(batch) >= BATCH:
                index.upsert(batch)
                batch.clear()
        index.upsert(batch)
        index.meta_set(key, DESCRIBE_VERSION)

    def _run(self) -> None:
        try:
            index = MediaIndex(self.index_path)
        except Exception as exc:                               # noqa: BLE001 - reported, never raised in a thread
            log.warning("scan could not open the index", exc_info=True)
            self.error = str(exc)
            return
        try:
            self._redescribe(index)
            for root in self.roots if self.roots is not None else index.roots(self.kind):
                if self._cancel.is_set():
                    return
                self._scan_root(index, root.rstrip("/") or "/")
            self._finish(index)
        except Exception as exc:                               # noqa: BLE001 - reported, never raised in a thread
            log.warning("scan stopped", exc_info=True)
            self.error = str(exc)
        finally:
            index.close()

    def _finish(self, index: MediaIndex) -> None:
        """Forget what vanished, but first tell a moved or renamed file from a deleted one: a new path with the very same size and
        modification time as a vanished one (and nobody else sharing them) is that file, so it keeps its place in the book. The
        caller gets the pairs in `moves` to carry the rest (tags, favourites, collections) the same way."""
        if not self._gone:
            return
        new_by_stat: dict[tuple[int, float], list[str]] = {}
        for path, stat in self._added.items():
            new_by_stat.setdefault(stat, []).append(path)
        old_by_stat: dict[tuple[int, float], list[str]] = {}
        for path, stat in self._gone.items():
            old_by_stat.setdefault(stat, []).append(path)
        for stat, olds in old_by_stat.items():
            news = new_by_stat.get(stat, [])
            if len(olds) == 1 and len(news) == 1 and stat[0] > 0:
                place = index.progress(olds[0])
                if place is not None:
                    index.set_progress(news[0], place.position, place.total, place.finished, place.updated)
                self.moves.append((olds[0], news[0]))
        index.remove(list(self._gone))
        self.removed += len(self._gone)
        self._gone.clear()

    def _scan_root(self, index: MediaIndex, root: str) -> None:
        known = index.known(self.kind, root)
        found: set[str] = set()
        batch: list[Item] = []
        complete = os.path.isdir(root)
        wanted = FILE_KIND[self.kind]
        stack = [root] if complete else []
        while stack and not self._cancel.is_set():
            folder = stack.pop()
            if self.is_excluded(folder):
                continue
            try:
                with os.scandir(folder) as it:
                    children = []
                    for de in it:
                        if de.name.startswith(".") and not self.include_hidden:
                            continue
                        try:
                            is_dir = de.is_dir(follow_symlinks=False)
                        except OSError as exc:
                            log.debug("_scan_root: ignored %s", exc)
                            continue
                        if is_dir:
                            children.append(de.path)
                        elif kind_of(de.name) == wanted or (self.archives and de.name.lower().endswith(ARCHIVE_EXTENSIONS)):
                            self._visit(de, root, known, found, batch)
                            if len(batch) >= BATCH:
                                index.upsert(batch)
                                batch.clear()
            except OSError:
                if folder == root:
                    complete = False                           # the root itself: do not forget its items
                continue
            stack.extend(sorted(children, reverse=True))      # depth first, in name order
        if batch:
            index.upsert(batch)
        if not complete:
            self.unreadable.append(root)
        if complete and not self._cancel.is_set():
            self._gone.update({p: known[p] for p in known if p not in found})      # forgotten in `_finish`, once moves are told apart

    def _visit(self, de: os.DirEntry, root: str, known: dict, found: set, batch: list) -> None:
        try:
            st = de.stat()
        except OSError:
            return
        found.add(de.path)
        self.seen += 1
        before = known.get(de.path)
        if before == (st.st_size, st.st_mtime):
            return
        batch.append(describe(self.kind, de.path, root, st.st_size, st.st_mtime))
        if before is None:
            self.added += 1
            self._added[de.path] = (st.st_size, st.st_mtime)
        else:
            self.updated += 1
