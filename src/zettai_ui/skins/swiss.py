"""Swiss: editorial typography. Big titles, hairlines instead of cards, one accent colour, light or dark paper."""
from __future__ import annotations

import pygame

from ..painter import Painter
from ..skin import Palette, Skin, TypeStyle, register
from ..views import Columns, FooterView, HeaderView, RowView
from ._kit import split_columns


@register
class Swiss(Skin):
    key = "swiss"
    label = "Swiss"
    variants = {
        "light": Palette.from_hex(bg="#F3F0E8", surface="#ECE8DD", surface_alt="#E3DDCC", text="#14130F", dim="#5F5B52",
                                  accent="#D9391E", on_accent="#FFFFFF", line="#D8D3C6", danger="#B3261E"),
        "dark": Palette.from_hex(bg="#14130F", surface="#1B1A16", surface_alt="#2B2923", text="#F3F0E8", dim="#A8A398",
                                 accent="#FF6B4A", on_accent="#14130F", line="#2C2A25", danger="#FF8A80"),
    }
    default_variant = "light"
    fonts = {"ui": "plex-sans", "mono": "plex-sans", "display": "plex-sans"}
    type = {"small": TypeStyle("ui", 11.5), "label": TypeStyle("ui", 9.6, True), "body": TypeStyle("ui", 16.3),
            "cell": TypeStyle("ui", 12.5), "title": TypeStyle("ui", 12, True), "display": TypeStyle("display", 38, True)}
    header_u, col_head_u, footer_u, row_u = 94.0, 0.0, 28.3, 33.0
    margin_u, tile_u, layer_row_u = 24.0, 104.0, 30.0
    inverse_focus = False

    def selected_colors(self):
        return None, self.palette.text

    def _cols(self, p: Painter, rect: pygame.Rect, cols: Columns) -> list[tuple[int, int]]:
        m = p.m
        fixed = [m.px(39), 0] + ([] if cols.compact else [m.px(70), m.px(84)])
        return split_columns(rect, m.px(self.margin_u), fixed, 1)

    def paint_header(self, p: Painter, rect: pygame.Rect, v: HeaderView) -> None:
        pal, m = self.palette, p.m
        pad, strip = m.px(self.margin_u), m.px(26)
        p.text(v.app.upper(), "label", pal.dim, (rect.x + pad, rect.y + strip // 2), anchor="midleft")
        p.text(v.trail.upper(), "label", pal.dim, (rect.right - pad, rect.y + strip // 2), anchor="midright")
        *parents, current = v.crumbs or ("",)
        bottom = rect.bottom - m.px(8)
        title = p.text(p.fit(current, "display", rect.w - 2 * pad, mode="middle"), "display", pal.text, (rect.x + pad, bottom), anchor="bottomleft")
        if parents:
            p.text("/".join(parents[-2:]) + " /", "title", pal.accent, (rect.x + pad, title.top - m.px(2)), anchor="bottomleft",
                   max_w=rect.w - 2 * pad)
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.text, 1.1)

    def paint_row(self, p: Painter, rect: pygame.Rect, v: RowView, cols: Columns) -> None:
        pal, m = self.palette, p.m
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        if bg:
            p.fill(rect, bg)
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.line)
        if v.focused:
            p.fill(pygame.Rect(rect.x, rect.y, m.px(5.4), rect.h), pal.accent)
        c = self._cols(p, rect, cols)
        cy, r = rect.centery, m.px(7.5)
        mark = (c[0][0] + r, cy)
        pygame.draw.circle(p.surface, pal.accent if v.selected else pal.dim, mark, r, 0 if v.selected else max(1, m.px(1.1)))
        if v.selected:
            p.tick(mark, m.px(4), pal.on_accent)
        nx, nw = c[1]
        shown = p.fit(v.name, "body", nw - m.px(8), bold=v.focused or v.is_dir, mode="middle")
        stem_y = cy - m.px(5) if cols.compact else cy
        bold = v.focused or v.is_dir
        if shown == v.name and v.ext:
            stem = p.text(v.stem, "body", fg, (nx, stem_y), anchor="midleft", bold=bold)
            p.text(v.ext, "body", pal.dim, (stem.right, stem_y), anchor="midleft", bold=False)
        else:
            p.text(shown, "body", fg, (nx, stem_y), anchor="midleft", bold=bold)
        if cols.compact:
            p.text(v.meta, "small", pal.dim, (nx, cy + m.px(9)), anchor="midleft", max_w=nw)
            return
        for (x, w), text in zip(c[2:], (v.size or "—", v.date)):
            p.text(text, "cell", pal.dim, (x + w, cy), anchor="midright", max_w=w)

    def paint_tile(self, p: Painter, rect: pygame.Rect, v: RowView) -> None:
        pal, m = self.palette, p.m
        cell = rect.inflate(-m.px(4), -m.px(4))
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        if bg:
            p.fill(cell, bg)
        p.border(cell, pal.line, 1)
        if v.focused:
            p.fill(pygame.Rect(cell.x, cell.y, cell.w, m.px(4)), pal.accent)
        pad = m.px(7)
        glyph = "/" if v.is_dir else v.ext.lstrip(".").upper()[:4] or "·"
        p.text(glyph, "display", pal.accent, (cell.centerx, cell.centery - m.px(8)), anchor="center", max_w=cell.w - 2 * pad)
        p.text(v.name, "small", fg, (cell.centerx, cell.bottom - pad), anchor="midbottom", bold=v.focused, max_w=cell.w - 2 * pad, mode="middle")
        if v.selected:
            pygame.draw.circle(p.surface, pal.accent, (cell.right - pad - m.px(6), cell.y + pad + m.px(8)), m.px(6))
            p.tick((cell.right - pad - m.px(6), cell.y + pad + m.px(8)), m.px(3.5), pal.on_accent)

    def paint_footer(self, p: Painter, rect: pygame.Rect, v: FooterView) -> None:
        pal, m = self.palette, p.m
        pad = m.px(self.margin_u)
        p.hline(rect.x, rect.right, rect.y, pal.text, 1.1)
        cy, r = rect.centery, m.px(7)
        c = (rect.x + pad + r, cy)
        pygame.draw.circle(p.surface, pal.text, c, r, max(1, m.px(1)))
        p.text(v.hint_key, "label", pal.text, c, anchor="center")
        label = p.text(v.hint_label, "cell", pal.dim, (c[0] + r + m.px(6), cy), anchor="midleft")
        text, color = (v.toast, pal.accent) if v.toast else (v.status, pal.dim)
        p.text(text, "cell", color, (rect.right - pad, cy), anchor="midright", max_w=rect.w - label.right - 3 * pad)
