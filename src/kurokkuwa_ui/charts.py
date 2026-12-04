"""Default drawing of charts and stat tiles, built only on the palette and type roles so every skin gets them.
A skin may override `Skin.paint_chart` / `paint_stat` to differ; these are the shared defaults."""
from __future__ import annotations

import pygame

from .painter import Painter
from .skin import Skin, mix
from .views import ChartView, StatView


def series_colors(skin: Skin) -> tuple:
    p = skin.palette
    return (p.accent, p.text, mix(p.accent, p.danger, 0.6), mix(p.dim, p.accent, 0.5), p.danger)


def draw_chart(p: Painter, skin: Skin, rect: pygame.Rect, v: ChartView) -> None:
    pal, m = skin.palette, p.m
    pad = m.px(skin.margin_u)
    colors = series_colors(skin)
    p.text(v.title, "title", pal.text, (rect.x + pad, rect.y + pad // 3), max_w=rect.w // 2)
    # legend, right-aligned on the title line
    x = rect.right - pad
    for s in reversed(v.series):
        label = f"{s.label}" + (f" ({s.unit})" if s.unit else "")
        box = p.text(label, "small", pal.dim, (x, rect.y + pad // 3 + p.line_h("title") // 2), anchor="midright")
        p.fill(pygame.Rect(box.left - m.px(12), box.centery - m.px(2), m.px(9), m.px(4)), colors[s.slot % len(colors)], 1)
        x = box.left - m.px(18)
    top = rect.y + pad // 3 + p.line_h("title") + pad // 2
    label_w = max((p.text_w(t, "label") for _, t in v.y_ticks), default=0)
    plot = pygame.Rect(rect.x + pad + label_w + m.px(6), top, rect.w - 2 * pad - label_w - m.px(6),
                       rect.bottom - top - p.line_h("label") - pad // 2)
    if plot.w < 10 or plot.h < 10:
        return
    x0, x1 = v.x_range
    y0, y1 = v.y_range
    sx = lambda x: plot.x + (x - x0) / (x1 - x0 or 1) * plot.w
    sy = lambda y: plot.bottom - (y - y0) / (y1 - y0 or 1) * plot.h
    p.fill(plot, pal.surface)
    for y, text in v.y_ticks:
        py = round(sy(y))
        if plot.top <= py <= plot.bottom:
            p.hline(plot.left, plot.right, py, pal.line, 0.6)
            p.text(text, "label", pal.dim, (plot.left - m.px(6), py), anchor="midright")
    for x, text in v.x_ticks:
        px = round(sx(x))
        if plot.left <= px <= plot.right:
            p.vline(px, plot.top, plot.bottom, pal.line, 0.6)
            p.text(text, "label", pal.dim, (px, plot.bottom + m.px(3)), anchor="midtop")
    p.border(plot, pal.line, 1)
    clip = p.surface.get_clip()
    p.surface.set_clip(plot)
    for y, text in v.references:
        py = round(sy(y))
        p.dashed_hline(plot.left, plot.right, py, pal.danger, 4, 0.8)
        p.text(text, "label", pal.danger, (plot.right - m.px(4), py - m.px(2)), anchor="bottomright")
    taken = -10 ** 9   # left edge of the last label: a label that would overlap it is left out (the line stays)
    for x, text in sorted(v.markers, key=lambda mk: -mk[0]):
        px = round(sx(x))
        p.vline(px, plot.top, plot.bottom, pal.danger, 1.2)
        if px - m.px(4) <= taken - m.px(6) or taken < -10 ** 8:
            box = p.text(text, "label", pal.danger, (px - m.px(4), plot.bottom - m.px(3)), anchor="bottomright", bold=True)
            taken = box.left
    for s in v.series:
        pts = [(sx(x), max(plot.top - 2, min(plot.bottom + 2, sy(y)))) for x, y in s.points]
        p.polyline(pts, colors[s.slot % len(colors)], 1.6)
    p.surface.set_clip(clip)
    if not any(s.points for s in v.series):
        skin.paint_message(p, plot, v.empty_text, "")
        return
    if v.cursor_x is not None and x0 <= v.cursor_x <= x1:
        cx = round(sx(v.cursor_x))
        p.vline(cx, plot.top, plot.bottom, pal.accent, 1)
        if v.readout:
            w = max(p.text_w(t, "small") for t in v.readout) + m.px(12)
            h = len(v.readout) * p.line_h("small") + m.px(8)
            bx = cx + m.px(8) if cx + m.px(8) + w < plot.right else cx - m.px(8) - w
            box = pygame.Rect(bx, plot.top + m.px(4), w, h)
            p.fill(box, pal.surface_alt, 3)
            p.border(box, pal.line, 1, 3)
            for i, t in enumerate(v.readout):
                p.text(t, "small", pal.text, (box.x + m.px(6), box.y + m.px(4) + i * p.line_h("small")))


def draw_stat(p: Painter, skin: Skin, rect: pygame.Rect, v: StatView) -> None:
    pal, m = skin.palette, p.m
    pad = m.px(8)
    inner = rect.inflate(-m.px(6), -m.px(6))
    bg, fg = skin.focus_colors() if v.focused else (pal.surface, pal.text)
    p.fill(inner, bg, 4)
    p.border(inner, pal.accent if v.focused else pal.line, 1.5 if v.focused else 1, 4)
    sub = fg if v.focused else pal.dim
    value_color = fg if v.focused else {"warn": mix(pal.accent, pal.danger, 0.5), "alert": pal.danger}.get(v.level, pal.text)
    p.text(v.label, "label", sub, (inner.x + pad, inner.y + pad // 2), max_w=inner.w - 2 * pad)
    value = p.text(v.value, "display", value_color, (inner.x + pad, inner.centery), anchor="midleft", max_w=inner.w - 2 * pad)
    if v.unit:
        p.text(v.unit, "small", sub, (min(value.right + m.px(4), inner.right - pad), value.bottom - m.px(4)), anchor="bottomleft")
    if v.sub:
        p.text(v.sub, "small", sub, (inner.x + pad, inner.bottom - pad // 2), anchor="bottomleft", max_w=inner.w - 2 * pad)
