"""The media index shared by the media apps: chosen folders, the items found in them, and where each was left.

One SQLite file (standard library), `~/.local/share/kurokkuwa/media.db`, in WAL mode so several apps can read while one writes.
Schema changes are made only by adding a migration at the end of MIGRATIONS: the number of the last one is the file's
`user_version`; an older file is upgraded in one transaction per step when opened, a newer one is refused, never altered
(same rule as the explorer's library). Paths are absolute strings. Nothing here touches the media files. Pure: no Pygame."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

KINDS = ("comics", "pictures", "music", "videos")
BUSY_MILLISECONDS = 5000        # another app writing: wait this long instead of failing
ORDERS = {"title": "title COLLATE NOCASE, path", "recent": "mtime DESC, path", "added": "added DESC, path",
          "series": "series COLLATE NOCASE, number, title COLLATE NOCASE, path"}

MIGRATIONS: tuple[str, ...] = (
    # 1: chosen folders, what was found in them, where each file was left
    """
    CREATE TABLE roots (kind TEXT NOT NULL, path TEXT NOT NULL, added REAL NOT NULL, PRIMARY KEY (kind, path));
    CREATE TABLE items (path TEXT PRIMARY KEY, kind TEXT NOT NULL, root TEXT NOT NULL, size INTEGER NOT NULL,
                        mtime REAL NOT NULL, title TEXT NOT NULL DEFAULT '', series TEXT NOT NULL DEFAULT '',
                        number REAL, duration REAL, width INTEGER, height INTEGER,
                        meta TEXT NOT NULL DEFAULT '{}', added REAL NOT NULL);
    CREATE INDEX items_by_kind ON items(kind, root);
    CREATE TABLE progress (path TEXT PRIMARY KEY, position REAL NOT NULL, total REAL NOT NULL,
                           finished INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL);
    """,
    # 2: small facts about the file itself (for example that the old JSON progress files were imported)
    """
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """,
)


class IndexTooNew(Exception):
    """The file was written by a newer version of the program."""


@dataclass
class Item:
    path: str
    kind: str
    root: str
    size: int
    mtime: float
    title: str = ""
    series: str = ""
    number: float | None = None
    duration: float | None = None
    width: int | None = None
    height: int | None = None
    meta: dict = field(default_factory=dict)
    added: float = 0.0


@dataclass
class Progress:
    path: str
    position: float
    total: float
    finished: bool
    updated: float


_COLUMNS = "path, kind, root, size, mtime, title, series, number, duration, width, height, meta, added"


def _item(row) -> Item:
    path, kind, root, size, mtime, title, series, number, duration, width, height, meta, added = row
    try:
        loaded = json.loads(meta)
    except ValueError:
        loaded = {}
    return Item(path, kind, root, size, mtime, title, series, number, duration, width, height,
                loaded if isinstance(loaded, dict) else {}, added)


def _statements(script: str) -> list[str]:
    return [s.strip() for s in script.split(";") if s.strip()]


def under(folder: str) -> str:
    """A LIKE pattern matching what lies below `folder` (its own special characters escaped)."""
    return folder.rstrip("/").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "/%"


class MediaIndex:
    def __init__(self, path: str | Path = ":memory:", clock=time.time):
        self.path, self._clock = str(path), clock
        if self.path != ":memory:":
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=BUSY_MILLISECONDS / 1000)
        self.db.execute(f"PRAGMA busy_timeout = {BUSY_MILLISECONDS}")
        if self.path != ":memory:":
            # several apps read while one writes. Switching a brand-new file to WAL does not honour the busy timeout,
            # so two apps starting together may meet "database is locked": try again for a few seconds.
            self._retry(lambda: self.db.execute("PRAGMA journal_mode = WAL"))
        self._retry(self._migrate)

    @staticmethod
    def _retry(action, seconds: float = BUSY_MILLISECONDS / 1000) -> None:
        end = time.monotonic() + seconds
        while True:
            try:
                action()
                return
            except sqlite3.OperationalError as exc:
                if "locked" not in str(exc) or time.monotonic() >= end:
                    raise
                time.sleep(0.02)

    def close(self) -> None:
        self.db.close()

    # --- migrations
    @property
    def version(self) -> int:
        return self.db.execute("PRAGMA user_version").fetchone()[0]

    def _migrate(self) -> None:
        current = self.version
        if current > len(MIGRATIONS):
            self.db.close()
            raise IndexTooNew(f"{self.path} is version {current}, this program knows {len(MIGRATIONS)}")
        self.db.isolation_level = None                              # explicit transactions: DDL included
        try:
            for n in range(current, len(MIGRATIONS)):
                self.db.execute("BEGIN IMMEDIATE")                  # one writer at a time: two apps starting together are safe
                try:
                    if self.version > n:                            # another app migrated while this one waited
                        self.db.execute("ROLLBACK")
                        continue
                    for statement in _statements(MIGRATIONS[n]):
                        self.db.execute(statement)
                    self.db.execute(f"PRAGMA user_version = {n + 1}")
                    self.db.execute("COMMIT")
                except BaseException:
                    if self.db.in_transaction:
                        self.db.execute("ROLLBACK")
                    raise
        finally:
            self.db.isolation_level = ""

    # --- roots (the folders of each medium)
    def add_root(self, kind: str, path: str) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO roots(kind, path, added) VALUES (?, ?, ?)",
                            (kind, path.rstrip("/") or "/", self._clock()))

    def remove_root(self, kind: str, path: str) -> None:
        """Forget the folder and everything found in it (the files stay where they are)."""
        path = path.rstrip("/") or "/"
        with self.db:
            self.db.execute("DELETE FROM roots WHERE kind = ? AND path = ?", (kind, path))
            self.db.execute("DELETE FROM items WHERE kind = ? AND root = ?", (kind, path))

    def roots(self, kind: str) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT path FROM roots WHERE kind = ? ORDER BY added, path", (kind,))]

    # --- items
    def upsert(self, items: Iterable[Item]) -> None:
        """Add or refresh items; `added` is kept for one already known."""
        now = self._clock()
        with self.db:
            for it in items:
                self.db.execute(
                    f"INSERT INTO items({_COLUMNS}) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(path) DO UPDATE SET kind=excluded.kind, root=excluded.root, size=excluded.size, "
                    "mtime=excluded.mtime, title=excluded.title, series=excluded.series, number=excluded.number, "
                    "duration=excluded.duration, width=excluded.width, height=excluded.height, meta=excluded.meta",
                    (it.path, it.kind, it.root, it.size, it.mtime, it.title, it.series, it.number, it.duration,
                     it.width, it.height, json.dumps(it.meta, ensure_ascii=False), it.added or now))

    def item(self, path: str) -> Item | None:
        row = self.db.execute(f"SELECT {_COLUMNS} FROM items WHERE path = ?", (path,)).fetchone()
        return _item(row) if row else None

    def items(self, kind: str, *, root: str | None = None, order: str = "title", limit: int | None = None) -> list[Item]:
        sql, args = f"SELECT {_COLUMNS} FROM items WHERE kind = ?", [kind]
        if root is not None:
            sql += " AND root = ?"
            args.append(root)
        sql += f" ORDER BY {ORDERS.get(order, ORDERS['title'])}"
        if limit is not None:
            sql += " LIMIT ?"
            args.append(limit)
        return [_item(r) for r in self.db.execute(sql, args)]

    def unprobed(self, kind: str, limit: int = 20, first: Iterable[str] = ()) -> list[Item]:
        """Items whose facts were not read yet (nor given up on), the paths in `first` before the others, then the newest."""
        wanted = list(first)
        rows = []
        if wanted:
            marks = ",".join("?" * len(wanted))
            rows = [_item(r) for r in self.db.execute(
                f"SELECT {_COLUMNS} FROM items WHERE kind = ? AND meta NOT LIKE '%\"probed\"%' AND path IN ({marks}) LIMIT ?",
                [kind, *wanted, limit])]
        if len(rows) < limit:
            have = {r.path for r in rows}
            rest = self.db.execute(f"SELECT {_COLUMNS} FROM items WHERE kind = ? AND meta NOT LIKE '%\"probed\"%' "
                                   "ORDER BY mtime DESC, path LIMIT ?", (kind, limit + len(have)))
            rows += [it for it in map(_item, rest) if it.path not in have][:limit - len(rows)]
        return rows

    def set_facts(self, path: str, facts: dict) -> None:
        """Merge what was read from the file into its item: `title`, `series`, `number`, `duration`, `width`, `height`
        replace the guesses made from the name; `meta` entries are added to the item's own."""
        it = self.item(path)
        if it is None:
            return                                              # forgotten while it was being read
        for key in ("title", "series", "number", "duration", "width", "height"):
            if facts.get(key) not in (None, ""):
                setattr(it, key, facts[key])
        it.meta.update(facts.get("meta") or {})
        self.upsert([it])

    def known(self, kind: str, root: str) -> dict[str, tuple[int, float]]:
        """{path: (size, mtime)} of what is indexed below a root: the scanner re-reads only what differs."""
        return {p: (s, m) for p, s, m in self.db.execute("SELECT path, size, mtime FROM items WHERE kind = ? AND root = ?", (kind, root))}

    def remove(self, paths: Iterable[str]) -> None:
        """Forget items and their places (what disappeared from the disk)."""
        with self.db:
            for p in paths:
                self.db.execute("DELETE FROM items WHERE path = ?", (p,))
                self.db.execute("DELETE FROM progress WHERE path = ?", (p,))

    def count(self, kind: str) -> int:
        return self.db.execute("SELECT COUNT(*) FROM items WHERE kind = ?", (kind,)).fetchone()[0]

    def moved(self, old: str, new: str) -> None:
        """A file or folder was renamed or moved through the explorer: follow it (items and places)."""
        pattern = under(old)
        with self.db:
            for table in ("items", "progress"):
                self.db.execute(f"UPDATE {table} SET path = ? || substr(path, ?) WHERE path = ? OR path LIKE ? ESCAPE '\\'",
                                (new, len(old) + 1, old, pattern))

    # --- meta
    def meta_get(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def meta_set(self, key: str, value: str) -> None:
        with self.db:
            self.db.execute("INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                            (key, value))

    # --- progress (where each file was left)
    def set_progress(self, path: str, position: float, total: float, finished: bool = False, updated: float | None = None) -> None:
        with self.db:
            self.db.execute("INSERT INTO progress(path, position, total, finished, updated) VALUES (?,?,?,?,?) "
                            "ON CONFLICT(path) DO UPDATE SET position=excluded.position, total=excluded.total, "
                            "finished=excluded.finished, updated=excluded.updated",
                            (path, position, total, int(finished), self._clock() if updated is None else updated))

    def progress(self, path: str) -> Progress | None:
        row = self.db.execute("SELECT path, position, total, finished, updated FROM progress WHERE path = ?", (path,)).fetchone()
        return Progress(row[0], row[1], row[2], bool(row[3]), row[4]) if row else None

    def progress_map(self, kind: str) -> dict[str, Progress]:
        """The places of every item of a medium at once (a shelf shows hundreds: one query, not one per cover)."""
        rows = self.db.execute("SELECT p.path, p.position, p.total, p.finished, p.updated FROM progress p "
                               "JOIN items i ON i.path = p.path WHERE i.kind = ?", (kind,))
        return {r[0]: Progress(r[0], r[1], r[2], bool(r[3]), r[4]) for r in rows}

    def forget_progress(self, path: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM progress WHERE path = ?", (path,))

    def continuing(self, kind: str, limit: int = 12) -> list[tuple[Item, Progress]]:
        """What was started and not finished, most recently left first: the "continue" row of an app."""
        rows = self.db.execute(
            "SELECT " + ", ".join(f"i.{c.strip()}" for c in _COLUMNS.split(",")) + ", p.position, p.total, p.finished, p.updated "
            "FROM progress p JOIN items i ON i.path = p.path WHERE i.kind = ? AND p.finished = 0 "
            "ORDER BY p.updated DESC LIMIT ?", (kind, limit))
        out = []
        for r in rows:
            out.append((_item(r[:13]), Progress(r[0], r[13], r[14], bool(r[15]), r[16])))
        return out
