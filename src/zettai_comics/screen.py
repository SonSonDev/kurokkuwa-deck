"""The shelf screen: where each band goes (a "continue reading" row, then the grid of the shelf), the rail of views on wide
screens, and how they are drawn through the skin's hooks. `bands()` is pure geometry and is tested without a display."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pygame

from zettai_core.i18n import N_, tr, tr_var
from zettai_ui.metrics import scroll_to
from zettai_ui.painter import Painter
from zettai_ui.views import MenuRow

from .state import VIEWS, ShelfState

AHEAD_ROWS = 2                                   # rows each way whose covers are prepared before they scroll into view
RAIL_MIN_UNITS = 640                             # the rail of views needs a wide window (the uConsole in landscape is about 690 units)
RAIL_UNITS = 96
VIEW_NAMES = {"library": N_("Library"), "collections": N_("Collections"), "tags": N_("Tags"), "recent": N_("Recent"), "favourites": N_("Favourites")}


@dataclass(frozen=True)
class Band:
    kind: str            # "header", "row" (the continue row) or "grid" (a row of the shelf)
    y: int               # in content coordinates (the top of the content is 0)
    h: int
    first: int = 0       # index of its first entry (rows)
    count: int = 0       # entries in it (rows) or in its section (headers)
    title: str = ""


def filter_label(selector: str) -> str:
    """How a tag filter reads in the top bar: `#serie:berserk`, `#artist:*`, or « No artist » for `-artist:*`."""
    if selector.startswith("-") and selector.endswith(":*"):
        space = selector[1:-2]
        return tr("No {namespace}", namespace=space) if space else tr("No plain tag")
    return "#" + selector


def shelf_columns(width: int, cell_w: int) -> int:
    return max(1, width // max(1, cell_w))


def bands(width: int, cell: tuple[int, int], header_h: int, n_continue: int, n_grid: int, grid_title: str = "") -> list[Band]:
    """The bands from the top: [header + continue row + heading of the grid] when there is a continue row, then the grid rows."""
    cols = shelf_columns(width, cell[0])
    out, y = [], 0
    if n_continue:
        out.append(Band("header", y, header_h, count=n_continue, title=tr("Continue reading")))
        y += header_h
        out.append(Band("row", y, cell[1], 0, min(n_continue, cols)))
        y += cell[1]
        out.append(Band("header", y, header_h, count=n_grid, title=grid_title or tr("Library")))
        y += header_h
    for first in range(0, n_grid, cols):
        out.append(Band("grid", y, cell[1], first, min(cols, n_grid - first)))
        y += cell[1]
    return out


def rail_width(m) -> int:
    return m.px(RAIL_UNITS) if m.width_u >= RAIL_MIN_UNITS else 0


def _focus_band(items: list[Band], state: ShelfState) -> Band | None:
    if state.zone == "continue":
        return next((b for b in items if b.kind == "row"), None)
    if state.zone == "rail":
        return None
    return next((b for b in items if b.kind == "grid" and b.first <= state.cursor < b.first + b.count), None)


def draw_list(p: Painter, area: pygame.Rect, state: ShelfState) -> None:
    """The Tags and Collections views: rows (the colour of a tag's namespace on the left), a heading inside a namespace."""
    skin, m = p.skin, p.m
    tags = state.view == "tags"
    source = state.browser if tags else state.clist
    rows = source.rows()
    if not rows:
        skin.paint_message(p, area, tr("No tags yet"), tr("Tag comics with the T key"))
        return
    title = source.title if tags else ""
    head_h = skin.gallery_header_h(m) if title else 0
    if head_h:
        skin.paint_gallery_header(p, pygame.Rect(area.x, area.y, area.w, head_h), title, len(rows))
    row_h = m.px(skin.layer_row_u)
    body = pygame.Rect(area.x, area.y + head_h, area.w, area.h - head_h)
    visible = max(1, body.h // row_h)
    source.top = scroll_to(source.top, source.cursor, visible, len(rows))
    for i in range(visible):
        idx = source.top + i
        if idx >= len(rows):
            break
        r = rows[idx]
        rect = pygame.Rect(body.x, body.y + i * row_h, body.w, row_h)
        skin.paint_menu_row(p, rect, MenuRow(r.label, r.hint, None, state.zone == "grid" and idx == source.cursor))
        slot = getattr(r, "slot", None)
        if slot is not None:
            p.fill(pygame.Rect(rect.x, rect.y + m.px(2), m.px(5), rect.h - m.px(4)), skin.tag_colour(slot))
    skin.paint_scrollbar(p, body, source.top, visible, len(rows))


def draw_shelf(p: Painter, area: pygame.Rect, state: ShelfState, size: str,
               cover_of: Callable[[str], "pygame.Surface | None"]) -> list[str]:
    """Paint the shelf (and the rail) in `area`; returns the paths whose covers are wanted, those on screen first."""
    skin, m = p.skin, p.m
    rail_w = rail_width(m)
    state.rail = bool(rail_w)
    if rail_w:
        rail = pygame.Rect(area.right - rail_w, area.y, rail_w, area.h)
        skin.paint_gallery_rail(p, rail, [tr_var(VIEW_NAMES[v]) for v in VIEWS], VIEWS.index(state.view))
        if state.zone == "rail":
            p.border(rail.inflate(-m.px(4), -m.px(4)), skin.palette.accent, 2)
        area = pygame.Rect(area.x, area.y, area.w - rail_w, area.h)
    if state.is_list:
        draw_list(p, area, state)
        return []
    cell = skin.shelf_cell(m, size)
    head_h = skin.gallery_header_h(m)
    cols = shelf_columns(area.w, cell[0])
    state.columns = cols
    cell_w = area.w // cols
    grid_title = tr_var(VIEW_NAMES[state.view])
    all_bands = bands(area.w, cell, head_h, len(state.continuing) if state.row_visible else 0, len(state.entries), grid_title)
    total = all_bands[-1].y + all_bands[-1].h if all_bands else 0
    focus = _focus_band(all_bands, state)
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
            carried = e.path == state.grab                                  # the comic being carried is marked like a selected one
            skin.paint_shelf_tile(p, pygame.Rect(area.x + c * cell_w, y, cell_w, b.h), cover_of(e.path), title=e.heading,
                                  subtitle=e.caption, progress=e.fraction, status=e.status, focused=focused,
                                  selected=carried or e.path in state.selected, favourite=getattr(e, "favourite", False))
    p.surface.set_clip(clip)
    if total > area.h:
        row_h = max(1, cell[1])
        skin.paint_scrollbar(p, area, state.scroll // row_h, max(1, area.h // row_h), max(1, total // row_h))
    return visible + ahead
