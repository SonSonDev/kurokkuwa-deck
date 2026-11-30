"""The comics of the library as the screens see them: entries with their reading state, filters, sorts.

Every screen reads comics through `Catalogue`, never from the index, and every comic goes through a `Gate`. Today the gate
lets everything through (`OpenGate`); the vault will be another gate that hides what is locked, so that totals, the
"continue reading" row, search and the covers all agree, without touching a screen. Pure: no Pygame."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from zettai_media.index import Item
from zettai_media.progress import ProgressStore

FILTERS = ("all", "unread", "reading", "finished")
SORTS = ("series", "title", "recent", "added")


class Gate(Protocol):
    def visible(self, path: str) -> bool:
        """Whether this comic may appear at all (in a list, a count, a row, a search)."""


class OpenGate:
    """Everything is visible: the library without a vault."""

    def visible(self, path: str) -> bool:
        return True


@dataclass(frozen=True)
class Entry:
    path: str
    title: str
    series: str
    number: float | None
    pages: int                  # 0 while the archive has not been read yet
    status: str                 # "new", "reading" or "finished"
    fraction: float             # how far the reader got, 0..1
    updated: float              # when it was last read (0: never)


def number_text(number: float | None) -> str:
    if number is None:
        return ""
    return str(int(number)) if number == int(number) else f"{number:g}"


class Catalogue:
    def __init__(self, store: ProgressStore, gate: Gate | None = None):
        self.store, self.gate = store, gate or OpenGate()

    @property
    def index(self):
        return self.store.index

    # --- reading the library
    def entries(self, filter: str = "all", sort: str = "series") -> list[Entry]:
        self.store.flush()                                         # what the reader just recorded counts at once
        places = self.index.progress_map("comics")
        out = []
        for item in self.index.items("comics", order=sort if sort in SORTS else "series"):
            if not self.gate.visible(item.path):
                continue
            entry = self._entry(item, places.get(item.path))
            if filter == "all" or entry.status == {"unread": "new"}.get(filter, filter):
                out.append(entry)
        return out

    def continuing(self, limit: int = 12) -> list[Entry]:
        """Started and not finished, most recently read first."""
        self.store.flush()
        out = []
        for item, place in self.index.continuing("comics", limit * 2):
            if self.gate.visible(item.path):
                out.append(self._entry(item, place))
        return out[:limit]

    def total(self) -> int:
        return sum(1 for i in self.index.items("comics") if self.gate.visible(i.path))

    def can_open(self, path: str) -> bool:
        """The one question asked before any comic is opened, from the shelf, the command line or the explorer."""
        return self.gate.visible(path) and self.index.item(path) is not None

    # --- changing it
    def mark(self, path: str, finished: bool) -> None:
        item = self.index.item(path)
        if item is None or not self.gate.visible(path):
            return
        if not finished:
            self.store.forget(path)
            return
        pages = int(item.meta.get("pages") or 1)
        self.store.put(path, pages - 1, pages, finished=True)

    # --- one entry
    @staticmethod
    def _entry(item: Item, place) -> Entry:
        pages = int(item.meta.get("pages") or 0)
        if place is None:
            status, fraction, updated = "new", 0.0, 0.0
        elif place.finished:
            status, fraction, updated = "finished", 1.0, place.updated
        else:
            total = place.total or pages or 1
            status, fraction, updated = "reading", min(1.0, (place.position + 1) / total), place.updated
        return Entry(item.path, item.title or item.path, item.series, item.number, pages, status, fraction, updated)
