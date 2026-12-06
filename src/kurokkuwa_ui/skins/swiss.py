"""Swiss: editorial typography. Big titles, hairlines instead of cards, one accent colour, light or dark paper."""
from __future__ import annotations

import pygame

from kurokkuwa_core.i18n import N_, tr

from ..flags import FlagStyle
from ..painter import Painter
from ..skin import Palette, Skin, TypeStyle, register
from ..views import AppView, Columns, FooterView, HeaderView, HomeHeaderView, HomeLayout, RowView
from ._icons import icon_room, paint_row_icon, paint_tile_icon
from ._kit import data_columns, split_columns


@register
class Swiss(Skin):
    # editorial and flat: true but softened colours, slightly rounded, a hairline edge
    flag_style = FlagStyle(share=0.34, saturation=0.8, tint=0.0, radius=1, fade=0.15, edge=0.5)
    key = "swiss"
    icon_style = "solid"                          # file icons: filled pictograms (docs/ICONS.md)
    label = "Swiss"
    variants = {
        "light": Palette.from_hex(bg="#F3F0E8", surface="#ECE8DD", surface_alt="#E3DDCC", text="#14130F", dim="#5F5B52",
                                  accent="#D9391E", on_accent="#FFFFFF", line="#D8D3C6", danger="#B3261E"),
        "dark": Palette.from_hex(bg="#14130F", surface="#1B1A16", surface_alt="#2B2923", text="#F3F0E8", dim="#A8A398",
                                 accent="#FF6B4A", on_accent="#14130F", line="#2C2A25", danger="#FF8A80"),
    }
    default_variant = "light"
    variant_labels = {"light": N_("light"), "dark": N_("dark")}
    fonts = {"ui": "plex-sans", "mono": "plex-sans", "display": "plex-sans"}
    type = {"small": TypeStyle("ui", 11.5), "label": TypeStyle("ui", 9.6, True), "body": TypeStyle("ui", 16.3),
            "cell": TypeStyle("ui", 12.5), "title": TypeStyle("ui", 12, True), "display": TypeStyle("display", 38, True),
            "clock": TypeStyle("display", 62, True), "heading": TypeStyle("ui", 27, True)}
    header_u, col_head_u, footer_u, row_u = 94.0, 0.0, 28.3, 33.0
    margin_u, tile_u, layer_row_u = 24.0, 104.0, 30.0
    home_header_u, home_cell_u = 26.0, (200.0, 62.0)
    panel_u = 239.0  # the clock panel beside the grid (landscape only)
    inverse_focus = False

    def selected_colors(self):
        return None, self.palette.text

    def _cols(self, p: Painter, rect: pygame.Rect, cols: Columns) -> list[tuple[int, int]]:
        m = p.m
        widths = {"kind": 56, "size": 70, "date": 84}
        room = icon_room(self, m, cols)               # with icons the mark is a badge on the icon: no mark column
        fixed = [room or m.px(39 if cols.marking else 0), 0] + [m.px(widths[n]) for n in data_columns(cols)]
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
        fg = self.dimmed(fg, v, bg)
        if bg:
            p.fill(rect, bg)
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.line)
        if v.focused:
            p.fill(pygame.Rect(rect.x, rect.y, m.px(5.4), rect.h), pal.accent)
        c = self._cols(p, rect, cols)
        cy, r = rect.centery, m.px(7.5)
        mark = (c[0][0] + r, cy)
        if paint_row_icon(self, p, v, cols, c[0], cy, bg, fg):
            pass
        elif cols.marking:                                 # nothing selected: no column, no empty circles
            pygame.draw.circle(p.surface, pal.accent if v.selected else pal.dim, mark, r, 0 if v.selected else max(1, m.px(1.1)))
            if v.selected:
                p.tick(mark, m.px(4), pal.on_accent)
        nx, nw = c[1]
        shown = p.fit(v.name, "body", nw - m.px(8), bold=v.focused or v.is_dir, mode="middle")
        stem_y = cy - m.px(7) if cols.compact else cy
        bold = v.focused or v.is_dir
        if shown == v.name and v.ext:
            stem = p.text(v.stem, "body", fg, (nx, stem_y), anchor="midleft", bold=bold)
            p.text(v.ext, "body", pal.dim, (stem.right, stem_y), anchor="midleft", bold=False)
        else:
            p.text(shown, "body", fg, (nx, stem_y), anchor="midleft", bold=bold)
        if cols.compact:
            p.text(v.meta, "small", pal.dim, (nx, cy + m.px(8)), anchor="midleft", max_w=nw)
            return
        for name, (x, w) in zip(data_columns(cols), c[2:]):
            if name == "kind":
                p.text((tr("DIR") if v.is_dir else v.ext.lstrip(".").upper()[:4] or "—"), "cell", pal.dim, (x, cy), anchor="midleft", max_w=w)
            else:
                p.text((v.size or "—") if name == "size" else v.date, "cell", pal.dim, (x + w, cy), anchor="midright", max_w=w)

    def paint_tile(self, p: Painter, rect: pygame.Rect, v: RowView) -> None:
        pal, m = self.palette, p.m
        cell = rect.inflate(-m.px(4), -m.px(4))
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        fg = self.dimmed(fg, v, bg)
        if bg:
            p.fill(cell, bg)
        p.border(cell, pal.line, 1)
        if v.focused:
            p.fill(pygame.Rect(cell.x, cell.y, cell.w, m.px(4)), pal.accent)
        pad = m.px(7)
        if not paint_tile_icon(self, p, v, cell, cell.centery - m.px(8), bg, fg):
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

    # --- home screen: the clock in a side panel, the applications as big type
    def _wide(self, m) -> bool:
        return m.landscape and m.width_u >= 600

    def home_layout(self, m) -> HomeLayout:
        wide = self._wide(m)
        top = m.px(self.home_header_u + (0 if wide else 56))
        x0 = m.px(self.panel_u) if wide else 0
        w, h = m.width - x0, max(1, m.height - top - m.px(self.footer_u))
        cols = 2 if w >= m.px(2 * self.home_cell_u[0]) else 1
        rows = max(1, int(h // m.px(self.home_cell_u[1])))
        return HomeLayout(cols, rows, x0, top, w // cols, h // rows)

    def paint_home_header(self, p: Painter, rect: pygame.Rect, v: HomeHeaderView) -> None:
        pal, m = self.palette, p.m
        pad, strip = m.px(self.margin_u), m.px(self.home_header_u)
        p.text(v.app.upper(), "label", pal.dim, (rect.x + pad, rect.y + strip // 2), anchor="midleft")
        right = m.px(self.panel_u) if self._wide(m) else rect.w
        p.text(v.status.upper(), "label", pal.dim, (rect.right - pad, rect.y + strip // 2), anchor="midright")
        if self._wide(m):
            panel = pygame.Rect(0, rect.y + strip, right, rect.h - strip)
            p.hline(rect.x, rect.right, rect.y + strip, pal.text, 1.1)
            p.vline(panel.right - 1, panel.y, panel.bottom, pal.line)
            clock = p.text(v.clock, "clock", pal.text, (panel.x + pad, panel.y + m.px(12)), max_w=panel.w - pad - m.px(8))
            p.text(v.date, "body", pal.text, (panel.x + pad, clock.bottom + m.px(6)), bold=True, max_w=panel.w - 2 * pad)
            y = panel.bottom - m.px(12)
            for name in reversed(v.running[:4]):
                y -= p.line_h("cell") + m.px(2)
                pygame.draw.circle(p.surface, pal.accent, (panel.x + pad + m.px(4), y + p.line_h("cell") // 2), m.px(3))
                p.text(name, "cell", pal.dim, (panel.x + pad + m.px(14), y), max_w=panel.w - 2 * pad - m.px(14))
        else:
            p.text(v.clock, "display", pal.text, (rect.x + pad, rect.y + strip + m.px(2)))
            p.text(v.date, "cell", pal.dim, (rect.right - pad, rect.y + strip + m.px(24)), anchor="midright")
            p.hline(rect.x, rect.right, rect.y + m.px(self.home_header_u + 56), pal.text, 1.1)

    def paint_app(self, p: Painter, rect: pygame.Rect, v: AppView) -> None:
        pal, m = self.palette, p.m
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        if bg:
            p.fill(rect, bg)
        p.hline(rect.x, rect.right, rect.bottom - 1, pal.line)
        if v.focused:
            p.fill(pygame.Rect(rect.x, rect.y, m.px(5.4), rect.h), pal.accent)
        pad = m.px(18)
        num = p.text(f"{v.index + 1:02d}" if not v.special else "··", "label", pal.accent if v.focused else pal.dim,
                     (rect.x + pad, rect.y + m.px(9)))
        right = rect.right - pad
        if v.starting:
            p.spinner((right - m.px(9), rect.centery), m.px(9), pal.accent, v.spin)
            right -= m.px(26)
        elif v.running:
            pygame.draw.circle(p.surface, pal.accent, (right - m.px(5), rect.centery), m.px(3.5))
            right -= m.px(14)
        p.text(v.name, "heading", fg, (rect.x + pad, rect.bottom - m.px(7)), anchor="bottomleft", bold=v.focused or v.moving,
               max_w=right - rect.x - pad, mode="middle")
        if v.moving:
            p.border(rect.inflate(-m.px(4), -m.px(4)), pal.accent, 1.5)
