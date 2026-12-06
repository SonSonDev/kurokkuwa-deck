"""File icons in the rows and tiles of the built-in skins: size, room, colours, and the marks that sit on an icon.

A row gives the icon the right end of its first column (the column simply grows by `icon_room`, so the heads of the other
columns stay aligned with the rows). The selection mark is a badge on the corner of the icon while something is selected
(`Columns.marking`); a link wears a small arrow. Drawn by the writing the skin names (`icon_style`, see fileicons.py)."""
from __future__ import annotations

import pygame

from ..fileicons import MIN_PX, PIX_PX, IconColors, icon_surface, style_of
from ..painter import Painter
from ..skin import Color, Skin
from ..views import Columns, RowView

GAP_U = 11             # space between an icon and the name, in units
LIST_SCALE = 0.58      # icon size against the height of a row
TILE_SCALE = 0.42      # icon size against the smaller side of a tile


def _fit(skin: Skin, px: int) -> int:
    """`px` made valid for the writing of the skin (whole pixels for phosphor), or 0 when too small for an icon."""
    if style_of(skin) == "pix":
        px = px // PIX_PX * PIX_PX
        return px if px >= PIX_PX else 0
    return px if px >= MIN_PX else 0


def icon_px(skin: Skin, m, compact: bool) -> int:
    """The icon of a list row, 0 when the rows are too low for one."""
    row = m.px(skin.row_u * (1.25 if compact else 1))
    return _fit(skin, max(round(row * LIST_SCALE), MIN_PX if row >= MIN_PX + 4 else 0))   # the smallest icon fits a row of 18


def icon_room(skin: Skin, m, cols: Columns) -> int:
    """The width the first column grows by to hold the icon (0: icons are off or the rows too low)."""
    px = icon_px(skin, m, cols.compact) if cols.icons else 0
    return px + m.px(GAP_U) if px else 0


def icon_colors(skin: Skin, bg: Color | None, fg: Color) -> IconColors:
    """Colours for an icon over `bg` (None: the screen) with text colour `fg`: a focused row in reversed colours reverses it too."""
    pal = skin.palette
    if bg is None:
        return IconColors(pal.text, pal.accent, pal.bg, pal.on_accent)
    inverse = bg == pal.accent
    return IconColors(fg, fg if inverse else pal.accent, bg, bg if inverse else pal.on_accent)


def _badge(p: Painter, skin: Skin, center: tuple[int, int], r: int, selected: bool, c: IconColors) -> None:
    """A ring (not selected) or a filled disc with a tick (selected); sharp-cornered in silkscreen, squares of pixels in phosphor."""
    s, surface = style_of(skin), p.surface
    square = s in ("silk", "pix")
    box = pygame.Rect(0, 0, 2 * r + 2, 2 * r + 2)
    box.center = center
    inner = box.inflate(-2, -2)
    width = max(1, r // 4)
    if square:
        pygame.draw.rect(surface, c.paper, box)                      # a halo of the paper colour keeps it apart from the icon
        pygame.draw.rect(surface, c.accent if selected else c.ink, inner, 0 if selected else width)
    else:
        pygame.draw.circle(surface, c.paper, center, r + 1)
        pygame.draw.circle(surface, c.accent if selected else c.ink, center, r, 0 if selected else width)
    if selected:
        p.tick(center, max(2, r // 2 + 1), c.on_accent if c.accent != c.paper else c.ink)


def _arrow(p: Painter, center: tuple[int, int], r: int, c: IconColors) -> None:
    """The small arrow of a link: on the paper colour, pointing up and right."""
    pygame.draw.circle(p.surface, c.paper, center, r)
    x, y, k = center[0], center[1], max(2, r // 2)
    width = max(1, r // 3)
    pygame.draw.line(p.surface, c.ink, (x - k, y + k), (x + k, y - k), width)
    pygame.draw.lines(p.surface, c.ink, False, [(x - 1, y - k), (x + k, y - k), (x + k, y + 1)], width)


def _draw_icon(skin: Skin, p: Painter, icon_id: str, px: int, center: tuple[int, int], colors: IconColors, dim: bool = False):
    surface = icon_surface(style_of(skin), icon_id, px, colors, dim=dim)
    if surface is None:
        return None
    box = surface.get_rect(center=center)
    p.surface.blit(surface, box)
    return box


def _draw(skin: Skin, p: Painter, v: RowView, px: int, center: tuple[int, int], colors: IconColors, marking: bool) -> None:
    box = _draw_icon(skin, p, v.icon_id, px, center, colors, v.cut or v.hidden)
    if box is None:
        return
    r = max(4, round(box.w * 0.2))
    if v.link:
        _arrow(p, (box.x + r, box.bottom - r), r, colors)
    if marking:
        _badge(p, skin, (box.right - r // 2, box.bottom - r // 2), r, v.selected, colors)


def paint_row_icon(skin: Skin, p: Painter, v: RowView, cols: Columns, first: tuple[int, int], cy: int, bg: Color | None, fg: Color) -> bool:
    """Draw the icon of a list row at the right end of its first column `first` (x, width). False: nothing to draw."""
    px = icon_px(skin, p.m, cols.compact)
    if not (cols.icons and px and v.icon_id):
        return False
    _draw(skin, p, v, px, (first[0] + first[1] - p.m.px(GAP_U) - px // 2, cy), icon_colors(skin, bg, fg), cols.marking)
    return True


def paint_tile_icon(skin: Skin, p: Painter, v: RowView, cell: pygame.Rect, cy: int, bg: Color | None, fg: Color) -> bool:
    """Draw the icon of a tile, centred on (cell.centerx, cy). False: no icon (the skin writes the type as before)."""
    px = _fit(skin, round(min(cell.w, cell.h) * TILE_SCALE))
    if not (px and v.icon_id):
        return False
    _draw(skin, p, v, px, (cell.centerx, cy), icon_colors(skin, bg, fg), False)
    return True


def title_icon(skin: Skin, p: Painter, icon_id: str, inner: pygame.Rect) -> pygame.Rect:
    """Draw the icon before a title (the preview's), no taller than its line so it never touches what is below; returns the room left."""
    line = p.line_h("body")
    px = _fit(skin, line) if icon_id else 0
    if not px:
        return inner
    _draw_icon(skin, p, icon_id, px, (inner.x + px // 2, inner.y + line // 2), icon_colors(skin, None, skin.palette.text))
    shift = px + p.m.px(GAP_U)
    return pygame.Rect(inner.x + shift, inner.y, inner.w - shift, inner.h)
