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
FLAG_GAP_U = 6             # units of space on each side of the flag (its height is the skin's `flag_style.share` of the row)


def flag_strip(p: Painter, row_h: int) -> int:
    """The width a list gives up at the right end of every row (and of the column heads) when some row has a flag."""
    h = max(8, round(row_h * p.skin.flag_style.share))
    return round(h * 1.5) + 2 * p.m.px(FLAG_GAP_U)


def flag_rect(p: Painter, rect: pygame.Rect, strip: int | None = None) -> pygame.Rect:
    """Where the flag of a row goes: centred in the strip at the right end of the row."""
    h = max(8, round(rect.h * p.skin.flag_style.share))
    w = round(h * 1.5)
    strip = flag_strip(p, rect.h) if strip is None else strip
    return pygame.Rect(rect.right - strip + (strip - w) // 2, rect.centery - h // 2, w, h)


def _carry_on(surface: pygame.Surface, narrow: pygame.Rect, right: int, *, hairline: bool) -> tuple:
    """Carry what the skin painted at the right edge of `narrow` (the row's background and its hairline, read back from it, so
    every skin looks right, JSON ones included) on to `right`. Returns the background colour."""
    last = narrow.right - 1
    if right <= narrow.right or not (0 <= last < surface.get_width() and 0 <= narrow.y < surface.get_height()):
        return None
    background = surface.get_at((last, narrow.y))
    last_row = min(narrow.bottom - 1, surface.get_height() - 1)
    surface.fill(background, (narrow.right, narrow.y, right - narrow.right, narrow.h - (1 if hairline else 0)))
    if hairline:
        surface.fill(surface.get_at((last, last_row)), (narrow.right, narrow.bottom - 1, right - narrow.right, 1))
    return background


def paint_row(p: Painter, rect: pygame.Rect, v: RowView, cols: Columns, reserve: bool | None = None) -> None:
    """The skin paints the row; a flag, when the row has one, goes at its end. `reserve` (default: when this row has a flag)
    says the list keeps a strip at the right end: the skin lays its row out in what is left, the same width as the column
    heads above it, so the columns stay under their titles. The row's background and hairline go on under the flag."""
    skin = p.skin
    if reserve is None:
        reserve = bool(v.flag)
    if not reserve:
        skin.paint_row(p, rect, v, cols)
        return
    strip = flag_strip(p, rect.h)
    narrow = pygame.Rect(rect.x, rect.y, rect.w - strip, rect.h)
    skin.paint_row(p, narrow, v, cols)
    background = _carry_on(p.surface, narrow, rect.right, hairline=True) or skin.palette.bg
    if v.flag and v.flag != NO_FLAG and rect.right > narrow.right:
        pal, f = skin.palette, flag_rect(p, rect, strip)
        look = (skin.flag_style, tuple(pal.text[:3]), tuple(background[:3]), tuple(pal.line[:3]), v.focused)
        image = flags.styled_flag(v.flag, f.w, f.h, *look) or flags.styled_badge(v.flag, f.w, f.h, *look)
        p.surface.blit(image, f.topleft)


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
        reserve = any(v.flag for v in rows)
        for i, v in enumerate(rows):
            paint_row(p, pygame.Rect(body.x, body.y + i * lay.row_h, body.w, lay.row_h), v, cols, reserve)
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
    reserve = view == "list" and any(v.flag for v in rows)          # some row has a flag: the whole list keeps the strip for it
    if heads:
        if reserve:                                                   # the column heads get the same width as the rows
            strip = flag_strip(p, row_h)
            narrow = pygame.Rect(heads.x, heads.y, heads.w - strip, heads.h)
            skin.paint_col_heads(p, narrow, cols)
            _carry_on(p.surface, narrow, heads.right, hairline=True)
        else:
            skin.paint_col_heads(p, heads, cols)
    if view == "grid":
        x0 = area.x + (area.w - vp.columns * tile) // 2
        for i, v in enumerate(rows):
            skin.paint_tile(p, pygame.Rect(x0 + (i % vp.columns) * tile, area.y + (i // vp.columns) * tile, tile, tile), v)
        total_rows = -(-total_items // max(1, vp.columns))
    else:
        for i, v in enumerate(rows):
            paint_row(p, pygame.Rect(area.x, area.y + i * row_h, area.w, row_h), v, cols, reserve)
        total_rows = total_items
    skin.paint_scrollbar(p, area, top, vp.rows, total_rows)
