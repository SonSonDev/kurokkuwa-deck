"""Drawing primitives. A Painter binds a surface, the skin in use and the metrics, so skins and widgets draw in units."""
from __future__ import annotations

from functools import lru_cache

import pygame

from .fonts import load_font, render_text, text_width
from .metrics import Metrics
from .skin import Color, Skin


@lru_cache(maxsize=1024)
def _render(font: pygame.font.Font, text: str, color: Color) -> pygame.Surface:
    return render_text(font, text, color)


@lru_cache(maxsize=4096)
def _fit(font: pygame.font.Font, text: str, max_w: int, mode: str) -> str:
    if text_width(font, text) <= max_w:
        return text

    def cut(keep: int) -> str:
        if mode == "end":
            return text[:keep].rstrip() + "…"
        right = min(8, keep // 2)  # keep the end (the extension) readable
        return text[:keep - right].rstrip() + "…" + text[len(text) - right:]

    lo, hi = 0, len(text) - 1
    while lo < hi:  # largest `keep` that still fits
        mid = (lo + hi + 1) // 2
        if text_width(font, cut(mid)) <= max_w:
            lo = mid
        else:
            hi = mid - 1
    return cut(lo)


class Painter:
    def __init__(self, surface: pygame.Surface, skin: Skin, metrics: Metrics):
        self.surface, self.skin, self.m = surface, skin, metrics
        self.rect = surface.get_rect()

    # --- text
    def font(self, role: str, bold: bool | None = None) -> pygame.font.Font:
        style = self.skin.type[role]
        family = self.skin.fonts.get(style.family, style.family)
        return load_font(family, style.bold if bold is None else bold, self.m.px(style.units))

    def line_h(self, role: str) -> int:
        return self.font(role).get_linesize()

    def text_w(self, text: str, role: str, bold: bool | None = None) -> int:
        return text_width(self.font(role, bold), text)

    def fit(self, text: str, role: str, max_w: int, *, bold: bool | None = None, mode: str = "end") -> str:
        return _fit(self.font(role, bold), text, max(0, max_w), mode)

    def wrap(self, text: str, role: str, max_w: int, max_lines: int = 0, *, bold: bool | None = None) -> list[str]:
        """`text` in lines no wider than `max_w`, broken at spaces (a word wider than the line, or text without spaces such as
        Japanese, is cut where it overflows). With `max_lines`, what does not fit ends the last line with an ellipsis."""
        font = self.font(role, bold)
        lines: list[str] = []
        line = ""
        for word in text.split():
            trial = f"{line} {word}" if line else word
            if text_width(font, trial) <= max_w:
                line = trial
                continue
            if line:
                lines.append(line)
                line = ""
            while len(word) > 1 and text_width(font, word) > max_w:
                cut = len(word)
                while cut > 1 and text_width(font, word[:cut]) > max_w:
                    cut -= 1
                lines.append(word[:cut])
                word = word[cut:]
            line = word
        if line:
            lines.append(line)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines - 1] + [_fit(font, " ".join(lines[max_lines - 1:]), max(0, max_w), "end")]
        return lines

    def text(self, text: str, role: str, color: Color, pos, *, anchor: str = "topleft", bold: bool | None = None,
             max_w: int | None = None, mode: str = "end") -> pygame.Rect:
        """Draw text; returns its rectangle. `max_w` shortens it with an ellipsis (`mode`: "end" or "middle")."""
        if max_w is not None:
            text = self.fit(text, role, max_w, bold=bold, mode=mode)
        if not text:
            return pygame.Rect(pos, (0, 0))
        img = _render(self.font(role, bold), text, color)
        rect = img.get_rect()
        setattr(rect, anchor, pos)
        self.surface.blit(img, rect)
        return rect

    # --- shapes (sizes in units unless the name says px)
    def fill(self, rect, color: Color, radius_u: float = 0) -> None:
        rect = pygame.Rect(rect)
        if rect.w > 0 and rect.h > 0:
            pygame.draw.rect(self.surface, color, rect, border_radius=min(self.m.px(radius_u) if radius_u else 0, rect.h // 2, rect.w // 2))

    def border(self, rect, color: Color, width_u: float = 1, radius_u: float = 0) -> None:
        rect = pygame.Rect(rect)
        if rect.w > 0 and rect.h > 0:
            pygame.draw.rect(self.surface, color, rect, width=self.m.px(width_u),
                             border_radius=min(self.m.px(radius_u) if radius_u else 0, rect.h // 2, rect.w // 2))

    def hline(self, x0: int, x1: int, y: int, color: Color, width_u: float = 1) -> None:
        w = self.m.px(width_u)
        pygame.draw.rect(self.surface, color, (x0, y - w // 2 if w > 1 else y, x1 - x0, w))

    def vline(self, x: int, y0: int, y1: int, color: Color, width_u: float = 1) -> None:
        w = self.m.px(width_u)
        pygame.draw.rect(self.surface, color, (x, y0, w, y1 - y0))

    def polyline(self, points, color: Color, width_u: float = 1.5) -> None:
        """Connected segments through `points` (pixels)."""
        if len(points) >= 2:
            pygame.draw.lines(self.surface, color, False, points, self.m.px(width_u))
        elif points:
            pygame.draw.circle(self.surface, color, points[0], self.m.px(width_u))

    def dashed_hline(self, x0: int, x1: int, y: int, color: Color, dash_u: float = 3, width_u: float = 0.8) -> None:
        d, w = self.m.px(dash_u), self.m.px(width_u)
        for x in range(x0, x1, d * 2):
            pygame.draw.rect(self.surface, color, (x, y, min(d, x1 - x), w))

    def veil(self, color: Color, alpha: int = 205) -> None:
        shade = pygame.Surface(self.surface.get_size(), pygame.SRCALPHA)
        shade.fill((*color, alpha))
        self.surface.blit(shade, (0, 0))

    def image(self, img: pygame.Surface, rect, *, fill: bool = False) -> None:
        """Draw a picture centred in `rect`, aspect kept. By default it fits a square of the smaller side (an icon); with
        `fill` it takes the whole rectangle as far as its aspect allows (a cover in a tall room)."""
        from .icons import fitted, scaled
        rect = pygame.Rect(rect)
        s = fitted(img, max(1, rect.w), max(1, rect.h)) if fill else scaled(img, max(1, min(rect.w, rect.h)))
        self.surface.blit(s, s.get_rect(center=rect.center))

    def spinner(self, center, radius: int, color: Color, angle: float) -> None:
        """A rotating arc with a fading tail: the "loading" indicator."""
        import math
        box = pygame.Rect(0, 0, radius * 2, radius * 2)
        box.center = center
        for k in range(12):
            a = math.radians(angle - k * 9)
            fade = tuple(round(color[i] + (self.skin.palette.bg[i] - color[i]) * k / 12) for i in range(3))
            pygame.draw.arc(self.surface, fade, box, a - 0.16, a, max(3, radius // 4))

    def tick(self, center, radius: int, color: Color) -> None:
        """A check mark, drawn (no font glyph needed)."""
        cx, cy, r = center[0], center[1], radius
        pts = [(cx - r * 0.9, cy + r * 0.05), (cx - r * 0.3, cy + r * 0.7), (cx + r * 0.95, cy - r * 0.65)]
        pygame.draw.lines(self.surface, color, False, pts, max(2, r // 2))
