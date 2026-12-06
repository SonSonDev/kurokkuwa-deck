"""The shelf screen: the menu of views on the left (on wide windows) and, beside it, the view itself: a grid of covers in rows,
or a list for Tags and Collections. Drawn through the skin's hooks. `bands()` is pure geometry, tested without a display."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pygame

from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_ui.metrics import scroll_to
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.views import MenuRow

from .state import VIEWS, ShelfState

AHEAD_ROWS = 2                                   # rows each way whose covers are prepared before they scroll into view
RAIL_MIN_UNITS = 640                             # the rail of views needs a wide window (the uConsole in landscape is about 690 units)
MENU_MIN_UNITS = 100                             # the menu is as wide as its longest label (any language), at least this, at most a third
VIEW_NAMES = {"continue": N_("Continue reading"), "library": N_("Library"), "collections": N_("Collections"), "tags": N_("Tags"), "recent": N_("Recent"), "favourites": N_("Favourites")}


@dataclass(frozen=True)
class Band:
    y: int               # in content coordinates (the top of the content is 0)
    h: int
    first: int = 0       # index of its first entry
    count: int = 0       # entries in it


def filter_label(selector: str) -> str:
    """How a tag filter reads in the top bar: `#serie:berserk`, `#artist:*`, or « No artist » for `-artist:*`."""
    if selector.startswith("-") and selector.endswith(":*"):
        space = selector[1:-2]
        return tr("No {namespace}", namespace=space) if space else tr("No plain tag")
    return "#" + selector


def shelf_columns(width: int, cell_w: int) -> int:
    return max(1, width // max(1, cell_w))


def bands(width: int, cell: tuple[int, int], n_grid: int) -> list[Band]:
    """The rows of the grid from the top."""
    cols = shelf_columns(width, cell[0])
    return [Band(row * cell[1], cell[1], first, min(cols, n_grid - first)) for row, first in enumerate(range(0, n_grid, cols))]


def menu_visible(m) -> bool:
    return m.width_u >= RAIL_MIN_UNITS


def menu_width(p: Painter, total: int) -> int:
    """As wide as the longest label needs in the language of the interface, but never more than a third of the window."""
    skin, m = p.skin, p.m
    need = max(p.text_w(tr_var(VIEW_NAMES[v]), "cell", True) for v in VIEWS) + 2 * m.px(skin.margin_u)
    return int(min(max(need, m.px(MENU_MIN_UNITS)), total * 0.34))


def _focus_band(items: list[Band], state: ShelfState) -> Band | None:
    if state.zone == "rail":
        return None
    return next((b for b in items if b.first <= state.cursor < b.first + b.count), None)


def draw_menu(p: Painter, rect: pygame.Rect, state: ShelfState) -> None:
    """The menu of views: the one the focus is on is filled (the grid beside it previews it); when the grid has the focus the
    chosen view keeps a bar of the accent colour on its left, so it is clear where we are."""
    skin, m = p.skin, p.m
    pal, pad = skin.palette, m.px(skin.margin_u)
    p.fill(rect, pal.bg)
    p.vline(rect.right - 1, rect.y, rect.bottom, pal.line)
    row_h = m.px(skin.layer_row_u)
    for i, view in enumerate(VIEWS):
        row = pygame.Rect(rect.x, rect.y + i * row_h, rect.w - 1, row_h)
        chosen = view == state.view
        held = chosen and state.zone == "rail"                       # the menu has the focus and this entry is under it
        bg, fg = skin.focus_colors() if held else (None, pal.text)
        if bg:
            p.fill(row, bg)
        p.text(tr_var(VIEW_NAMES[view]), "cell", fg, (row.x + pad, row.centery), anchor="midleft", bold=chosen, max_w=row.w - pad - m.px(4))
        if chosen and not held:
            p.fill(pygame.Rect(row.x, row.y + m.px(2), m.px(5), row.h - m.px(4)), pal.accent)


def draw_list(p: Painter, area: pygame.Rect, state: ShelfState) -> None:
    """The Tags and Collections views: rows (the colour of a tag's namespace on the left), a heading inside a namespace."""
    skin, m = p.skin, p.m
    tags = state.view == "tags"
    source = state.browser if tags else state.clist
    rows = source.rows()
    if not rows:
        skin.paint_message(p, area, tr("No tags yet"), tr("Tag comics with the T key"))
        return
    row_h = m.px(skin.layer_row_u)
    head_h = row_h if tags else 0                                       # the strip of namespaces
    if head_h:
        skin.paint_chips(p, pygame.Rect(area.x, area.y, area.w, head_h), state.browser.chips())
    body = pygame.Rect(area.x, area.y + head_h, area.w, area.h - head_h)
    visible = max(1, body.h // row_h)
    source.top = scroll_to(source.top, source.cursor, visible, len(rows))
    for i in range(visible):
        idx = source.top + i
        if idx >= len(rows):
            break
        r = rows[idx]
        rect = pygame.Rect(body.x, body.y + i * row_h, body.w, row_h)
        mark = getattr(r, "state", "") if tags and r.kind in ("tag", "all", "none") else None      # a tag can be chosen; a collection cannot
        skin.paint_menu_row(p, rect, MenuRow(r.label, r.hint, None if mark is None else bool(mark), state.zone == "grid" and idx == source.cursor,
                                             "sign", mark == "-", getattr(r, "dim", False)))
        slot = getattr(r, "slot", None)
        if slot is not None:
            p.fill(pygame.Rect(rect.x, rect.y + m.px(2), m.px(5), rect.h - m.px(4)), skin.tag_colour(slot))
    skin.paint_scrollbar(p, body, source.top, visible, len(rows))


def empty_text(state: ShelfState, busy: bool) -> tuple[str, str]:
    """What an empty view says (title, detail)."""
    if busy:
        return tr("Looking for comics…"), ""
    if state.view == "continue":
        return tr("Nothing to continue"), tr("A comic you have started, and not finished, is listed here")
    if state.view == "favourites":
        return tr("No favourite yet"), tr("Ctrl+D makes the comic under the focus a favourite")
    if state.view == "recent":
        return tr("Nothing read yet"), ""
    if state.filter != "all" or state.tags:
        return tr("Nothing here"), tr("Another filter shows the other comics")
    return tr("No comics yet"), tr("Choose the folders that hold them with the Actions menu")


def draw_shelf(p: Painter, area: pygame.Rect, state: ShelfState, size: str,
               cover_of: Callable[[str], "pygame.Surface | None"], busy: bool = False) -> list[str]:
    """Paint the menu and the view in `area`; returns the paths whose covers are wanted, those on screen first."""
    skin, m = p.skin, p.m
    rail_w = menu_width(p, area.w) if menu_visible(m) else 0
    state.sync_rail(bool(rail_w))
    if rail_w:
        draw_menu(p, pygame.Rect(area.x, area.y, rail_w, area.h), state)
        area = pygame.Rect(area.x + rail_w, area.y, area.w - rail_w, area.h)
    if state.is_list:
        draw_list(p, area, state)
        return []
    if not state.entries:
        skin.paint_message(p, area, *empty_text(state, busy))
        return []
    cell = skin.shelf_cell(m, size)
    cols = shelf_columns(area.w, cell[0])
    state.columns = cols
    cell_w = area.w // cols
    all_bands = bands(area.w, cell, len(state.entries))
    total = all_bands[-1].y + all_bands[-1].h if all_bands else 0
    focus = _focus_band(all_bands, state)
    if focus is not None:
        top, bottom = focus.y, focus.y + focus.h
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
        for c in range(b.count):
            idx = b.first + c
            e = state.entries[idx]
            (visible if on_screen else ahead).append(e.path)
            if not on_screen:
                continue
            focused = state.zone == "grid" and idx == state.cursor
            carried = e.path == state.grab                                  # the comic being carried is marked like a selected one
            skin.paint_shelf_tile(p, pygame.Rect(area.x + c * cell_w, y, cell_w, b.h), cover_of(e.path), title=e.heading,
                                  subtitle=e.caption, progress=e.fraction, status=e.status, focused=focused,
                                  selected=carried or e.path in state.selected, favourite=getattr(e, "favourite", False))
    p.surface.set_clip(clip)
    if total > area.h:
        row_h = max(1, cell[1])
        skin.paint_scrollbar(p, area, state.scroll // row_h, max(1, area.h // row_h), max(1, total // row_h))
    return visible + ahead
