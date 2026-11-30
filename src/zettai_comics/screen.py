"""The shelf screen: where each band goes (a "continue reading" row, then the grid of the whole shelf) and how it is drawn
through the skin's hooks. `bands()` is pure geometry and is tested without a display."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pygame

from zettai_core.i18n import tr
from zettai_ui.painter import Painter

from .catalogue import Entry, number_text
from .state import ShelfState

AHEAD_ROWS = 2                                   # rows each way whose covers are prepared before they scroll into view


@dataclass(frozen=True)
class Band:
    kind: str            # "header", "row" (the continue row) or "grid" (a row of the shelf)
    y: int               # in content coordinates (the top of the content is 0)
    h: int
    first: int = 0       # index of its first entry (rows)
    count: int = 0       # entries in it (rows) or in its section (headers)
    title: str = ""


def shelf_columns(width: int, cell_w: int) -> int:
    return max(1, width // max(1, cell_w))


def bands(width: int, cell: tuple[int, int], header_h: int, n_continue: int, n_grid: int) -> list[Band]:
    """The bands from the top: [header + continue row] when there is one, then [header + rows of the grid]."""
    cols = shelf_columns(width, cell[0])
    out, y = [], 0
    if n_continue:
        out.append(Band("header", y, header_h, count=n_continue, title=tr("Continue reading")))
        y += header_h
        out.append(Band("row", y, cell[1], 0, min(n_continue, cols)))
        y += cell[1]
        out.append(Band("header", y, header_h, count=n_grid, title=tr("Library")))
        y += header_h
    for first in range(0, n_grid, cols):
        out.append(Band("grid", y, cell[1], first, min(cols, n_grid - first)))
        y += cell[1]
    return out


def heading(e: Entry) -> str:
    """The first line under a cover: its series, else its own title (the shelf is sorted by series, so it reads as a run)."""
    return e.series or e.title


def caption(e: Entry) -> str:
    """The second line: its number and how far the reader got; the title when the series has no number for it."""
    bits = []
    if e.number is not None:
        bits.append("#" + number_text(e.number))
    elif e.series and e.title != e.series:
        bits.append(e.title)
    if e.status == "reading":
        bits.append(f"{round(e.fraction * 100)}%")
    return " ".join(bits)


def _focus_band(items: list[Band], state: ShelfState, cols: int) -> Band | None:
    if state.zone == "continue":
        return next((b for b in items if b.kind == "row"), None)
    return next((b for b in items if b.kind == "grid" and b.first <= state.cursor < b.first + b.count), None)


def draw_shelf(p: Painter, area: pygame.Rect, state: ShelfState, size: str,
               cover_of: Callable[[str], "pygame.Surface | None"]) -> list[str]:
    """Paint the shelf in `area`; returns the paths whose covers are wanted, those on screen first."""
    skin, m = p.skin, p.m
    cell = skin.shelf_cell(m, size)
    head_h = skin.gallery_header_h(m)
    cols = shelf_columns(area.w, cell[0])
    state.columns = cols
    cell_w = area.w // cols
    all_bands = bands(area.w, cell, head_h, len(state.continuing) if state.row_visible else 0, len(state.entries))
    total = all_bands[-1].y + all_bands[-1].h if all_bands else 0
    focus = _focus_band(all_bands, state, cols)
    if focus is not None:
        top, bottom = focus.y, focus.y + focus.h
        if focus.kind == "row" or (state.row_visible and focus.first == 0):
            top -= head_h                                         # the first row of a section shows its heading
        if top < state.scroll:
            state.scroll = top
        elif bottom > state.scroll + area.h:
            state.scroll = bottom - area.h
    state.scroll = max(0, min(state.scroll, max(0, total - area.h)))
    visible, ahead = [], []
    clip = p.surface.get_clip()
    p.surface.set_clip(area)
    for b in all_bands:
        y = area.y + b.y - state.scroll
        if y + b.h < area.y - AHEAD_ROWS * cell[1] or y > area.bottom + AHEAD_ROWS * cell[1]:
            continue
        on_screen = y + b.h > area.y and y < area.bottom
        if b.kind == "header":
            if on_screen:
                skin.paint_gallery_header(p, pygame.Rect(area.x, y, area.w, b.h), b.title, b.count)
            continue
        items = state.continuing if b.kind == "row" else state.entries
        for c in range(b.count):
            idx = b.first + c
            e = items[idx]
            (visible if on_screen else ahead).append(e.path)
            if not on_screen:
                continue
            focused = state.zone == ("continue" if b.kind == "row" else "grid") and idx == state.cursor
            skin.paint_shelf_tile(p, pygame.Rect(area.x + c * cell_w, y, cell_w, b.h), cover_of(e.path), title=heading(e),
                                  subtitle=caption(e), progress=e.fraction, status=e.status, focused=focused, selected=False)
    p.surface.set_clip(clip)
    if total > area.h:
        row_h = max(1, cell[1])
        skin.paint_scrollbar(p, area, state.scroll // row_h, max(1, area.h // row_h), max(1, total // row_h))
    return visible + ahead
