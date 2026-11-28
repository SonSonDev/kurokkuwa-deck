"""Drawing helpers: fonts, fitted text, rounded shapes, file icons. All sizes come from Metrics and Theme."""
from __future__ import annotations

import os
from functools import lru_cache

import pygame

from .metrics import Metrics
from .theme import Color, Theme, kind_color, mix

_FONT_DIRS = ("/usr/share/fonts/opentype/cantarell/Cantarell-%s.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf")
_STYLE = ({False: "Regular", True: "Bold"}, {False: "", True: "-Bold"})
ROLE_UNITS = {"small": 12.0, "body": 15.0, "title": 20.0, "big": 30.0}


@lru_cache(maxsize=64)
def _font(bold: bool, px: int) -> pygame.font.Font:
    if not pygame.font.get_init():
        pygame.font.init()
    for pattern, style in zip(_FONT_DIRS, _STYLE):
        path = pattern % style[bold]
        if os.path.exists(path):
            return pygame.font.Font(path, px)
    return pygame.font.Font(None, px)


@lru_cache(maxsize=1024)
def _render(font: pygame.font.Font, text: str, color: Color) -> pygame.Surface:
    return font.render(text, True, color)


@lru_cache(maxsize=4096)
def _fit(font: pygame.font.Font, text: str, max_w: int, mode: str) -> str:
    if font.size(text)[0] <= max_w:
        return text

    def cut(keep: int) -> str:
        if mode == "end":
            return text[:keep].rstrip() + "…"
        right = min(8, keep // 2)  # keep the end (the extension) readable
        return text[:keep - right].rstrip() + "…" + text[len(text) - right:]

    lo, hi = 0, len(text) - 1
    while lo < hi:  # largest `keep` that still fits
        mid = (lo + hi + 1) // 2
        if font.size(cut(mid))[0] <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return cut(lo)


class Painter:
    def __init__(self, surface: pygame.Surface, theme: Theme, metrics: Metrics):
        self.surface, self.theme, self.m = surface, theme, metrics

    def font(self, role: str, bold: bool = False) -> pygame.font.Font:
        return _font(bold, self.m.px(ROLE_UNITS[role]))

    def line_h(self, role: str) -> int:
        return self.font(role).get_linesize()

    def fit(self, text: str, role: str, max_w: int, *, bold: bool = False, mode: str = "end") -> str:
        return _fit(self.font(role, bold), text, max(0, max_w), mode)

    def text(self, text: str, role: str, color: Color, pos, *, anchor: str = "topleft", bold: bool = False,
             max_w: int | None = None, mode: str = "end") -> pygame.Rect:
        if max_w is not None:
            text = self.fit(text, role, max_w, bold=bold, mode=mode)
        if not text:
            return pygame.Rect(pos, (0, 0))
        img = _render(self.font(role, bold), text, color)
        rect = img.get_rect()
        setattr(rect, anchor, pos)
        self.surface.blit(img, rect)
        return rect

    def rrect(self, rect, color: Color, *, radius: float | None = None, border: Color | None = None,
              border_u: float = 1.5) -> None:
        r = self.m.px(self.theme.radius if radius is None else radius)
        rect = pygame.Rect(rect)
        r = min(r, rect.h // 2, rect.w // 2)
        if color is not None:
            pygame.draw.rect(self.surface, color, rect, border_radius=r)
        if border:
            pygame.draw.rect(self.surface, border, rect, width=self.m.px(border_u), border_radius=r)

    def veil(self, alpha: int = 205) -> None:
        shade = pygame.Surface(self.surface.get_size(), pygame.SRCALPHA)
        shade.fill((*self.theme.bg, alpha))
        self.surface.blit(shade, (0, 0))

    def icon(self, rect, kind: str, name: str) -> None:
        """A tile in the colour of the file type: a folder glyph, or the extension."""
        rect = pygame.Rect(rect)
        color = kind_color(self.theme, kind)
        self.rrect(rect, mix(self.theme.bg, color, 0.28 if self.theme.dark else 0.22), radius=self.theme.radius * 0.7)
        if kind == "dir":
            w, h = rect.w * 0.56, rect.h * 0.40
            x, y = rect.centerx - w / 2, rect.centery - h / 2 + rect.h * 0.04
            tab = pygame.Rect(round(x), round(y - h * 0.22), round(w * 0.42), round(h * 0.4))
            pygame.draw.rect(self.surface, color, tab, border_radius=max(1, rect.h // 18))
            pygame.draw.rect(self.surface, color, (round(x), round(y), round(w), round(h)), border_radius=max(1, rect.h // 14))
            return
        ext = os.path.splitext(name)[1].lstrip(".").upper()[:4] or "·"
        role = "small"
        label = ext
        while self.font(role, True).size(label)[0] > rect.w * 0.86 and len(label) > 1:
            label = label[:-1]
        self.text(label, role, color, rect.center, anchor="center", bold=True)

    def check(self, center, radius: int) -> None:
        """The 'selected' badge: an accent disc with a tick."""
        pygame.draw.circle(self.surface, self.theme.accent, center, radius)
        cx, cy, r = center[0], center[1], radius
        pts = [(cx - r * 0.45, cy + r * 0.02), (cx - r * 0.1, cy + r * 0.38), (cx + r * 0.5, cy - r * 0.34)]
        pygame.draw.lines(self.surface, self.theme.on_accent, False, pts, max(2, r // 4))
