"""Lay out and draw the home screen (the launcher's grid of applications) through the skin."""
from __future__ import annotations

from collections.abc import Sequence

import pygame

from .metrics import Metrics, Viewport
from .painter import Painter
from .skin import Skin
from .views import AppView, FooterView, HomeHeaderView


def home_viewport(skin: Skin, m: Metrics) -> Viewport:
    """Visible rows and columns of the grid: the application needs them to move by pages and keep the cursor visible."""
    lay = skin.home_layout(m)
    return Viewport(rows=lay.rows, columns=lay.cols)


def draw_home(p: Painter, header: HomeHeaderView, views: Sequence[AppView], top_row: int, total_apps: int,
              footer: FooterView) -> None:
    """`views` are the visible apps only, in order, starting at grid row `top_row`."""
    skin, m = p.skin, p.m
    lay = skin.home_layout(m)
    foot_h = m.px(skin.footer_u)
    skin.paint_background(p)
    skin.paint_home_header(p, pygame.Rect(0, 0, m.width, m.height - foot_h), header)
    for i, v in enumerate(views):
        row, col = divmod(i, lay.cols)
        skin.paint_app(p, pygame.Rect(*lay.cell(row, col)), v)
    skin.paint_scrollbar(p, pygame.Rect(lay.x, lay.y, lay.cell_w * lay.cols, lay.cell_h * lay.rows), top_row, lay.rows,
                         -(-total_apps // lay.cols))
    skin.paint_footer(p, pygame.Rect(0, m.height - foot_h, m.width, foot_h), footer)
