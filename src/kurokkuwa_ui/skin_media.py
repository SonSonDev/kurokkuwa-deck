"""Drawing hooks of the media screens, shared by every skin: the picture wall (gallery) and the shelf of covers (comics).

A mixin of `Skin` (kept apart so `skin.py` stays short). Every hook has a working default built from the skin's palette,
type and units, so a new skin gets them for free; a skin may override any of them. Plain view data in, pixels out."""
from __future__ import annotations

import colorsys
import math
from typing import TYPE_CHECKING

import pygame

if TYPE_CHECKING:
    from .painter import Painter  # noqa: F401  (used in string annotations)


def _lum(c) -> float:
    def lin(v: int) -> float:
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def _ratio(a, b) -> float:
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


class MediaHooks:
    # --- gallery: the picture wall
    gallery_tile_u = {"small": 38, "medium": 54, "large": 80}

    def gallery_header_h(self, m: Metrics) -> int:
        return m.px(self.row_u * 0.7)

    def paint_gallery_header(self, p: "Painter", rect: pygame.Rect, title: str, count: int) -> None:
        pal, pad = self.palette, p.m.px(self.margin_u)
        r = p.text(str(count), "small", pal.dim, (rect.right - pad, rect.centery), anchor="midright")
        p.text(title, "label", pal.accent, (rect.x + pad, rect.centery), anchor="midleft", max_w=max(1, rect.w - 3 * pad - r.w), mode="middle")
        p.hline(rect.x + pad, rect.right - pad, rect.bottom - 1, pal.line)

    def paint_gallery_tile(self, p: "Painter", rect: pygame.Rect, image: "pygame.Surface | None", *, whole: bool, focused: bool,
                           selected: bool, favourite: bool, failed: bool) -> None:
        """One thumbnail: the picture (cropped to fill, or whole), a frame when focused, marks for selection and favourite."""
        pal, m = self.palette, p.m
        gap = m.px(2)
        cell = rect.inflate(-gap, -gap)
        p.fill(cell, pal.surface_alt if image is None else pal.surface)
        if image is not None:
            iw, ih = image.get_size()
            if whole:
                scale = min(cell.w / iw, cell.h / ih)
                size = (max(1, round(iw * scale)), max(1, round(ih * scale)))
                dest = pygame.Rect((0, 0), size)
                dest.center = cell.center
                p.surface.blit(pygame.transform.smoothscale(image, size), dest)
            else:
                scale = max(cell.w / iw, cell.h / ih)
                src = pygame.Rect(0, 0, min(iw, round(cell.w / scale)), min(ih, round(cell.h / scale)))
                src.center = (iw // 2, ih // 2)
                piece = image.subsurface(src.clip(image.get_rect()))
                p.surface.blit(pygame.transform.smoothscale(piece, cell.size), cell)
        elif failed:
            p.text("?", "title", pal.dim, cell.center, anchor="center")
        if selected:
            p.fill(pygame.Rect(cell.x, cell.y, cell.w, m.px(2)), pal.accent)
            badge = pygame.Rect(cell.right - m.px(14), cell.y + m.px(3), m.px(11), m.px(11))
            p.fill(badge, pal.accent, 2)
            p.text("✓", "small", pal.on_accent, badge.center, anchor="center")
        if favourite:
            p.text("★", "small", pal.accent, (cell.x + m.px(4), cell.bottom - m.px(3)), anchor="bottomleft")
        if focused:
            p.border(cell, pal.accent, 3)

    def paint_gallery_number(self, p: "Painter", rect: pygame.Rect, text: str, *, current: bool) -> None:
        """The number of a thumbnail, on its lower edge; `current` marks the page being read."""
        pal, m = self.palette, p.m
        box = pygame.Rect(0, 0, p.text_w(text, "small") + m.px(8), p.line_h("small") + m.px(2))
        box.midbottom = (rect.centerx, rect.bottom - m.px(3))
        p.fill(box, pal.accent if current else pal.surface_alt, 2)
        p.text(text, "small", pal.on_accent if current else pal.text, box.center, anchor="center")

    def paint_gallery_rail(self, p: "Painter", rect: pygame.Rect, titles: list[str], current: int) -> None:
        """A narrow column of section names down the side (wide screens): where am I, and what else is there."""
        pal, m = self.palette, p.m
        p.vline(rect.x, rect.y, rect.bottom, pal.line)
        line_h = p.line_h("small") + m.px(3)
        room = max(1, rect.h // line_h)
        start = min(max(0, current - room // 2), max(0, len(titles) - room))
        for i, t in enumerate(titles[start:start + room]):
            y = rect.y + i * line_h
            on = start + i == current
            p.text(t, "small", pal.accent if on else pal.dim, (rect.x + m.px(6), y), bold=on, max_w=rect.w - m.px(10), mode="middle")

    # --- tags: the colour of a namespace is one of eight palette slots, painted here so every skin keeps its look and its contrast
    tag_slots = 8
    tag_colours_mono = False          # a single-colour skin (a terminal) tells the slots apart by brightness, not by hue

    def tag_colour(self, slot: "int | None"):
        """The colour of a palette slot (None: a tag without namespace, which has none). Readable on the skin's background."""
        pal = self.palette
        if slot is None:
            return pal.dim
        slot %= self.tag_slots
        if self.tag_colours_mono:
            return tuple(round(pal.bg[i] + (pal.accent[i] - pal.bg[i]) * (0.55 + 0.45 * slot / (self.tag_slots - 1))) for i in range(3))
        dark = sum(pal.bg) < 384
        lightness = 0.7 if dark else 0.34
        while True:
            r, g, b = colorsys.hls_to_rgb((0.02 + slot / self.tag_slots) % 1.0, lightness, 0.62)
            colour = (round(r * 255), round(g * 255), round(b * 255))
            if _ratio(colour, pal.bg) >= 3.0 or not 0.12 < lightness < 0.92:
                return colour
            lightness += 0.05 if dark else -0.05

    # --- shelf: covers with a caption (the Comics library)
    shelf_tile_u = {"small": 58, "medium": 84, "large": 120}   # width of a cover, in units; the height follows from COVER_RATIO
    COVER_RATIO = 1.5                                        # a comic cover is about two thirds as wide as it is high

    def shelf_cell(self, m, size: str) -> tuple[int, int]:
        """(width, height) in pixels of one shelf cell: the cover and the two caption lines under it."""
        w = m.px(self.shelf_tile_u[size])
        return w, round(w * self.COVER_RATIO) + 2 * (m.px(self.row_u * 0.42)) + m.px(4)

    @staticmethod
    def _tick(p: "Painter", box: pygame.Rect, color) -> None:
        """A tick mark drawn with lines: no font is sure to have one."""
        pygame.draw.lines(p.surface, color, False, [(box.x, box.centery), (box.x + box.w * 0.4, box.bottom - 1), (box.right, box.y + 1)],
                          max(2, box.w // 5))

    def paint_shelf_tile(self, p: "Painter", rect: pygame.Rect, cover: "pygame.Surface | None", *, title: str, subtitle: str,
                         progress: float, status: str, focused: bool, selected: bool, favourite: bool = False, failed: bool = False) -> None:
        """A cover with its caption. `status` is "new" (never opened: nothing drawn), "reading" (a bar), "finished" (a tick) or ""."""
        pal, m = self.palette, p.m
        gap = m.px(3)
        cell = rect.inflate(-gap, -gap)
        caption_h = 2 * p.line_h("small") + m.px(4)
        art = pygame.Rect(cell.x, cell.y, cell.w, max(1, cell.h - caption_h))
        p.fill(art, pal.surface_alt if cover is None else pal.surface)
        if cover is not None:
            iw, ih = cover.get_size()
            scale = min(art.w / iw, art.h / ih)
            size = (max(1, round(iw * scale)), max(1, round(ih * scale)))
            dest = pygame.Rect((0, 0), size)
            dest.center = art.center
            p.surface.blit(pygame.transform.smoothscale(cover, size), dest)
        elif failed:
            p.text("?", "title", pal.dim, art.center, anchor="center")
        if progress > 0 and status != "finished":
            bar = pygame.Rect(art.x, art.bottom - m.px(4), art.w, m.px(4))
            p.fill(bar, pal.line)
            p.fill(pygame.Rect(bar.x, bar.y, round(bar.w * min(progress, 1.0)), bar.h), pal.accent)
        if status == "finished":
            self._tick(p, pygame.Rect(art.right - m.px(16), art.y + m.px(4), m.px(12), m.px(12)), pal.accent)
        if selected:
            p.fill(pygame.Rect(art.x, art.y, art.w, m.px(2)), pal.accent)
            badge = pygame.Rect(art.right - m.px(18), art.y + m.px(4), m.px(14), m.px(14))
            p.fill(badge, pal.accent, 2)
            self._tick(p, badge.inflate(-m.px(4), -m.px(4)), pal.on_accent)
        if favourite:                                          # drawn, not typed: no font is sure to have the star
            cx, cy, r = art.x + m.px(10), art.bottom - m.px(14), m.px(7)
            points = [(cx + (r if k % 2 == 0 else r * 0.45) * math.sin(k * math.pi / 5),
                       cy - (r if k % 2 == 0 else r * 0.45) * math.cos(k * math.pi / 5)) for k in range(10)]
            pygame.draw.polygon(p.surface, pal.bg, [(x, y) for x, y in points], 0)
            pygame.draw.polygon(p.surface, pal.accent, [(cx + (x - cx) * 0.8, cy + (y - cy) * 0.8) for x, y in points], 0)
        y = art.bottom + m.px(2)
        p.text(title, "small", pal.text, (cell.x + m.px(2), y), max_w=cell.w - m.px(4), mode="middle", bold=focused)
        p.text(subtitle, "small", pal.dim, (cell.x + m.px(2), y + p.line_h("small")), max_w=cell.w - m.px(4), mode="middle")
        if focused:
            p.border(cell, pal.accent, 3)
