"""The comics of the library as the screens see them: entries with their reading state, filters, sorts.

Every screen reads comics through `Catalogue`, never from the index, and every comic goes through a `Gate`. Today the gate
lets everything through (`OpenGate`); the vault will be another gate that hides what is locked, so that totals, the
"continue reading" row, search and the covers all agree, without touching a screen. Pure: no Pygame."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Protocol

from zettai_core.i18n import trn
from zettai_core.sorting import natural_key
from zettai_media import tagging
from zettai_media.index import Item
from zettai_media.library import Library
from zettai_media.progress import ProgressStore

FILTERS = ("all", "unread", "reading", "finished")
SORTS = ("series", "title", "added", "read")        # "read": the ones read most recently first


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
    tags: tuple[str, ...] = ()
    favourite: bool = False

    @property
    def heading(self) -> str:
        """The first line under a cover: its series, else its own title (the shelf is sorted by series, so it reads as a run)."""
        return self.series or self.title

    @property
    def caption(self) -> str:
        """The second line: its number and how far the reader got; the title when the series has no number for it."""
        bits = []
        if self.number is not None:
            bits.append("#" + number_text(self.number))
        elif self.series and self.title != self.series:
            bits.append(self.title)
        if self.status == "reading":
            bits.append(f"{round(self.fraction * 100)}%")
        return " ".join(bits)


@dataclass(frozen=True)
class SeriesEntry:
    """Several comics of one series, shown as one cover (its first issue) that opens the series page."""
    name: str
    path: str                   # the first issue: its cover stands for the series, and it is what the covers' cache is keyed by
    count: int
    read: int                   # issues finished
    status: str                 # "new" (none opened), "reading" or "finished" (all read)
    fraction: float             # share of the issues finished
    updated: float

    @property
    def heading(self) -> str:
        return self.name

    @property
    def caption(self) -> str:
        return trn("{n} issue", "{n} issues", self.count)

def _tagged(entry: Entry, selectors) -> bool:
    """Every selector matches one of the comic's tags: a tag name, or `artist:*` for any tag of a namespace."""
    names = {t.lower() for t in entry.tags}
    spaces = {tagging.split_tag(t)[0].lower() for t in entry.tags}
    return all((s[:-2].lower() in spaces) if s.endswith(":*") else s.lower() in names for s in selectors)


def _wanted(entry, filter: str) -> bool:
    return filter == "all" or entry.status == {"unread": "new"}.get(filter, filter)


def _series_entry(name: str, issues: list[Entry]) -> SeriesEntry:
    read = sum(1 for e in issues if e.status == "finished")
    started = any(e.status != "new" for e in issues)
    status = "finished" if read == len(issues) else "reading" if started else "new"
    return SeriesEntry(name, issues[0].path, len(issues), read, status, read / len(issues), max(e.updated for e in issues))


def number_text(number: float | None) -> str:
    if number is None:
        return ""
    return str(int(number)) if number == int(number) else f"{number:g}"


class Catalogue:
    def __init__(self, store: ProgressStore, gate: Gate | None = None, library: Library | None = None):
        self.store, self.gate, self.library = store, gate or OpenGate(), library

    @property
    def index(self):
        return self.store.index

    # --- reading the library
    def entries(self, filter: str = "all", sort: str = "series", tags: tuple[str, ...] | list[str] = ()) -> list[Entry]:
        self.store.flush()                                         # what the reader just recorded counts at once
        places = self.index.progress_map("comics")
        out = []
        for item in self.index.items("comics", order="added" if sort == "added" else "series"):
            if not self.gate.visible(item.path):
                continue
            entry = self._entry(item, places.get(item.path))
            if _wanted(entry, filter):
                out.append(entry)
        if sort == "title":
            out.sort(key=lambda e: natural_key(e.title))
        elif sort == "read":
            out.sort(key=lambda e: -e.updated)
        out = self._decorate(out)
        return [e for e in out if _tagged(e, tags)] if tags else out

    def series(self, filter: str = "all", tags=()) -> list[Entry | SeriesEntry]:
        """One tile per series (a comic alone in its series is shown as itself), in alphabetical order."""
        groups: dict[str, list[Entry]] = {}
        for e in self.entries("all", "series", tags):
            groups.setdefault(e.heading, []).append(e)
        out: list[Entry | SeriesEntry] = []
        for name in sorted(groups, key=natural_key):
            issues = groups[name]
            tile = issues[0] if len(issues) == 1 else _series_entry(name, issues)
            if _wanted(tile, filter):
                out.append(tile)
        return out

    def issues(self, name: str, filter: str = "all", tags=()) -> list[Entry]:
        """The comics of one series, in reading order."""
        return [e for e in self.entries(filter, "series", tags) if e.heading == name]

    def recent(self, filter: str = "all", tags=()) -> list[Entry]:
        """What was opened, the latest first."""
        return [e for e in self.entries(filter, "read", tags) if e.updated > 0]

    def favourites(self, filter: str = "all", tags=()) -> list[Entry]:
        return [e for e in self.entries(filter, "series", tags) if e.favourite]

    def continuing(self, limit: int = 12) -> list[Entry]:
        """Started and not finished, most recently read first."""
        self.store.flush()
        out = []
        for item, place in self.index.continuing("comics", limit * 2):
            if self.gate.visible(item.path):
                out.append(self._entry(item, place))
        return self._decorate(out[:limit])

    def total(self) -> int:
        return sum(1 for i in self.index.items("comics") if self.gate.visible(i.path))

    def can_open(self, path: str) -> bool:
        """The one question asked before any comic is opened, from the shelf, the command line or the explorer."""
        return self.gate.visible(path)

    # --- tags and favourites (all through the gate: a hidden comic cannot be tagged, listed or counted)
    @property
    def has_tags(self) -> bool:
        return self.library is not None

    def _decorate(self, entries: list[Entry]) -> list[Entry]:
        if self.library is None or not entries:
            return entries
        tags = self.library.tags_for([e.path for e in entries])
        favourites = set(self.library.favourites())
        return [replace(e, tags=tuple(tags.get(e.path, ())), favourite=e.path in favourites) for e in entries]

    def tags_of(self, path: str) -> list[str]:
        return self.library.tags_of(path) if self.library is not None and self.gate.visible(path) else []

    def tag(self, paths: list[str], add: list[str], remove: list[str] = ()) -> None:
        if self.library is None:
            return
        paths = [p for p in paths if self.gate.visible(p)]
        if add:
            self.library.tag(paths, add)
        if remove:
            self.library.untag(paths, remove)

    def toggle_favourite(self, paths: list[str]) -> bool | None:
        """Every one a favourite, or the missing ones become favourites; returns the new state (None: nothing to do)."""
        paths = [p for p in paths if self.gate.visible(p)]
        if self.library is None or not paths:
            return None
        on = not all(self.library.is_favourite(p) for p in paths)
        for p in paths:
            self.library.add_favourite(p) if on else self.library.remove_favourite(p)
        return on

    def tag_rows(self) -> list[tagging.NamespaceRow]:
        """The two-level list of tags, counted over the comics the gate lets through (not over every file the explorer tagged)."""
        counts: dict[str, int] = {}
        for e in self.entries():
            for name in e.tags:
                counts[name] = counts.get(name, 0) + 1
        groups: dict[str, list[tuple[str, int]]] = {}
        comics: dict[str, set[str]] = {}
        for e in self.entries():
            for name in e.tags:
                comics.setdefault(tagging.split_tag(name)[0], set()).add(e.path)
        for name, n in counts.items():
            groups.setdefault(tagging.split_tag(name)[0], []).append((name, n))
        return [tagging.NamespaceRow(ns, tuple(sorted(groups[ns], key=lambda t: tagging.split_tag(t[0])[1].lower())), len(comics[ns]))
                for ns in sorted(groups, key=lambda n: (n == "", n.lower()))]

    def complete(self, text: str) -> str:
        return tagging.complete(text, self.library) if self.library is not None else text

    def colours(self) -> dict[str, int]:
        return self.library.colours() if self.library is not None else {}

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
