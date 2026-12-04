"""Collections: named lists of files (reading lists) that keep the order the owner gave them, on top of `Library`. A file may be
in several collections; leaving the library, being deleted or moved is followed by `Library.forget` / `Library.moved`. Pure."""
from __future__ import annotations

import time
from collections.abc import Iterable
from dataclasses import dataclass

from .library import Library

MAX_NAME = 40


@dataclass(frozen=True)
class Collection:
    id: int
    name: str
    count: int                  # files in it (the app counts what it may show)


def clean_name(name: str) -> str:
    return " ".join(name.split())[:MAX_NAME]


def all_collections(lib: Library) -> list[Collection]:
    rows = lib.db.execute("SELECT c.id, c.name, COUNT(i.path) FROM collections c LEFT JOIN collection_items i ON i.collection_id = c.id "
                          "GROUP BY c.id ORDER BY c.position, c.name COLLATE NOCASE")
    return [Collection(i, n, c) for i, n, c in rows]


def create(lib: Library, name: str) -> int | None:
    """A new empty collection at the end of the list; None when the name is empty or taken."""
    name = clean_name(name)
    if not name:
        return None
    with lib.db:
        last = lib.db.execute("SELECT COALESCE(MAX(position), -1) FROM collections").fetchone()[0]
        cur = lib.db.execute("INSERT OR IGNORE INTO collections(name, position, created) VALUES (?, ?, ?)", (name, last + 1, time.time()))
    return cur.lastrowid if cur.rowcount else None


def rename(lib: Library, collection_id: int, name: str) -> bool:
    """False when the name is empty or belongs to another collection."""
    name = clean_name(name)
    if not name or lib.db.execute("SELECT 1 FROM collections WHERE name = ? AND id != ?", (name, collection_id)).fetchone():
        return False
    with lib.db:
        lib.db.execute("UPDATE collections SET name = ? WHERE id = ?", (name, collection_id))
    return True


def delete(lib: Library, collection_id: int) -> None:
    with lib.db:
        lib.db.execute("DELETE FROM collections WHERE id = ?", (collection_id,))


def paths(lib: Library, collection_id: int) -> list[str]:
    return [r[0] for r in lib.db.execute("SELECT path FROM collection_items WHERE collection_id = ? ORDER BY position, path", (collection_id,))]


def containing(lib: Library, path: str) -> list[int]:
    return [r[0] for r in lib.db.execute("SELECT collection_id FROM collection_items WHERE path = ?", (path,))]


def add(lib: Library, collection_id: int, new: Iterable[str]) -> int:
    """Put files at the end, in the order given, skipping those already there; returns how many were added."""
    have = paths(lib, collection_id)
    seen = set(have)
    added = [p for p in dict.fromkeys(new) if p not in seen]
    _write(lib, collection_id, have + added)
    return len(added)


def remove(lib: Library, collection_id: int, gone: Iterable[str]) -> None:
    out = set(gone)
    _write(lib, collection_id, [p for p in paths(lib, collection_id) if p not in out])


def move(lib: Library, collection_id: int, path: str, to_index: int) -> None:
    """Take `path` to position `to_index` (0 = first); the others close ranks."""
    order = paths(lib, collection_id)
    if path not in order:
        return
    order.remove(path)
    order.insert(max(0, min(to_index, len(order))), path)
    _write(lib, collection_id, order)


def set_order(lib: Library, collection_id: int, order: list[str]) -> None:
    """Write a whole order at once (what a screen that shows only some of the files hands back)."""
    _write(lib, collection_id, list(dict.fromkeys(order)))


def _write(lib: Library, collection_id: int, order: list[str]) -> None:
    with lib.db:
        lib.db.execute("DELETE FROM collection_items WHERE collection_id = ?", (collection_id,))
        lib.db.executemany("INSERT INTO collection_items(collection_id, path, position) VALUES (?, ?, ?)",
                           [(collection_id, p, i) for i, p in enumerate(order)])
