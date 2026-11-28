"""The gallery's model: pictures grouped into sections (by day, month or folder) and laid out in rows of tiles. Pure.

`Layout` turns sections into rows (a header row, then rows of up to `columns` tiles) and answers the questions a screen asks:
which tile is where, which tile is above or below this one, which rows are visible. Nothing here draws."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field

GROUPINGS = ("day", "month", "folder", "none")


@dataclass(frozen=True)
class Item:
    path: str
    name: str
    mtime: float
    folder: str


@dataclass(frozen=True)
class Section:
    key: str
    title: str
    items: tuple[Item, ...]


def to_items(entries) -> list[Item]:
    return [Item(e.path, e.name, e.mtime, os.path.dirname(e.path)) for e in entries]


def _key(item: Item, grouping: str) -> tuple[str, str]:
    if grouping == "day":
        t = time.strftime("%Y-%m-%d", time.localtime(item.mtime))
        return t, t
    if grouping == "month":
        t = time.strftime("%Y-%m", time.localtime(item.mtime))
        return t, t
    if grouping == "folder":
        return item.folder, os.path.basename(item.folder.rstrip("/")) or "/"
    return "", ""


def group(items: list[Item], grouping: str, newest_first: bool = True) -> list[Section]:
    """Sections in order (newest first for dates, by name for folders); items inside by date, newest first."""
    buckets: dict[str, tuple[str, list[Item]]] = {}
    for it in items:
        k, title = _key(it, grouping)
        buckets.setdefault(k, (title, []))[1].append(it)
    ordered = sorted(buckets.items(), key=lambda kv: kv[0].lower() if grouping == "folder" else kv[0], reverse=newest_first and grouping in ("day", "month"))
    return [Section(k, title, tuple(sorted(its, key=lambda i: (i.mtime, i.name), reverse=newest_first))) for k, (title, its) in ordered]


@dataclass(frozen=True)
class Row:
    kind: str                 # "header" or "tiles"
    section: int
    first: int = 0            # tiles: flat index of the first tile
    count: int = 0
    title: str = ""
    total: int = 0            # header: pictures in the section


@dataclass
class Layout:
    sections: list[Section]
    columns: int
    rows: list[Row] = field(default_factory=list)
    flat: list[Item] = field(default_factory=list)
    _row_of: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.columns = max(1, self.columns)
        index = 0
        for si, sec in enumerate(self.sections):
            if sec.title:
                self.rows.append(Row("header", si, title=sec.title, total=len(sec.items)))
            for start in range(0, len(sec.items), self.columns):
                n = min(self.columns, len(sec.items) - start)
                self.rows.append(Row("tiles", si, index + start, n))
                self._row_of.extend([len(self.rows) - 1] * n)
            self.flat.extend(sec.items)
            index += len(sec.items)

    def __len__(self) -> int:
        return len(self.flat)

    def locate(self, index: int) -> tuple[int, int]:
        """(row number, column) of a tile."""
        row = self._row_of[index]
        return row, index - self.rows[row].first

    def move(self, index: int, direction: str) -> int:
        """The tile reached from `index` by left / right / up / down (stays put at the edges)."""
        if not self.flat:
            return 0
        if direction == "left":
            return max(0, index - 1)
        if direction == "right":
            return min(len(self.flat) - 1, index + 1)
        row, col = self.locate(index)
        step = -1 if direction == "up" else 1
        r = row + step
        while 0 <= r < len(self.rows) and self.rows[r].kind != "tiles":
            r += step
        if not 0 <= r < len(self.rows):
            return index
        target = self.rows[r]
        return target.first + min(col, target.count - 1)

    def section_start(self, index: int, step: int) -> int:
        """The first tile of the section after (step 1) or before (-1) the one holding `index`."""
        if not self.sections:
            return 0
        si = self.rows[self._row_of[index]].section
        si = min(max(si + step, 0), len(self.sections) - 1)
        return sum(len(s.items) for s in self.sections[:si])

    def section_of(self, index: int) -> int:
        return self.rows[self._row_of[index]].section if self.flat else 0

    def visible_rows(self, top: int, height_of: "callable", room: int) -> list[int]:
        """Row numbers from `top` that fit in `room` pixels (at least one)."""
        out, used = [], 0
        for r in range(top, len(self.rows)):
            h = height_of(self.rows[r])
            if used + h > room and out:
                break
            out.append(r)
            used += h
        return out

    def scroll_to(self, top: int, index: int, height_of: "callable", room: int) -> int:
        """The first row to show so that the tile `index` is fully visible, moving as little as possible."""
        if not self.flat:
            return 0
        row = self._row_of[index]
        # show the section header with its first row of tiles
        if self.rows[row].kind == "tiles" and row > 0 and self.rows[row - 1].kind == "header" and self.rows[row - 1].section == self.rows[row].section:
            first_in_section = row == self._first_tile_row(self.rows[row].section)
            if first_in_section:
                row_for_top = row - 1
            else:
                row_for_top = row
        else:
            row_for_top = row
        if row_for_top < top:
            return row_for_top
        while row not in self.visible_rows(top, height_of, room) and top < row:
            top += 1
        return top

    def _first_tile_row(self, section: int) -> int:
        for i, r in enumerate(self.rows):
            if r.section == section and r.kind == "tiles":
                return i
        return 0
