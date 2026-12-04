"""The bar of sections under the header: its height and drawing. Part of every skin (see kurokkuwa_ui.skin), built on the
palette and the type roles only; a skin overrides these to differ."""
from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from .metrics import Metrics

if TYPE_CHECKING:
    from .painter import Painter  # noqa: F401  (used in string annotations)


class TabHooks:
    def tabs_h(self, m: Metrics) -> int:
        return m.px(self.row_u * 0.8)

    def paint_tabs(self, p: "Painter", rect: pygame.Rect, labels: tuple[str, ...], current: int) -> None:
        """Section names side by side, the current one underlined; they share the width equally when they do not all fit."""
        pal, m = self.palette, p.m
        pad = m.px(self.margin_u)
        widths = [p.text_w(label, "cell", bold=True) + 2 * pad for label in labels]
        if sum(widths) > rect.w:
            widths = [rect.w // max(1, len(labels))] * len(labels)
        x = rect.x
        for i, (label, w) in enumerate(zip(labels, widths)):
            on = i == current
            p.text(label, "cell", pal.text if on else pal.dim, (x + w // 2, rect.centery), anchor="center", bold=on, max_w=w - pad)
            if on:
                p.fill(pygame.Rect(x + pad // 2, rect.bottom - m.px(3), w - pad, m.px(3)), pal.accent)
            x += w
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.line)
