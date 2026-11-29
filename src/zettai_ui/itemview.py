"""Lay out and draw a list or a grid of items through the skin. Screens pass view models, never pixels."""
from __future__ import annotations

from collections.abc import Sequence

import pygame

from . import flags
from .metrics import Metrics, Viewport
from .painter import Painter
from .skin import Skin
from .views import Columns, RowView


def columns_for(m: Metrics) -> Columns:
    """Which columns fit: decided by the window's size class, the same for every skin."""
    if m.size_class == "compact":
        return Columns(size=False, date=False, kind=False, compact=True)
    return Columns(size=True, date=True, kind=m.size_class == "expanded", compact=False)


def viewport_for(skin: Skin, m: Metrics, view: str) -> Viewport:
    """Rows and columns that fit: needed before drawing, to move by pages and keep the cursor visible."""
    lay = skin.layout(m, col_heads=view == "list")
    if view == "grid":
        return Viewport(rows=max(1, lay.body.h // lay.tile), columns=max(1, (lay.body.w - 2 * lay.margin) // lay.tile))
    return Viewport(rows=max(1, lay.body.h // lay.row_h), columns=1)


NO_FLAG = "-"              # `RowView.flag`: keep the room, draw nothing
FLAG_SHARE = 0.56          # a flag is this share of the row's height tall, and 1.5 times as wide
FLAG_GAP_U = 8             # units of space on each side of it


def flag_rect(p: Painter, rect: pygame.Rect) -> pygame.Rect:
    """Where the flag of a row goes: at its right end, centred, inside the strip the row gives up for it."""
    h = max(6, round(rect.h * FLAG_SHARE))
    w = round(h * 1.5)
    return pygame.Rect(rect.right - p.m.px(FLAG_GAP_U) - w, rect.centery - h // 2, w, h)


def paint_row(p: Painter, rect: pygame.Rect, v: RowView, cols: Columns) -> None:
    """The skin paints the row; a flag, when the row has one, goes at its end. The skin lays its row out in what is left, then
    its background and hairline are carried on under the flag (read back from the row itself, so every skin, including the
    ones declared in JSON, looks right without knowing about flags)."""
    skin = p.skin
    if not v.flag:
        skin.paint_row(p, rect, v, cols)
        return
    f = flag_rect(p, rect)
    strip = rect.right - f.x + p.m.px(FLAG_GAP_U)
    narrow = pygame.Rect(rect.x, rect.y, rect.w - strip, rect.h)
    skin.paint_row(p, narrow, v, cols)
    surface = p.surface
    last = narrow.right - 1
    if rect.right > narrow.right and 0 <= last < surface.get_width() and 0 <= rect.y < surface.get_height():
        background = surface.get_at((last, narrow.y))
        hairline = surface.get_at((last, min(narrow.bottom - 1, surface.get_height() - 1)))
        surface.fill(background, (narrow.right, rect.y, rect.right - narrow.right, rect.h - 1))
        surface.fill(hairline, (narrow.right, rect.bottom - 1, rect.right - narrow.right, 1))
    if v.flag != NO_FLAG:
        surface.blit(flags.flag_surface(v.flag, f.w, f.h) or flags.badge_surface(v.flag, f.w, f.h), f.topleft)


def draw_items(p: Painter, rows: Sequence[RowView], vp: Viewport, view: str, top: int, total_items: int) -> None:
    """`rows` are the visible items only, in order, starting at row `top` (grid: `top` counts grid rows)."""
    skin = p.skin
    lay = skin.layout(p.m, col_heads=view == "list")
    body = lay.body
    if view == "grid":
        x0 = body.x + (body.w - vp.columns * lay.tile) // 2
        for i, v in enumerate(rows):
            skin.paint_tile(p, pygame.Rect(x0 + (i % vp.columns) * lay.tile, body.y + (i // vp.columns) * lay.tile, lay.tile, lay.tile), v)
        total_rows = -(-total_items // max(1, vp.columns))
    else:
        cols = columns_for(p.m)
        for i, v in enumerate(rows):
            paint_row(p, pygame.Rect(body.x, body.y + i * lay.row_h, body.w, lay.row_h), v, cols)
        total_rows = total_items
    skin.paint_scrollbar(p, body, top, vp.rows, total_rows)


# --- panes: the same lists and grids, inside any rectangle -------------------------------------
def columns_for_width(m: Metrics, width_px: int) -> Columns:
    """Which columns a pane of this width shows (by its own width in units, not the window's)."""
    from .panes import WIDE_WINDOW_U
    w = width_px / m.u
    if w >= WIDE_WINDOW_U:
        return Columns(size=True, date=True, kind=True, compact=False)
    if w >= 460:
        return Columns(size=True, date=True, kind=False, compact=False)
    return Columns(size=False, date=False, kind=False, compact=True)


NAME_ONLY = Columns(size=False, date=False, kind=False, compact=False)   # the parent column: just names


def _area(skin: Skin, m: Metrics, rect: pygame.Rect, view: str, cols: Columns) -> tuple[pygame.Rect, pygame.Rect | None, int, int]:
    """(rows area, column-heads area or None, row height, tile size) inside `rect`."""
    lay = skin.layout(m, col_heads=False, compact_rows=cols.compact)
    heads_h = m.px(skin.col_head_u) if skin.col_head_u and view == "list" and (cols.compact is False and (cols.size or cols.date or cols.kind)) else 0
    heads = pygame.Rect(rect.x, rect.y, rect.w, heads_h) if heads_h else None
    return pygame.Rect(rect.x, rect.y + heads_h, rect.w, max(1, rect.h - heads_h)), heads, lay.row_h, lay.tile


def pane_viewport(skin: Skin, m: Metrics, rect: pygame.Rect, view: str, cols: Columns) -> Viewport:
    area, _, row_h, tile = _area(skin, m, rect, view, cols)
    if view == "grid":
        margin = m.px(skin.margin_u)
        return Viewport(rows=max(1, area.h // tile), columns=max(1, (area.w - 2 * margin) // tile))
    return Viewport(rows=max(1, area.h // row_h), columns=1)


def draw_pane_items(p: Painter, rect: pygame.Rect, rows: Sequence[RowView], vp: Viewport, view: str, top: int, total_items: int,
                    cols: Columns) -> None:
    """Draw the visible items of a list or grid inside `rect` (the pane's content area)."""
    skin = p.skin
    area, heads, row_h, tile = _area(skin, p.m, rect, view, cols)
    if heads:
        skin.paint_col_heads(p, heads, cols)
    if view == "grid":
        x0 = area.x + (area.w - vp.columns * tile) // 2
        for i, v in enumerate(rows):
            skin.paint_tile(p, pygame.Rect(x0 + (i % vp.columns) * tile, area.y + (i // vp.columns) * tile, tile, tile), v)
        total_rows = -(-total_items // max(1, vp.columns))
    else:
        for i, v in enumerate(rows):
            paint_row(p, pygame.Rect(area.x, area.y + i * row_h, area.w, row_h), v, cols)
        total_rows = total_items
    skin.paint_scrollbar(p, area, top, vp.rows, total_rows)
