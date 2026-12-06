"""Draws the icon of a file or folder in the writing of the current skin (see docs/ICONS.md, drawings in iconshapes.py).

Three writings: `silk` (hairline technical drawing with an engraved band), `pix` (whole pixels, no smoothing) and `solid`
(filled pictograms with the symbol cut out in the paper colour). A skin names its writing with `icon_style` (`solid` when it
says nothing). Colours come from the skin's palette, or are given for a state (the focused row is drawn in reversed colours).

`icon_surface` returns a cached surface that must not be modified, or None when `px` is too small for an icon (under 14, or
under 16 for the pixel writing).
A `pix` icon is a whole multiple of 16 pixels: the caller centres it. Never raises on an unknown id (it draws `unknown`)."""
from __future__ import annotations

import io
from dataclasses import dataclass
from functools import lru_cache

import pygame

from . import iconshapes as shapes
from .fonts import load_font

MIN_PX = 14                  # smaller than this an icon is only a smudge: nothing is drawn
PIX_PX = 16                  # a pixel icon is 16 pixels at the least
LABEL_PX = 28                # smaller than this the engraved band stays empty (the letters would be unreadable)
DIM = 0.45                   # opacity of an icon that is cut, hidden or out of reach
STYLES = ("silk", "pix", "solid")
_GLYPH_FONT = {"silk": "space-mono", "pix": "plex-mono", "solid": "plex-sans"}
Color = tuple[int, int, int]


@dataclass(frozen=True)
class IconColors:
    ink: Color                  # the lines (or the filled shape)
    accent: Color               # the band, the tab of a folder, the folders of `solid`
    paper: Color                # what the icon sits on (the symbol cut out of a solid shape)
    on_accent: Color            # the letters on the accent


def colors_of(palette, *, ink: Color | None = None, accent: Color | None = None, paper: Color | None = None) -> IconColors:
    """The colours of a skin's palette; give some to draw for a state (the focused row)."""
    return IconColors(ink or palette.text, accent or palette.accent, paper or palette.bg, palette.on_accent)


def style_of(skin) -> str:
    return getattr(skin, "icon_style", "solid")


def _hex(c: Color) -> str:
    return "#%02x%02x%02x" % tuple(c[:3])


def _svg(px: int, body: str) -> pygame.Surface:
    data = f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" viewBox="0 0 48 48">{body}</svg>'
    image = pygame.image.load(io.BytesIO(data.encode()), "icon.svg")
    return image.convert_alpha() if pygame.display.get_surface() else image


def _path(d: str, extra: str = "") -> str:
    return f'<path d="{d}" {extra}/>' if d else ""


def _text(surface: pygame.Surface, text: str, style: str, size: float, center: tuple[float, float], color: Color, bold: bool = True) -> None:
    font = load_font(_GLYPH_FONT[style], bold, max(6, round(size)))
    image = font.render(text, True, color)
    surface.blit(image, image.get_rect(center=(round(center[0]), round(center[1]))))


# --- silkscreen: hairlines, sharp corners, registration marks, an accent band that engraves the type
def _silk(icon_id: str, px: int, c: IconColors) -> pygame.Surface:
    ink, accent = _hex(c.ink), _hex(c.accent)
    k = px / 48
    marks = f'<path d="M1 6V1h5M42 1h5v5M47 42v5h-5M6 47H1v-5" stroke="{ink}" stroke-width="1" opacity=".55" fill="none"/>'
    edge = f'fill="none" stroke="{ink}" stroke-width="1.5" stroke-linejoin="miter" stroke-linecap="butt"'
    glyph = None
    if icon_id in shapes.PLACES:
        body = _path(shapes.PLACES[icon_id])
    elif icon_id == "open":
        body = _path(shapes.OPEN_FOLDER)
    elif icon_id in shapes.FOLDER_SYMBOLS:
        x, y, w, h = shapes.TAB
        body = (_path(shapes.FOLDER, 'stroke-dasharray="2 2"' if icon_id == "hidden" else "") + _path(shapes.FOLDER_SYMBOLS[icon_id])
                + f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{accent}" stroke="none"/>')
    else:
        icon_id = icon_id if icon_id in shapes.SYMBOLS else "unknown"
        x, y, w, h = shapes.BAND
        symbol = f'<g transform="translate(4.8 -3.2) scale(.8)">{_path(shapes.SYMBOLS[icon_id])}</g>'
        body = _path(shapes.PAGE) + _path(shapes.FOLD) + symbol + f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{accent}" stroke="none"/>'
        glyph = shapes.GLYPHS.get(icon_id)
    surface = _svg(px, marks + f"<g {edge}>{body}</g>")
    if icon_id in shapes.CODES and px >= LABEL_PX:
        _text(surface, shapes.CODES[icon_id], "silk", 6.6 * k, (24.5 * k, 39.4 * k), c.on_accent)
    if glyph:
        _text(surface, glyph[0], "silk", glyph[1] * k * 1.05, (24.5 * k, 26 * k), c.ink)
    return surface


# --- solid: filled pictograms, the symbol is a cut-out in the paper colour
def _solid(icon_id: str, px: int, c: IconColors) -> pygame.Surface:
    ink, accent, paper = _hex(c.ink), _hex(c.accent), _hex(c.paper)
    cut = f'fill="none" stroke="{paper}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"'
    glyph = None
    if icon_id == "open":
        shape = f'fill="{accent}" stroke="{accent}" stroke-width="2" stroke-linejoin="round"'
        body = f'<path d="M5 12h14l4 4h18v7H11L5 41z" {shape}/><path d="M11 23h37l-6 18H5z" {shape} opacity=".85"/>'
    elif icon_id in shapes.PLACES:
        body = _path(shapes.PLACES[icon_id], f'fill="none" stroke="{ink}" stroke-width="3.4" stroke-linejoin="round" stroke-linecap="round"')
    elif icon_id in shapes.FOLDER_SYMBOLS:
        body = (_path(shapes.FOLDER, f'fill="{accent}" stroke="{accent}" stroke-width="2.4" stroke-linejoin="round"')
                + _path(shapes.FOLDER_SYMBOLS[icon_id], cut)
                + (f'<path d="M9 33h30" stroke="{paper}" stroke-width="3" stroke-dasharray="3 4" fill="none"/>' if icon_id == "hidden" else ""))
    else:
        icon_id = icon_id if icon_id in shapes.SYMBOLS else "unknown"
        glyph = shapes.GLYPHS.get(icon_id) or (("PDF", 9) if icon_id == "pdf" else None)
        symbol = "" if glyph else _path(shapes.SYMBOLS[icon_id], cut)
        body = (_path(shapes.PAGE, f'fill="{ink}" stroke="{ink}" stroke-width="2.4" stroke-linejoin="round"')
                + _path("M30 5v8h8z", f'fill="{paper}" opacity=".35"') + symbol)
    surface = _svg(px, body)
    if glyph:
        _text(surface, glyph[0], "solid", glyph[1] * px / 48 * 1.05, (24 * px / 48, 31.5 * px / 48), c.paper)
    return surface


# --- phosphor: whole pixels
def _bits(canvas: pygame.Surface, rows: list[str], ox: int, oy: int, color: Color, skip=None) -> None:
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "#" and not (skip and skip(x, y)):
                canvas.set_at((ox + x, oy + y), color)


def _page_bits(canvas: pygame.Surface, color: Color) -> None:
    pixels = {(x, y) for y in range(16) for x in range(14) if (y == 0 and x <= 9) or x == 0 or y == 15 or (x == 13 and y >= 4)}
    pixels |= {(10, 1), (11, 2), (12, 3), (13, 4), (9, 1), (9, 2), (9, 3), (9, 4), (10, 4), (11, 4), (12, 4)}
    for x, y in pixels:
        canvas.set_at((x + 1, y), color)


def _pix(icon_id: str, px: int, c: IconColors) -> pygame.Surface:
    scale = max(1, px // 16)
    canvas = pygame.Surface((16, 16), pygame.SRCALPHA)
    glyph = None
    if icon_id in shapes.PLACE_BITS:
        offset = {"trash": (4, 4), "disk": (0, 5), "net": (2, 3)}[icon_id]
        _bits(canvas, shapes.PLACE_BITS[icon_id], *offset, c.ink)
    elif icon_id == "open":
        _bits(canvas, shapes.OPEN_FOLDER_BITS, 0, 2, c.ink)
    elif icon_id in shapes.FOLDER_SYMBOLS:
        _bits(canvas, shapes.FOLDER_BITS, 0, 2, c.ink, (lambda x, y: (x + y) % 2) if icon_id == "hidden" else None)
        _bits(canvas, shapes.MINI_BITS.get(icon_id, []), 5, 6, c.ink)
    else:
        icon_id = icon_id if icon_id in shapes.SYMBOLS else "unknown"
        _page_bits(canvas, c.ink)
        glyph = shapes.GLYPHS.get(icon_id) or (("PDF", 9) if icon_id == "pdf" else None)
        if not glyph or scale < 2:                       # written from 32 pixels, drawn below that
            _bits(canvas, shapes.SYMBOL_BITS.get(icon_id, []), 4, 6, c.ink)
    surface = pygame.transform.scale(canvas, (16 * scale, 16 * scale)) if scale > 1 else canvas
    if glyph and scale >= 2:
        _text(surface, glyph[0], "pix", 4.1 * scale, (8 * scale, 11.4 * scale), c.ink)
    return surface


_DRAW = {"silk": _silk, "solid": _solid, "pix": _pix}


@lru_cache(maxsize=1024)
def _cached(style: str, icon_id: str, px: int, colors: IconColors, dim: bool) -> pygame.Surface:
    surface = _DRAW[style](icon_id, px, colors)
    if dim:
        surface = surface.copy()
        surface.fill((255, 255, 255, round(255 * DIM)), special_flags=pygame.BLEND_RGBA_MULT)
    return surface


def icon_surface(style: str, icon_id: str, px: int, colors: IconColors, dim: bool = False) -> pygame.Surface | None:
    """The icon `icon_id` in writing `style`, about `px` pixels wide (a `pix` icon: the largest multiple of 16 that fits)."""
    if px < MIN_PX or (style == "pix" and px < PIX_PX):
        return None
    return _cached(style if style in _DRAW else "solid", icon_id, px, colors, dim)


def skin_icon(skin, icon_id: str, px: int, *, ink: Color | None = None, accent: Color | None = None, paper: Color | None = None,
              dim: bool = False) -> pygame.Surface | None:
    """The icon in the writing and colours of `skin` (its palette), for a state if `ink`, `accent` or `paper` are given."""
    return icon_surface(style_of(skin), icon_id, px, colors_of(skin.palette, ink=ink, accent=accent, paper=paper), dim)


def clear_cache() -> None:
    _cached.cache_clear()
