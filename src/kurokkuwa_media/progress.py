"""Where the media apps remember places (a comic page, a second in a film), in the shared index.

`ProgressStore` keeps the latest place of each file in memory and writes to the index at most every `FLUSH_SECONDS` while
a book is read or a film plays (the SD card is spared and turning a page never waits for the disk); `flush()` writes at
once, and is called when a viewer closes. The first time the default store is opened, the places the apps kept in JSON
files before the index existed are imported once; those files are left untouched. Pure: no Pygame."""
from __future__ import annotations

import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_core.jsonstore import read_json
from kurokkuwa_core.paths import shared_config_dir, shared_data_dir

from .index import MediaIndex, Progress
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

FLUSH_SECONDS = 10.0
MIGRATED = "progress-json-imported"
_stores: dict[Path, "ProgressStore"] = {}


class ProgressStore:
    def __init__(self, index: MediaIndex, clock: Callable[[], float] = time.time, flush_seconds: float = FLUSH_SECONDS):
        self.index, self._clock, self._every = index, clock, flush_seconds
        self._pending: dict[str, Progress | None] = {}        # None: to forget
        self._last_flush = float("-inf")

    def get(self, path: str) -> Progress | None:
        if path in self._pending:
            return self._pending[path]
        return self.index.progress(path)

    def put(self, path: str, position: float, total: float, finished: bool = False) -> None:
        self._pending[path] = Progress(path, position, total, finished, self._clock())
        self._flush_when_due()

    def forget(self, path: str) -> None:
        self._pending[path] = None
        self._flush_when_due()

    def flush(self) -> None:
        pending, self._pending = self._pending, {}
        try:
            for path, p in pending.items():
                if p is None:
                    self.index.forget_progress(path)
                else:
                    self.index.set_progress(path, p.position, p.total, p.finished, p.updated)
            self._last_flush = self._clock()
        except (sqlite3.Error, OSError) as exc:                 # a busy or full disk: the place is simply not remembered this time
            log.debug("flush: %r", exc)
            for path, p in pending.items():
                self._pending.setdefault(path, p)

    def _flush_when_due(self) -> None:
        if self._clock() - self._last_flush >= self._every:
            self.flush()


def migrate_json_progress(index: MediaIndex, reading: Path, playback: Path) -> int:
    """Import the places kept in the two old JSON files, once per index file. Returns how many were imported."""
    if index.meta_get(MIGRATED):
        return 0
    imported = 0
    for path, e in _entries(reading):
        if isinstance(e.get("page"), int) and isinstance(e.get("count"), int) and e["count"] > 0:
            index.set_progress(path, e["page"], e["count"], finished=e["page"] >= e["count"] - 1, updated=_number(e.get("at")))
            imported += 1
    for path, e in _entries(playback):
        if isinstance(e.get("at"), (int, float)) and isinstance(e.get("duration"), (int, float)):
            index.set_progress(path, float(e["at"]), float(e["duration"]), updated=_number(e.get("seen")))
            imported += 1
    index.meta_set(MIGRATED, "1")
    return imported


def _entries(path: Path):
    try:
        raw = read_json(path)
    except (OSError, ValueError):
        return
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, dict):
                yield key, value


def _number(value) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def store_for(data_dir: Path | None = None, config_dir: Path | None = None) -> ProgressStore:
    """The store of this process for a data folder (default `~/.local/share/kurokkuwa`): `media.db` there, opened on first use.
    The places the apps kept in JSON files in `config_dir` (default `~/.config/kurokkuwa`) are imported once."""
    data_dir = Path(data_dir) if data_dir else shared_data_dir()
    if data_dir not in _stores:
        index = MediaIndex(data_dir / "media.db")
        config = Path(config_dir) if config_dir else shared_config_dir()
        try:
            migrate_json_progress(index, config / "reading-progress.json", config / "playback-progress.json")
        except Exception as exc:                                       # noqa: BLE001 - never keep an app from starting over old places
            log.warning("store_for: ignored %s", exc, exc_info=True)
        _stores[data_dir] = ProgressStore(index)
    return _stores[data_dir]


def default_store() -> ProgressStore:
    return store_for()


def close_stores() -> None:
    """Flush and close every store of this process (a clean exit, and tests)."""
    for store in _stores.values():
        store.flush()
        store.index.close()
    _stores.clear()
