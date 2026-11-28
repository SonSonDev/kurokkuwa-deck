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
