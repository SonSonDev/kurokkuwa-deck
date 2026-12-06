"""The user's own data about files: favourites, tags and folders to leave out. One SQLite file (standard library) with
numbered migrations, JSON export and import. Paths are absolute strings; moving or renaming through the explorer updates
them (`moved`), deleting for good forgets them (`forget`). Nothing here touches the files themselves.

Schema changes are made only by adding a migration at the end of MIGRATIONS: the number of the last one is the file's
`user_version`, and an older file is upgraded in one transaction when opened (a newer one is refused, never altered)."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Iterable
from pathlib import Path

EXPORT_VERSION = 1

MIGRATIONS: tuple[str, ...] = (
    # 1: favourites, tags, excluded folders
    """
    CREATE TABLE favourites (path TEXT PRIMARY KEY, added REAL NOT NULL);
    CREATE TABLE tags (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE);
    CREATE TABLE file_tags (path TEXT NOT NULL, tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
                            PRIMARY KEY (path, tag_id));
    CREATE INDEX file_tags_by_tag ON file_tags(tag_id);
    CREATE TABLE excluded (path TEXT PRIMARY KEY);
    """,
    # 2: the colour of a tag namespace (a slot number of the skin's palette, see tagging.py)
    """
    CREATE TABLE namespace_colours (namespace TEXT PRIMARY KEY COLLATE NOCASE, slot INTEGER NOT NULL);
    """,
    # 3: collections (reading lists): named, with the files in an order the owner chose (see collections.py)
    """
    CREATE TABLE collections (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE, position INTEGER NOT NULL DEFAULT 0,
                              created REAL NOT NULL);
    CREATE TABLE collection_items (collection_id INTEGER NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
                                   path TEXT NOT NULL, position INTEGER NOT NULL, PRIMARY KEY (collection_id, path));
    CREATE INDEX collection_items_by_path ON collection_items(path);
    """,
    # 4: the order the owner gave to the files of a tag (see tagging.tag_order); a tag deleted takes its order with it
    """
    CREATE TABLE tag_order (tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE, path TEXT NOT NULL,
                            position INTEGER NOT NULL, PRIMARY KEY (tag_id, path));
    CREATE INDEX tag_order_by_path ON tag_order(path);
    """,
)


class LibraryTooNew(Exception):
    """The file was written by a newer version of the program."""


def _word(text: str) -> str:
    return text.strip().replace(" ", "-")


def normalize_tag(name: str) -> str:
    """A tag as stored: no `#`, spaces become dashes, at most 40 characters. `namespace:value` keeps its two levels (the
    namespace in lower case; "artist: Mimo" is "artist:Mimo"); with a side missing it is a plain tag."""
    name = name.strip().lstrip("#").strip()
    if ":" in name:
        space, _, value = name.partition(":")
        space, value = _word(space).lower(), _word(value)
        name = f"{space}:{value}" if space and value else value or space
    else:
        name = _word(name)
    return name[:40]


def parse_tag_edits(text: str) -> tuple[list[str], list[str]]:
    """"holiday -draft #2026" → (["holiday", "2026"], ["draft"]): names to add, names to remove."""
    add, remove = [], []
    for token in text.replace(",", " ").split():
        target = remove if token.startswith("-") else add
        name = normalize_tag(token[1:] if token.startswith("-") else token)
        if name and name not in target:
            target.append(name)
    return add, remove


def _like_prefix(folder: str) -> str:
    return folder.rstrip("/").replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "/%"


class Library:
    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        if self.path != ":memory:":
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.execute("PRAGMA foreign_keys = ON")
        self._migrate()

    def close(self) -> None:
        self.db.close()

    def snapshot(self, keep: int = 3, min_age: float = 600) -> Path | None:
        """A consistent copy of the file in `library-backups/` beside it, before a change that touches many tags. The newest
        `keep` copies are kept; none is made when the last one is younger than `min_age` seconds (a run of changes needs one) or
        for a library in memory. Returns the copy made, or None."""
        if self.path == ":memory:":
            return None
        folder = Path(self.path).parent / "library-backups"
        copies = sorted(folder.glob("library-*.db")) if folder.is_dir() else []
        if copies and time.time() - copies[-1].stat().st_mtime < min_age:
            return None
        folder.mkdir(exist_ok=True)
        target = folder / time.strftime("library-%Y%m%d-%H%M%S.db")
        copy = sqlite3.connect(target)
        try:
            self.db.backup(copy)
        finally:
            copy.close()
        for old in sorted(folder.glob("library-*.db"))[:-keep]:
            old.unlink()
        return target

    # --- migrations
    @property
    def version(self) -> int:
        return self.db.execute("PRAGMA user_version").fetchone()[0]

    def _migrate(self) -> None:
        current = self.version
        if current > len(MIGRATIONS):
            self.db.close()
            raise LibraryTooNew(f"{self.path} is version {current}, this program knows {len(MIGRATIONS)}")
        self.db.isolation_level = None                                  # explicit transactions: DDL included
        try:
            for n in range(current, len(MIGRATIONS)):
                self.db.execute("BEGIN")                                # one transaction per step: all or nothing
                try:
                    for statement in _statements(MIGRATIONS[n]):
                        self.db.execute(statement)
                    self.db.execute(f"PRAGMA user_version = {n + 1}")
                    self.db.execute("COMMIT")
                except BaseException:
                    self.db.execute("ROLLBACK")
                    raise
        finally:
            self.db.isolation_level = ""

    # --- favourites
    def add_favourite(self, path: str) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO favourites(path, added) VALUES (?, ?)", (path, time.time()))

    def remove_favourite(self, path: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM favourites WHERE path = ?", (path,))

    def is_favourite(self, path: str) -> bool:
        return self.db.execute("SELECT 1 FROM favourites WHERE path = ?", (path,)).fetchone() is not None

    def toggle_favourite(self, path: str) -> bool:
        """Flip it; returns whether it is a favourite now."""
        if self.is_favourite(path):
            self.remove_favourite(path)
            return False
        self.add_favourite(path)
        return True

    def favourites(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT path FROM favourites ORDER BY added, path")]

    # --- tags
    def tag(self, paths: Iterable[str], names: Iterable[str]) -> None:
        with self.db:
            for name in names:
                name = normalize_tag(name)
                if not name:
                    continue
                self.db.execute("INSERT OR IGNORE INTO tags(name) VALUES (?)", (name,))
                tag_id = self.db.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()[0]
                self.db.executemany("INSERT OR IGNORE INTO file_tags(path, tag_id) VALUES (?, ?)", [(p, tag_id) for p in paths])

    def untag(self, paths: Iterable[str], names: Iterable[str]) -> None:
        with self.db:
            for name in names:
                self.db.executemany("DELETE FROM file_tags WHERE path = ? AND tag_id = (SELECT id FROM tags WHERE name = ?)",
                                    [(p, normalize_tag(name)) for p in paths])
            self._drop_unused_tags()

    def _drop_unused_tags(self) -> None:
        self.db.execute("DELETE FROM tags WHERE id NOT IN (SELECT DISTINCT tag_id FROM file_tags)")

    def tags_of(self, path: str) -> list[str]:
        return [r[0] for r in self.db.execute(
            "SELECT t.name FROM tags t JOIN file_tags f ON f.tag_id = t.id WHERE f.path = ? ORDER BY t.name", (path,))]

    def tags_for(self, paths: Iterable[str]) -> dict[str, list[str]]:
        """Tags of many paths in as few queries as possible: {path: [names]} for the paths that have any."""
        out: dict[str, list[str]] = {}
        paths = list(paths)
        for i in range(0, len(paths), 500):
            chunk = paths[i:i + 500]
            marks = ",".join("?" * len(chunk))
            for path, name in self.db.execute(
                    f"SELECT f.path, t.name FROM file_tags f JOIN tags t ON t.id = f.tag_id WHERE f.path IN ({marks}) ORDER BY t.name", chunk):
                out.setdefault(path, []).append(name)
        return out

    def all_tags(self) -> list[tuple[str, int]]:
        return [(n, c) for n, c in self.db.execute(
            "SELECT t.name, COUNT(f.path) FROM tags t JOIN file_tags f ON f.tag_id = t.id GROUP BY t.id ORDER BY t.name")]

    def paths_with(self, name: str) -> list[str]:
        return [r[0] for r in self.db.execute(
            "SELECT f.path FROM file_tags f JOIN tags t ON t.id = f.tag_id WHERE t.name = ? ORDER BY f.path", (normalize_tag(name),))]

    def delete_tag(self, name: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM tags WHERE name = ?", (normalize_tag(name),))

    def rename_tag(self, old: str, new: str) -> bool:
        """False if `new` is already a tag (merging is not offered: the names would be lost)."""
        new = normalize_tag(new)
        if not new or self.db.execute("SELECT 1 FROM tags WHERE name = ? AND name != ?", (new, normalize_tag(old))).fetchone():
            return False
        with self.db:
            self.db.execute("UPDATE tags SET name = ? WHERE name = ?", (new, normalize_tag(old)))
        return True

    # --- colours of the tag namespaces
    def colours(self) -> dict[str, int]:
        return {ns.lower(): slot for ns, slot in self.db.execute("SELECT namespace, slot FROM namespace_colours")}

    def set_colour(self, namespace: str, slot: int | None) -> None:
        """Choose the palette slot of a namespace; None goes back to the default (see tagging.namespace_slot)."""
        with self.db:
            if slot is None:
                self.db.execute("DELETE FROM namespace_colours WHERE namespace = ?", (namespace.lower(),))
            else:
                self.db.execute("INSERT INTO namespace_colours(namespace, slot) VALUES (?, ?) "
                                "ON CONFLICT(namespace) DO UPDATE SET slot = excluded.slot", (namespace.lower(), slot))

    # --- excluded folders
    def exclude(self, folder: str) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO excluded(path) VALUES (?)", (folder.rstrip("/") or "/",))

    def include(self, folder: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM excluded WHERE path = ?", (folder.rstrip("/") or "/",))

    def excluded(self) -> list[str]:
        return [r[0] for r in self.db.execute("SELECT path FROM excluded ORDER BY path")]

    def is_excluded(self, path: str) -> bool:
        return _inside_any(path, self.excluded())

    def excluder(self):
        """A test for worker threads: it holds today's list, so it never touches the database (SQLite stays in one thread)."""
        folders = self.excluded()
        return lambda path: _inside_any(path, folders)

    # --- following the files
    def moved(self, pairs: Iterable[tuple[str, str]]) -> None:
        """Carry the data of renamed or moved items (and of everything inside a moved folder) to their new paths."""
        with self.db:
            for old, new in pairs:
                if old == new:
                    continue
                for table in ("favourites", "file_tags", "collection_items", "tag_order"):
                    self._rename_in(table, old, new)
                self._rename_in("excluded", old, new)

    def _rename_in(self, table: str, old: str, new: str) -> None:
        conflict = "OR IGNORE" if table in ("file_tags", "collection_items", "tag_order") else "OR REPLACE"
        self.db.execute(f"UPDATE {conflict} {table} SET path = ? WHERE path = ?", (new, old))
        self.db.execute(f"UPDATE {conflict} {table} SET path = ? || substr(path, ?) WHERE path LIKE ? ESCAPE '\\'",
                        (new, len(old) + 1, _like_prefix(old)))
        if table in ("file_tags", "collection_items", "tag_order"):      # rows that could not move because the target had them already
            self.db.execute(f"DELETE FROM {table} WHERE path = ? OR path LIKE ? ESCAPE '\\'", (old, _like_prefix(old)))

    def forget(self, paths: Iterable[str]) -> None:
        """Drop everything stored for deleted items (and for what was inside them)."""
        with self.db:
            for p in paths:
                for table in ("favourites", "file_tags", "excluded", "collection_items", "tag_order"):
                    self.db.execute(f"DELETE FROM {table} WHERE path = ? OR path LIKE ? ESCAPE '\\'", (p, _like_prefix(p)))
            self._drop_unused_tags()

    def prune_missing(self) -> int:
        """Forget paths that no longer exist (the folder may be an unplugged drive: only called when the user asks)."""
        gone = [p for p in {*self.favourites(), *(r[0] for r in self.db.execute("SELECT DISTINCT path FROM file_tags"))}
                if not os.path.lexists(p)]
        self.forget(gone)
        return len(gone)

    # --- export and import
    def export_data(self) -> dict:
        tags: dict[str, list[str]] = {}
        for path, name in self.db.execute("SELECT f.path, t.name FROM file_tags f JOIN tags t ON t.id = f.tag_id ORDER BY f.path, t.name"):
            tags.setdefault(path, []).append(name)
        from . import collections as col                                # (it builds on this module: imported here, not at the top)
        return {"format": "kurokkuwa-library", "version": EXPORT_VERSION, "favourites": self.favourites(), "tags": tags,
                "excluded": self.excluded(), "collections": [{"name": c.name, "paths": col.paths(self, c.id)} for c in col.all_collections(self)]}

    def export_json(self, path: str | Path) -> None:
        tmp = str(path) + ".kurokkuwa-part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.export_data(), f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    def import_data(self, data: object) -> tuple[int, str]:
        """Merge exported data in (nothing is removed). Returns (items added or kept, problem); problem is "" on success."""
        if not isinstance(data, dict) or data.get("format") != "kurokkuwa-library":
            return 0, "not a library export"
        if not isinstance(data.get("version"), int) or data["version"] > EXPORT_VERSION:
            return 0, "made by a newer version"
        count = 0
        for p in data.get("favourites", []):
            if isinstance(p, str) and p.startswith("/"):
                self.add_favourite(p)
                count += 1
        for p, names in (data.get("tags") or {}).items():
            if isinstance(p, str) and p.startswith("/") and isinstance(names, list):
                self.tag([p], [n for n in names if isinstance(n, str)])
                count += 1
        for p in data.get("excluded", []):
            if isinstance(p, str) and p.startswith("/"):
                self.exclude(p)
                count += 1
        from . import collections as col
        for entry in data.get("collections") or []:
            if isinstance(entry, dict) and isinstance(entry.get("name"), str) and isinstance(entry.get("paths"), list):
                name = col.clean_name(entry["name"])
                found = next((c.id for c in col.all_collections(self) if c.name.lower() == name.lower()), None) or col.create(self, name)
                if found is not None:
                    col.add(self, found, [p for p in entry["paths"] if isinstance(p, str) and p.startswith("/")])
                    count += 1
        return count, ""

    def import_json(self, path: str | Path) -> tuple[int, str]:
        try:
            with open(path, encoding="utf-8") as f:
                return self.import_data(json.load(f))
        except (OSError, ValueError) as exc:
            return 0, str(exc)


def _inside_any(path: str, folders: list[str]) -> bool:
    return any(path == e or path.startswith(e.rstrip("/") + "/") for e in folders)


def _statements(script: str) -> list[str]:
    return [s.strip() for s in script.split(";") if s.strip()]
