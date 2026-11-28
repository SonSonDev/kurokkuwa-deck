"""Lay out and draw a list or a grid of items through the skin. Screens pass view models, never pixels."""
from __future__ import annotations

from collections.abc import Sequence

import pygame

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
            skin.paint_row(p, pygame.Rect(body.x, body.y + i * lay.row_h, body.w, lay.row_h), v, cols)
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
            skin.paint_row(p, pygame.Rect(area.x, area.y + i * row_h, area.w, row_h), v, cols)
        total_rows = total_items
    skin.paint_scrollbar(p, area, top, vp.rows, total_rows)
