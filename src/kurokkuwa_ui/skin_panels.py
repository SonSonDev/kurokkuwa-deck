"""Where the layers over a screen sit, and their frame: the drawer of the menus (at one side, the screen stays visible
beside it), the compact dialogs and the centred panel. The settings take the whole window (see settings_layer). Part of every
skin (see kurokkuwa_ui.skin), built on the palette and the type roles only; a skin overrides these to differ."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from .metrics import Metrics

if TYPE_CHECKING:
    from .painter import Painter  # noqa: F401  (used in string annotations)

DRAWER_SHARE, DRAWER_MIN_U = 0.38, 220      # of the window's width, and never narrower than this where the window allows
DRAWER_NARROW_SHARE = 0.82                  # a narrow window (turned view): most of it, a strip of the screen still shows


class PanelHooks:
    menu_side = "right"                     # where the drawer is; the app sets it from the settings

    def drawer_rect(self, m: Metrics) -> pygame.Rect:
        narrow = m.width < m.px(2 * DRAWER_MIN_U)
        w = round(m.width * DRAWER_NARROW_SHARE) if narrow else max(m.px(DRAWER_MIN_U), round(m.width * DRAWER_SHARE))
        return pygame.Rect(m.width - w if self.menu_side == "right" else 0, 0, w, m.height)

    def panel_rect(self, m: Metrics) -> pygame.Rect:
        margin = m.px(self.margin_u)
        w = m.width - 2 * margin if m.size_class == "compact" else min(m.px(380), round(m.width * 0.9))
        return pygame.Rect((m.width - w) // 2, margin, w, m.height - 2 * margin)

    def paint_panel(self, p: "Painter", rect: pygame.Rect, title: str) -> pygame.Rect:
        """Draw the panel; return the rectangle left for content."""
        pal, pad = self.palette, p.m.px(self.margin_u)
        p.fill(rect, pal.surface)
        p.border(rect, pal.line, 1.5)
        p.text(title, "title", pal.text, (rect.x + pad, rect.y + pad // 2), max_w=rect.w - 2 * pad)
        head = pad // 2 + p.line_h("title") + pad // 2
        p.hline(rect.x, rect.right, rect.y + head, pal.line, 1)
        return pygame.Rect(rect.x + pad // 2, rect.y + head + pad // 3, rect.w - pad, rect.h - head - pad // 2)

    def dialog_rect(self, m: Metrics, rows: int, extra_u: float = 0.0) -> pygame.Rect:
        """A compact centred panel for dialogs: title, `rows` rows and a few lines of text (`extra_u` more units)."""
        full = self.panel_rect(m)
        pad = m.px(self.margin_u)
        head = pad // 2 + m.px(self.type["title"].units * 1.4) + pad // 2
        h = min(full.h, head + pad + rows * m.px(self.layer_row_u) + m.px(extra_u))
        return pygame.Rect(full.x, (m.height - h) // 2, full.w, h)

    def paint_secret(self, p: "Painter", rect: pygame.Rect, count: int) -> None:
        """What has been typed of a code: one mark per key, never the key itself; the marks shrink to stay in the line."""
        pal, pad = self.palette, p.m.px(self.margin_u)
        if not count:
            p.hline(rect.x + pad, rect.x + pad + p.m.px(24), rect.centery, pal.dim, 1)
            return
        step = max(2, min(p.m.px(14), (rect.w - 2 * pad) // count))
        side = max(1, step * 2 // 3)
        for i in range(count):
            p.fill(pygame.Rect(rect.x + pad + i * step, rect.centery - side // 2, side, side), pal.accent)
