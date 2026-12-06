"""Silkscreen: black matte, hairlines, numbers as engraved on a case, one vivid accent, a filled bar for the focus."""
from __future__ import annotations

import pygame

from kurokkuwa_core.i18n import N_, tr

from ..flags import FlagStyle
from ..painter import Painter
from ..skin import Palette, Skin, TypeStyle, mix, register
from ..views import AppView, Columns, FooterView, HeaderView, HomeHeaderView, RowView
from ._icons import icon_room, paint_row_icon, paint_tile_icon
from ._kit import data_columns, draw_crumbs, monogram, split_columns


def _pal(accent: str) -> Palette:
    return Palette.from_hex(bg="#0E0E0F", surface="#151516", surface_alt="#1B1B1D", text="#ECEAE4", dim="#A39F96",
                            accent=accent, on_accent="#0E0E0F", line="#2A2A2C", danger="#FF6B6B")


@register
class Silkscreen(Skin):
    # printed look: near-true colours, a defined edge, calmer when the row is not selected
    flag_style = FlagStyle(share=0.34, saturation=0.9, tint=0.0, radius=1, fade=0.25, edge=0.7)
    key = "silkscreen"
    icon_style = "silk"                           # file icons: hairlines and an engraved band (docs/ICONS.md)
    label = "Silkscreen"
    variants = {"orange": _pal("#FF5A1F"), "mint": _pal("#2EE6A8"), "blue": _pal("#4DA3FF"), "yellow": _pal("#F5D90A")}
    default_variant = "orange"
    variant_labels = {"orange": N_("orange"), "mint": N_("mint"), "blue": N_("blue"), "yellow": N_("yellow")}
    fonts = {"ui": "space-grotesk", "mono": "space-mono", "display": "space-grotesk"}
    type = {"small": TypeStyle("mono", 10.5), "label": TypeStyle("mono", 9.6), "body": TypeStyle("ui", 15.8),
            "cell": TypeStyle("mono", 12), "title": TypeStyle("ui", 17, True), "display": TypeStyle("ui", 20.6),
            "clock": TypeStyle("mono", 24), "heading": TypeStyle("ui", 26)}
    header_u, col_head_u, footer_u, row_u = 87.0, 21.0, 28.0, 31.5
    margin_u, tile_u, layer_row_u = 19.5, 104.0, 28.0
    home_header_u, home_cell_u = 78.0, (125.0, 120.0)
    inverse_focus = True

    # --- geometry of the row columns, shared by the heads and the rows
    def _cols(self, p: Painter, rect: pygame.Rect, cols: Columns) -> list[tuple[int, int]]:
        m = p.m
        room = icon_room(self, m, cols)
        if cols.compact:
            return split_columns(rect, m.px(self.margin_u), [m.px(26) + room, 0], 1)
        widths = {"kind": 54, "size": 66, "date": 80}
        fixed = [m.px(39) + room, 0] + [m.px(widths[n]) for n in data_columns(cols)]
        return split_columns(rect, m.px(self.margin_u), fixed, 1)

    def paint_foreground(self, p: Painter) -> None:
        """Registration marks in the four corners."""
        pal, n = self.palette, p.m.px(4)
        color, inset = mix(pal.bg, pal.dim, 0.4), p.m.px(5)
        w, h = p.rect.size
        for cx, cy in ((inset, inset), (w - inset, inset), (inset, h - inset), (w - inset, h - inset)):
            pygame.draw.line(p.surface, color, (cx - n, cy), (cx + n, cy))
            pygame.draw.line(p.surface, color, (cx, cy - n), (cx, cy + n))

    def paint_header(self, p: Painter, rect: pygame.Rect, v: HeaderView) -> None:
        pal, m = self.palette, p.m
        pad, strip = m.px(self.margin_u), m.px(32.6)
        sq = m.px(7.6)
        p.fill(pygame.Rect(rect.x + pad, rect.y + (strip - sq) // 2, sq, sq), pal.accent)
        label = p.text(v.app.upper(), "label", pal.dim, (rect.x + pad + sq + m.px(6), rect.y + strip // 2), anchor="midleft")
        p.text(v.trail.upper(), "label", pal.dim, (rect.right - pad, rect.y + strip // 2), anchor="midright",
               max_w=rect.w - label.right - 2 * pad)
        y = rect.y + strip
        draw_crumbs(p, rect.x + pad, y, v.crumbs, rect.w - 2 * pad, "display", pal.text, pal.accent)
        p.text(v.meta.upper(), "label", pal.accent if v.highlight else pal.dim, (rect.x + pad, y + p.line_h("display") + m.px(2)),
               max_w=rect.w - 2 * pad)
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.line)

    def paint_col_heads(self, p: Painter, rect: pygame.Rect, cols: Columns) -> None:
        pal, c = self.palette, self._cols(p, rect, cols)
        titles = {"kind": tr("Type"), "size": tr("Size"), "date": tr("Date")}
        names = [("", tr("No")), ("", tr("Name"))] + [(n, titles[n]) for n in data_columns(cols)]
        for (x, w), (key, name) in zip(c, names):
            right = key in ("size", "date")
            p.text(name.upper(), "label", pal.dim, (x + w if right else x, rect.centery), anchor="midright" if right else "midleft")
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.line)

    def paint_row(self, p: Painter, rect: pygame.Rect, v: RowView, cols: Columns) -> None:
        pal, m = self.palette, p.m
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        fg = self.dimmed(fg, v, bg)
        sub = fg if v.focused else pal.dim
        if bg:
            p.fill(rect, bg)
        p.hline(rect.x, rect.right, rect.bottom - 1, bg or mix(pal.bg, pal.line, 0.6))
        if v.selected:
            p.fill(pygame.Rect(rect.x, rect.y, m.px(4.4), rect.h), pal.on_accent if v.focused else pal.accent)
        c = self._cols(p, rect, cols)
        cy = rect.centery
        p.text(f"{v.index + 1:02d}", "cell", fg if v.focused else pal.accent if v.selected else pal.dim, (c[0][0], cy), anchor="midleft")
        paint_row_icon(self, p, v, cols, c[0], cy, bg, fg)
        nx, nw = c[1]
        if cols.compact:
            p.text(v.name, "body", fg, (nx, cy - m.px(7)), anchor="midleft", bold=v.focused, max_w=nw, mode="middle")
            p.text(v.meta, "small", sub, (nx, cy + m.px(7)), anchor="midleft", max_w=nw)
            return
        p.text(v.name, "body", fg, (nx, cy), anchor="midleft", bold=v.focused, max_w=nw - m.px(8), mode="middle")
        for name, (x, w) in zip(data_columns(cols), c[2:]):
            if name == "kind":
                self._tag(p, x, cy, v, fg if v.focused else pal.dim)
            else:
                p.text(v.size if name == "size" else v.date, "cell", sub, (x + w, cy), anchor="midright", max_w=w)

    def _tag(self, p: Painter, x: int, cy: int, v: RowView, color) -> None:
        label = tr("DIR") if v.is_dir else (v.ext.lstrip(".").upper()[:4] or "—")
        pad = p.m.px(4)
        w, h = p.text_w(label, "label") + 2 * pad, p.line_h("label") + p.m.px(2)
        p.border(pygame.Rect(x, cy - h // 2, w, h), color, 1)
        p.text(label, "label", color, (x + pad, cy), anchor="midleft")

    def paint_tile(self, p: Painter, rect: pygame.Rect, v: RowView) -> None:
        pal, m = self.palette, p.m
        cell = rect.inflate(-m.px(4), -m.px(4))
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        fg = self.dimmed(fg, v, bg)
        if bg:
            p.fill(cell, bg)
        p.border(cell, bg or pal.line, 1)
        pad = m.px(7)
        p.text(f"{v.index + 1:02d}", "label", fg if v.focused else pal.accent if v.selected else pal.dim, (cell.x + pad, cell.y + pad))
        self._tag(p, cell.right - pad - (p.text_w(tr("DIR") if v.is_dir else (v.ext.lstrip('.').upper()[:4] or '—'), "label") + 2 * m.px(4)),
                  cell.y + pad + p.line_h("label") // 2, v, fg if v.focused else pal.dim)
        paint_tile_icon(self, p, v, cell, cell.centery - m.px(4), bg, fg)
        p.text(v.name, "small", fg, (cell.centerx, cell.bottom - pad), anchor="midbottom", bold=v.focused, max_w=cell.w - 2 * pad, mode="middle")
        if v.selected:
            p.fill(pygame.Rect(cell.x, cell.y, m.px(4), cell.h), pal.on_accent if v.focused else pal.accent)

    def paint_footer(self, p: Painter, rect: pygame.Rect, v: FooterView) -> None:
        pal, m = self.palette, p.m
        pad = m.px(self.margin_u)
        p.hline(rect.x, rect.right, rect.y, pal.line)
        cy = rect.centery
        key = p.text(v.hint_key, "label", pal.text, (rect.x + pad + m.px(5), cy), anchor="midleft")
        p.border(key.inflate(m.px(10), m.px(4)), mix(pal.dim, pal.bg, 0.2), 1)
        label = p.text(v.hint_label.upper(), "label", pal.dim, (key.right + m.px(12), cy), anchor="midleft")
        text, color = (v.toast, pal.accent) if v.toast else (v.status.upper(), pal.dim)
        p.text(text, "label", color, (rect.right - pad, cy), anchor="midright", max_w=rect.w - label.right - 3 * pad)

    # --- home screen: a matrix of numbered cells
    def paint_home_header(self, p: Painter, rect: pygame.Rect, v: HomeHeaderView) -> None:
        pal, m = self.palette, p.m
        pad, strip = m.px(self.margin_u), m.px(32.6)
        sq = m.px(7.6)
        p.fill(pygame.Rect(rect.x + pad, rect.y + (strip - sq) // 2, sq, sq), pal.accent)
        label = p.text(v.app.upper(), "label", pal.dim, (rect.x + pad + sq + m.px(6), rect.y + strip // 2), anchor="midleft")
        p.text(v.status.upper(), "label", pal.dim, (rect.right - pad, rect.y + strip // 2), anchor="midright",
               max_w=rect.w - label.right - 2 * pad)
        y = rect.y + strip + m.px(2)
        clock = p.text(v.clock, "clock", pal.text, (rect.right - pad, y), anchor="topright")
        p.text(v.date.upper(), "label", pal.dim, (clock.left - m.px(8), clock.bottom - m.px(4)), anchor="bottomright")
        p.text(v.title, "heading", pal.text, (rect.x + pad, y), max_w=clock.left - 2 * pad)

    def paint_app(self, p: Painter, rect: pygame.Rect, v: AppView) -> None:
        pal, m = self.palette, p.m
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        sub = fg if v.focused else pal.dim
        if bg:
            p.fill(rect, bg)
        p.vline(rect.right - 1, rect.y, rect.bottom, pal.line)
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.line)
        pad = m.px(8.7)
        p.text(f"{v.index + 1:02d}" if not v.special else "··", "cell", sub, (rect.x + pad, rect.y + pad))
        if v.running:
            s = m.px(7)
            p.fill(pygame.Rect(rect.right - pad - s, rect.y + pad + m.px(2), s, s), pal.on_accent if v.focused else pal.accent)
        box = max(m.px(16), min(rect.w - 2 * pad, round(rect.h * 0.40)))
        centre = (rect.centerx, rect.y + round(rect.h * 0.48))
        if v.icon is not None:
            p.image(v.icon, pygame.Rect(centre[0] - box // 2, centre[1] - box // 2, box, box))
        else:
            p.text(monogram(v.name), "clock", sub, centre, anchor="center")
        if v.starting:
            p.spinner(centre, box // 2 + m.px(3), fg, v.spin)
        p.text(v.name, "body", fg, (rect.x + pad, rect.bottom - pad), anchor="bottomleft", bold=v.focused,
               max_w=rect.w - 2 * pad, mode="middle")
        if v.moving:
            p.border(rect.inflate(-m.px(5), -m.px(5)), pal.on_accent if v.focused else pal.accent, 2)
