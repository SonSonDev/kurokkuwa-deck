"""Phosphor: a 1980s terminal. Monospace, one glowing colour on black, the focus as inverse video, scanlines."""
from __future__ import annotations

import pygame

from kurokkuwa_core.i18n import N_, tr

from ..flags import FlagStyle
from ..painter import Painter
from ..skin import Color, Palette, Skin, TypeStyle, mix, register
from ..views import AppView, Columns, FooterView, HeaderView, HomeHeaderView, RowView
from ._icons import icon_room, paint_row_icon, paint_tile_icon
from ._kit import data_columns, split_columns

_BG: Color = (5, 8, 6)


def _pal(fg: Color) -> Palette:
    return Palette(bg=_BG, surface=mix(_BG, fg, 0.06), surface_alt=mix(_BG, fg, 0.14), text=fg, dim=mix(fg, _BG, 0.34),
                   accent=fg, on_accent=(4, 16, 10), line=mix(fg, _BG, 0.7), danger=(255, 130, 120))


@register
class Phosphor(Skin):
    # a monochrome terminal: flags take the phosphor colour, softly, square and faded unless under the cursor
    flag_style = FlagStyle(share=0.34, saturation=0.7, tint=0.4, radius=0, fade=0.1, edge=0.7)
    key = "phosphor"
    icon_style = "pix"                            # file icons: whole pixels (docs/ICONS.md)
    tag_colours_mono = True
    label = "Phosphor"
    variants = {"green": _pal((166, 255, 192)), "amber": _pal((255, 194, 77)), "cyan": _pal((143, 233, 255))}
    default_variant = "green"
    variant_labels = {"green": N_("green"), "amber": N_("amber"), "cyan": N_("cyan")}
    fonts = {"ui": "plex-mono", "mono": "plex-mono", "display": "plex-mono"}
    type = {"small": TypeStyle("mono", 11.5), "label": TypeStyle("mono", 10), "body": TypeStyle("mono", 14),
            "cell": TypeStyle("mono", 12.5), "title": TypeStyle("mono", 16.3, True), "display": TypeStyle("mono", 16.3, True),
            "clock": TypeStyle("mono", 32, True), "heading": TypeStyle("mono", 15, True)}
    header_u, col_head_u, footer_u, row_u = 80.0, 20.6, 29.3, 32.6
    margin_u, tile_u, layer_row_u = 15.0, 104.0, 29.0
    home_header_u, home_cell_u = 65.0, (300.0, 33.0)
    inverse_focus = True
    required_glyphs = "…·—↑↓█"

    def __init__(self, variant: str | None = None):
        super().__init__(variant)
        self._scanlines: dict[tuple, pygame.Surface] = {}

    def paint_foreground(self, p: Painter) -> None:
        """Faint horizontal lines over everything, cached per size."""
        step = max(2, p.m.px(1.6))
        key = (p.rect.size, step)
        if key not in self._scanlines:
            s = pygame.Surface(p.rect.size, pygame.SRCALPHA)
            for y in range(0, p.rect.h, step):
                pygame.draw.line(s, (0, 0, 0, 52), (0, y), (p.rect.w, y))
            self._scanlines = {key: s}
        p.surface.blit(self._scanlines[key], (0, 0))

    def _cols(self, p: Painter, rect: pygame.Rect, cols: Columns) -> list[tuple[int, int]]:
        m = p.m
        widths = {"kind": 60, "size": 76, "date": 82}
        room = icon_room(self, m, cols)
        fixed = [m.px(18) + room if room else m.px(35 if cols.marking else 18), 0] + [m.px(widths[n]) for n in data_columns(cols)]
        return split_columns(rect, m.px(self.margin_u), fixed, 1)

    def paint_header(self, p: Painter, rect: pygame.Rect, v: HeaderView) -> None:
        pal, m = self.palette, p.m
        pad, bar = m.px(self.margin_u), m.px(30.4)
        p.text(v.app.upper().replace(" · ", ".").replace(" ", "."), "title", pal.text, (rect.x + pad, rect.y + bar // 2), anchor="midleft")
        p.text(v.trail.upper(), "cell", pal.dim, (rect.right - pad, rect.y + bar // 2), anchor="midright")
        p.hline(rect.x, rect.right, rect.y + bar, pal.line, 1.1)
        path = "> " + "/".join(v.crumbs) + "█"
        p.text(path, "title", pal.text, (rect.x + pad, rect.y + bar + m.px(5)), max_w=rect.w - 2 * pad, mode="middle")
        p.text(v.meta, "cell", pal.dim, (rect.x + pad, rect.y + bar + m.px(5) + p.line_h("title")), max_w=rect.w - 2 * pad)

    def paint_col_heads(self, p: Painter, rect: pygame.Rect, cols: Columns) -> None:
        pal, c = self.palette, self._cols(p, rect, cols)
        p.text(tr("Name").upper(), "label", pal.dim, (c[1][0], rect.centery), anchor="midleft")
        titles = {"kind": tr("Type"), "size": tr("Size"), "date": tr("Date")}
        for name, (x, w) in zip(data_columns(cols), c[2:]):
            p.text(titles[name].upper(), "label", pal.dim, (x + w if name != "kind" else x, rect.centery),
                   anchor="midleft" if name == "kind" else "midright")
        p.dashed_hline(rect.x + p.m.px(self.margin_u), rect.right - p.m.px(self.margin_u), rect.bottom - 1, pal.line)

    def paint_row(self, p: Painter, rect: pygame.Rect, v: RowView, cols: Columns) -> None:
        pal, m = self.palette, p.m
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        fg = self.dimmed(fg, v, bg)
        sub = fg if v.focused else pal.dim
        if bg:
            p.fill(rect, bg)
        c = self._cols(p, rect, cols)
        cy = rect.centery
        icon = paint_row_icon(self, p, v, cols, c[0], cy, bg, fg)
        p.text((">" if v.focused else " ") + ("*" if v.selected and not icon else " "), "body", fg, (c[0][0], cy), anchor="midleft", bold=True)
        name = v.name + ("/" if v.is_dir else "")
        nx, nw = c[1]
        if cols.compact:
            p.text(name, "body", fg, (nx, cy - m.px(7)), anchor="midleft", bold=v.focused or v.is_dir or v.selected, max_w=nw, mode="middle")
            p.text(v.meta, "cell", sub, (nx, cy + m.px(8)), anchor="midleft", max_w=nw)
            return
        p.text(name, "body", fg, (nx, cy), anchor="midleft", bold=v.focused or v.is_dir or v.selected, max_w=nw - m.px(8), mode="middle")
        for name, (x, w) in zip(data_columns(cols), c[2:]):
            if name == "kind":
                p.text((tr("DIR") if v.is_dir else v.ext.lstrip(".").upper()[:4] or "—"), "cell", sub, (x, cy), anchor="midleft", max_w=w)
            else:
                p.text((v.size or "—") if name == "size" else v.date, "cell", sub, (x + w, cy), anchor="midright", max_w=w)

    def paint_tile(self, p: Painter, rect: pygame.Rect, v: RowView) -> None:
        pal, m = self.palette, p.m
        cell = rect.inflate(-m.px(4), -m.px(4))
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        fg = self.dimmed(fg, v, bg)
        if bg:
            p.fill(cell, bg)
        p.border(cell, bg or pal.line, 1.1)
        pad = m.px(6)
        mark = (">" if v.focused else "") + ("*" if v.selected else "")
        p.text(mark, "cell", fg, (cell.x + pad, cell.y + pad), bold=True)
        if not paint_tile_icon(self, p, v, cell, cell.centery - m.px(6), bg, fg):
            glyph = f"[{tr('DIR')}]" if v.is_dir else v.ext.lstrip(".").upper()[:4] or "[ ]"
            p.text(glyph, "title", fg if v.focused else pal.dim, (cell.centerx, cell.centery - m.px(6)), anchor="center", max_w=cell.w - 2 * pad)
        p.text(v.name, "small", fg, (cell.centerx, cell.bottom - pad), anchor="midbottom", bold=v.focused, max_w=cell.w - 2 * pad, mode="middle")

    def paint_footer(self, p: Painter, rect: pygame.Rect, v: FooterView) -> None:
        pal, m = self.palette, p.m
        pad = m.px(self.margin_u)
        p.hline(rect.x, rect.right, rect.y, pal.line, 1.1)
        cy = rect.centery
        key = p.text(v.hint_key, "body", pal.text, (rect.x + pad, cy), anchor="midleft", bold=True)
        label = p.text(" " + v.hint_label, "cell", pal.dim, (key.right, cy), anchor="midleft")
        text, color = (v.toast, pal.text) if v.toast else (v.status, pal.dim)
        p.text(text, "cell", color, (rect.right - pad, cy), anchor="midright", max_w=rect.w - label.right - 3 * pad)

    # --- home screen: a menu of numbered entries
    def paint_home_header(self, p: Painter, rect: pygame.Rect, v: HomeHeaderView) -> None:
        pal, m = self.palette, p.m
        pad, h = m.px(self.margin_u), m.px(self.home_header_u)
        p.text(v.app.upper().replace(" · ", ".").replace(" ", "."), "heading", pal.text, (rect.x + pad, rect.y + m.px(8)),
               max_w=rect.w // 2)
        p.text("> home█", "cell", pal.dim, (rect.x + pad, rect.y + m.px(8) + p.line_h("heading")))
        clock = p.text(v.clock, "clock", pal.text, (rect.right - pad, rect.y + m.px(4)), anchor="topright")
        p.text(v.date, "cell", pal.dim, (rect.right - pad, clock.bottom), anchor="topright")
        p.hline(rect.x, rect.right, rect.y + h - 1, pal.line, 1.1)

    def paint_app(self, p: Painter, rect: pygame.Rect, v: AppView) -> None:
        pal, m = self.palette, p.m
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        rect = rect.inflate(-m.px(6), -m.px(2))
        if bg:
            p.fill(rect, bg)
        cy, pad = rect.centery, m.px(8)
        right = rect.right - pad
        if v.starting:
            right = p.text("|/-\\"[int(v.spin / 90) % 4], "body", fg, (right, cy), anchor="midright", bold=True).left - pad
        elif v.running:
            s = m.px(6)
            p.fill(pygame.Rect(right - s, cy - s // 2, s, s), fg)
            right -= s + pad
        p.text(v.name, "body", fg, (rect.x + pad, cy), anchor="midleft", bold=v.focused or v.moving, max_w=right - rect.x - 2 * pad, mode="middle")
        if v.moving:
            p.border(rect, fg if v.focused else pal.accent, 1.1)
