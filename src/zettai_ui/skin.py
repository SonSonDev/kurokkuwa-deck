"""The skin engine: palette, type, geometry and the drawing hooks every look implements.

A *skin* is a class (one file in `skins/`) that knows how to draw the common components (header, rows, tiles, panels,
menus…) from plain view models (`views.py`). Screens never draw anything themselves, so changing the skin changes
every screen of every app. A skin has *variants*: named palettes (green / amber / cyan, light / dark…).

To add a look: subclass `Skin`, fill `variants`, `fonts`, `type` and the unit sizes, implement the abstract hooks,
decorate with `@register`. The contract tests (tests/test_skins_contract.py) then check it automatically.
Data-only variants of an existing skin can be declared in JSON: see `skins/custom.py`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import pygame

from zettai_core.i18n import tr, tr_var

from .flags import FlagStyle
from .metrics import Metrics
from .views import (AppView, ChartView, Columns, FooterView, HeaderView, HelpRow, HomeHeaderView, HomeLayout, MenuRow, PreviewView,
                    RowView, StatView)

if TYPE_CHECKING:
    from .painter import Painter  # noqa: F401  (used in a string annotation)

Color = tuple[int, int, int]


def hex_color(value: str) -> Color:
    v = value.lstrip("#")
    if len(v) != 6:
        raise ValueError(f"expected #RRGGBB, got {value!r}")
    return int(v[0:2], 16), int(v[2:4], 16), int(v[4:6], 16)


def mix(a: Color, b: Color, t: float) -> Color:
    """`a` moved toward `b` by `t` (0..1)."""
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t))


def luminance(c: Color) -> float:
    def lin(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
    return 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2])


def contrast_ratio(a: Color, b: Color) -> float:
    """WCAG contrast ratio, 1 to 21."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


@dataclass(frozen=True)
class Palette:
    """Semantic colour roles. Skins and widgets use these names, never raw colours."""
    bg: Color
    surface: Color       # panels, menus
    surface_alt: Color   # soft highlight (focused row in skins without an inverse focus)
    text: Color
    dim: Color           # secondary text
    accent: Color
    on_accent: Color     # text on a filled accent
    line: Color          # separators, borders
    danger: Color

    @classmethod
    def from_hex(cls, **roles: str) -> "Palette":
        return cls(**{k: hex_color(v) for k, v in roles.items()})

    def replaced(self, **roles: str) -> "Palette":
        data = {f: getattr(self, f) for f in self.__dataclass_fields__}
        data.update({k: hex_color(v) for k, v in roles.items()})
        return Palette(**data)


@dataclass(frozen=True)
class TypeStyle:
    family: str      # logical family: "ui", "mono" or "display" (the skin maps them to real fonts)
    units: float     # size in units (see metrics)
    bold: bool = False


@dataclass(frozen=True)
class SkinLayout:
    """Geometry in pixels, derived from the skin's unit sizes and the window."""
    header_h: int
    col_head_h: int
    footer_h: int
    row_h: int
    tile: int
    margin: int
    body: pygame.Rect  # between the header (+ column heads) and the footer


TYPE_ROLES = ("small", "label", "body", "cell", "title", "display", "clock", "heading")


class Skin:
    key = ""
    label = ""
    variants: dict[str, Palette] = {}
    default_variant = ""
    variant_labels: dict[str, str] = {}  # variant -> English label (mark with N_), shown in the Appearance menu
    flag_style = FlagStyle()             # how flags on list rows look in this skin (see zettai_ui.flags)
    fonts: dict[str, str] = {"ui": "plex-sans", "mono": "plex-mono", "display": "plex-sans"}
    type: dict[str, TypeStyle] = {
        "small": TypeStyle("ui", 11.5), "label": TypeStyle("ui", 10), "body": TypeStyle("ui", 15),
        "cell": TypeStyle("ui", 12), "title": TypeStyle("ui", 18, True), "display": TypeStyle("ui", 28, True),
        "clock": TypeStyle("ui", 30, True), "heading": TypeStyle("ui", 22, True)}
    # unit sizes (see metrics.py: 1 unit = 1/160 inch)
    header_u = 54.0
    col_head_u = 0.0
    footer_u = 30.0
    row_u = 34.0
    tile_u = 100.0
    margin_u = 12.0
    layer_row_u = 30.0   # rows of menus, help and the shortcut editor
    home_header_u = 60.0   # home screen (launcher): header height
    home_cell_u = (120.0, 120.0)  # smallest home cell (width, height): decides the number of columns and rows
    inverse_focus = False  # focused item = filled accent with `on_accent` text (else: soft highlight)
    required_glyphs = "…·—↑↓"  # characters the skin draws as text: every font it uses must have them (tested)

    def __init__(self, variant: str | None = None):
        self.variant = variant if variant in self.variants else self.default_variant
        self.palette = self.variants[self.variant]

    def variant_title(self, name: str | None = None) -> str:
        name = name or self.variant
        return tr_var(self.variant_labels.get(name, name))

    # --- geometry
    def content_rect(self, m: Metrics) -> pygame.Rect:
        """Everything between the header and the footer: where panes go."""
        top, foot = m.px(self.header_u), m.px(self.footer_u)
        return pygame.Rect(0, top, m.width, max(1, m.height - top - foot))

    def layout(self, m: Metrics, col_heads: bool = True, compact_rows: bool | None = None) -> SkinLayout:
        """`col_heads` False: no column titles (a grid has no columns)."""
        header, footer = m.px(self.header_u), m.px(self.footer_u)
        heads = m.px(self.col_head_u) if self.col_head_u and col_heads else 0
        top = header + heads
        compact = m.size_class == "compact" if compact_rows is None else compact_rows
        row = m.px(self.row_u * (1.25 if compact else 1))  # two-line rows need more air
        return SkinLayout(header, heads, footer, row, m.px(self.tile_u), m.px(self.margin_u),
                          pygame.Rect(0, top, m.width, max(1, m.height - top - footer)))

    def panel_rect(self, m: Metrics) -> pygame.Rect:
        margin = m.px(self.margin_u)
        w = m.width - 2 * margin if m.size_class == "compact" else min(m.px(380), round(m.width * 0.9))
        return pygame.Rect((m.width - w) // 2, margin, w, m.height - 2 * margin)

    # --- state colours (the same focus language everywhere: rows, menus, help, tiles)
    def focus_colors(self) -> tuple[Color, Color]:
        """(background, text) of the focused item."""
        p = self.palette
        return (p.accent, p.on_accent) if self.inverse_focus else (p.surface_alt, p.text)

    def dimmed(self, color: Color, v, bg: Color | None = None) -> Color:
        """`color` faded toward the background for an item waiting in the clipboard to be moved (`v.cut`)."""
        return mix(color, bg or self.palette.bg, 0.55) if getattr(v, "cut", False) else color

    def selected_colors(self) -> tuple[Color | None, Color]:
        p = self.palette
        return mix(p.bg, p.accent, 0.16), p.text

    # --- whole-screen hooks
    def paint_background(self, p: "Painter") -> None:
        p.fill(p.rect, self.palette.bg)

    def paint_foreground(self, p: "Painter") -> None:
        """Effects drawn over everything (scanlines, corner marks)."""

    def paint_header(self, p: "Painter", rect: pygame.Rect, v: HeaderView) -> None:
        raise NotImplementedError

    def paint_col_heads(self, p: "Painter", rect: pygame.Rect, cols: Columns) -> None:
        """Only called when `col_head_u` > 0."""

    def paint_footer(self, p: "Painter", rect: pygame.Rect, v: FooterView) -> None:
        raise NotImplementedError

    def paint_row(self, p: "Painter", rect: pygame.Rect, v: RowView, cols: Columns) -> None:
        raise NotImplementedError

    def paint_tile(self, p: "Painter", rect: pygame.Rect, v: RowView) -> None:
        raise NotImplementedError

    def paint_message(self, p: "Painter", rect: pygame.Rect, title: str, detail: str) -> None:
        pal = self.palette
        p.text(title, "title", pal.text, (rect.centerx, rect.centery - p.m.px(8)), anchor="center", max_w=rect.w - 4 * p.m.px(12))
        if detail:
            p.text(detail, "small", pal.dim, (rect.centerx, rect.centery + p.m.px(14)), anchor="center", max_w=rect.w - 4 * p.m.px(12))

    def paint_scrollbar(self, p: "Painter", rect: pygame.Rect, top: int, visible: int, total: int) -> None:
        if total <= visible:
            return
        w = max(2, p.m.px(2.5))
        h = max(p.m.px(16), rect.h * visible // total)
        y = rect.top + (rect.h - h) * top // max(1, total - visible)
        p.fill(pygame.Rect(rect.right - w - p.m.px(2), y, w, h), mix(self.palette.bg, self.palette.dim, 0.75))

    # --- panes (explorer layouts) and the preview pane
    def pane_title_h(self, m: Metrics) -> int:
        return m.px(self.row_u * 0.72)

    def paint_pane_frame(self, p: "Painter", rect: pygame.Rect, title: str, active: bool, first: bool) -> pygame.Rect:
        """Divider and title strip of a pane; returns the rectangle left for its content."""
        pal, m = self.palette, p.m
        if not first:
            p.vline(rect.x, rect.y, rect.bottom, pal.line)
        if not title:
            return rect
        strip = self.pane_title_h(m)
        pad = m.px(self.margin_u)
        p.text(title.upper(), "label", pal.accent if active else pal.dim, (rect.x + pad, rect.y + strip // 2), anchor="midleft",
               bold=active, max_w=rect.w - 2 * pad)
        p.hline(rect.x + (0 if first else 1), rect.right, rect.y + strip - 1, pal.accent if active else pal.line, 1.2 if active else 1)
        return pygame.Rect(rect.x + (0 if first else 1), rect.y + strip, rect.w - (0 if first else 1), rect.h - strip)

    def paint_preview(self, p: "Painter", rect: pygame.Rect, v: PreviewView) -> None:
        """The preview of one item, built only on the palette and the type roles (every skin gets it; override to differ)."""
        pal, m = self.palette, p.m
        pad = m.px(self.margin_u)
        inner = pygame.Rect(rect.x + pad, rect.y + pad // 2, rect.w - 2 * pad, rect.h - pad)
        if v.kind in ("empty", "loading", "error"):
            text = {"empty": tr("Nothing selected"), "loading": tr("Loading…"), "error": v.note or tr("No preview")}[v.kind]
            self.paint_message(p, rect, text, v.title if v.kind == "error" else "")
            return
        y = self._preview_title(p, inner, v)
        if v.subtitle:
            for line in p.wrap(v.subtitle, "small", inner.w, max(1, v.subtitle_lines)) or [""]:
                y = p.text(line, "small", pal.dim, (inner.x, y)).bottom
            y += m.px(6)
        if v.fill:
            self._preview_filled(p, inner, y, v)
            return
        bottom = inner.bottom
        if v.image is not None:
            room = pygame.Rect(inner.x, y, inner.w, max(1, min(inner.h * 62 // 100, bottom - y)))
            p.image(v.image, room)
            y = room.bottom + m.px(6)
        y = self._preview_facts(p, inner, y, bottom, v.info)
        if v.info and v.text:
            y += m.px(4)
        y = self._preview_text(p, inner, y, bottom, v)
        if v.note and y + p.line_h("cell") + m.px(2) <= bottom:
            p.text(v.note, "small", pal.dim, (inner.x, bottom - p.line_h("small")), max_w=inner.w)

    def _preview_title(self, p: "Painter", inner: pygame.Rect, v: PreviewView) -> int:
        """The title, on one line shortened in the middle or on up to `title_lines` lines; returns the y below it."""
        pal, m = self.palette, p.m
        if v.title_lines <= 1:
            return p.text(v.title, "body", pal.text, (inner.x, inner.y), bold=True, max_w=inner.w, mode="middle").bottom + m.px(2)
        y = inner.y
        for line in p.wrap(v.title, "body", inner.w, v.title_lines, bold=True):
            y = p.text(line, "body", pal.text, (inner.x, y), bold=True).bottom
        return y + m.px(2)

    def _preview_facts(self, p: "Painter", inner: pygame.Rect, y: int, bottom: int, info) -> int:
        """Label on the left, value on the right, one fact per line, while there is room."""
        pal, m = self.palette, p.m
        line_h = p.line_h("cell") + m.px(2)
        for label, value in info:
            if y + line_h > bottom:
                break
            lab = p.text(label, "cell", pal.dim, (inner.x, y), max_w=inner.w // 2)
            p.text(value, "cell", pal.text, (inner.right, y), anchor="topright", max_w=inner.w - lab.w - m.px(8), mode="middle")
            y += line_h
        return y

    def _preview_text_lines(self, p: "Painter", inner: pygame.Rect, v: PreviewView) -> list[str]:
        lines: list[str] = []
        for line in v.text:
            lines.extend(p.wrap(line, "cell", inner.w, v.text_lines) if v.text_lines > 1 else [line])
        return lines

    def _preview_text(self, p: "Painter", inner: pygame.Rect, y: int, bottom: int, v: PreviewView) -> int:
        pal = self.palette
        line_h = p.line_h("cell") + p.m.px(2)
        lines = self._preview_text_lines(p, inner, v)
        if v.text_all and (lines and y + len(lines) * line_h > bottom or not lines and v.text_hint):
            if v.text_hint and y + line_h <= bottom:
                p.text(v.text_hint, "small", pal.dim, (inner.x, y), max_w=inner.w)
                y += line_h
            return y
        tail = 1 if v.text_tail else 0
        for line in lines:
            if y + line_h * (1 + tail) > bottom:
                break
            p.text(line, "cell", pal.text, (inner.x, y), max_w=inner.w)
            y += line_h
        if v.text_tail and y + line_h <= bottom:
            p.text(v.text_tail, "small", pal.dim, (inner.x, y), max_w=inner.w)
            y += line_h
        return y

    def _preview_filled(self, p: "Painter", inner: pygame.Rect, y: int, v: PreviewView) -> None:
        """Title on top; facts and text packed against the bottom of the pane; the picture takes all the room between (its
        aspect kept). When the pane is short, lines are dropped (text first) so the picture keeps two fifths of the height."""
        pal, m = self.palette, p.m
        line_h = p.line_h("cell") + m.px(2)
        gap = m.px(6)
        room_lines = max(0, (inner.bottom - y - max(m.px(40), inner.h * 40 // 100)) // line_h)
        facts = list(v.info)[:room_lines]
        every = self._preview_text_lines(p, inner, v)
        allowed = max(0, room_lines - len(facts) - (1 if v.info else 0))
        tail = [v.text_tail] if v.text_tail and allowed >= 1 else []
        hidden = v.text_all and (len(every) > allowed - len(tail) or (not every and bool(v.text_hint)))
        text = ([v.text_hint] if v.text_hint and allowed >= 1 else []) if hidden else every[:allowed - len(tail)]
        quiet = len(text) if hidden else 0                      # how many leading lines are drawn as a hint (dim, small)
        if not hidden and text and len(every) > len(text):         # cut short: the last visible line says so
            text[-1] = text[-1].rstrip(" ,.·") + " …"
        text = text + ([] if hidden else tail)
        block_h = (len(facts) + len(text)) * line_h + (m.px(4) if facts and text else 0)
        top = inner.bottom - block_h
        room = pygame.Rect(inner.x, y, inner.w, max(1, top - y - (gap if block_h else 0)))
        if v.image is not None:
            p.image(v.image, room, fill=True)
        elif v.note:
            p.text(v.note, "small", pal.dim, room.center, anchor="center", max_w=inner.w)
        yy = self._preview_facts(p, inner, top, inner.bottom, facts)
        if facts and text:
            yy += m.px(4)
        for i, line in enumerate(text):
            if i < quiet or (tail and i == len(text) - 1):
                p.text(line, "small", pal.dim, (inner.x, yy), max_w=inner.w)
            else:
                p.text(line, "cell", pal.text, (inner.x, yy), max_w=inner.w)
            yy += line_h

    # --- home screen (launcher): a grid of applications
    def home_layout(self, m: Metrics) -> HomeLayout:
        """Cells of the grid, filling the space between the header and the footer."""
        margin, header, footer = m.px(self.margin_u), m.px(self.home_header_u), m.px(self.footer_u)
        w, h = m.width - 2 * margin, max(1, m.height - header - footer)
        cols = max(1, int(w // m.px(self.home_cell_u[0])))
        rows = max(1, int(h // m.px(self.home_cell_u[1])))
        return HomeLayout(cols, rows, margin, header, w // cols, h // rows)

    def paint_home_header(self, p: "Painter", rect: pygame.Rect, v: HomeHeaderView) -> None:
        """`rect` is the whole screen above the footer: the skin may also draw side panels."""
        raise NotImplementedError

    def paint_app(self, p: "Painter", rect: pygame.Rect, v: AppView) -> None:
        raise NotImplementedError

    def paint_load_line(self, p: "Painter", rect: pygame.Rect, fraction: float | None, t: float = 0.0) -> None:
        """A thin line for work in progress: filled up to `fraction`, or a dash sweeping along it when the total is unknown
        (`t` = seconds, only used then). Colours come from the palette, so every skin gets it."""
        pal = self.palette
        p.fill(rect, pal.line)
        if fraction is None:
            w = max(1, rect.w // 5)
            x = rect.x + int((t * 0.8 % 1.0) * (rect.w + w)) - w
            p.fill(pygame.Rect(x, rect.y, w, rect.h).clip(rect), pal.accent)
        else:
            p.fill(pygame.Rect(rect.x, rect.y, int(rect.w * min(1.0, max(0.0, fraction))), rect.h), pal.accent)

    def paint_progress(self, p: "Painter", rect: pygame.Rect, fraction: float, label: str) -> None:
        """Loading screen: a bar and what is being done."""
        pal, m = self.palette, p.m
        w, h = min(rect.w // 2, m.px(230)), m.px(5)
        bar = pygame.Rect(rect.centerx - w // 2, rect.centery, w, h)
        p.fill(bar, pal.line)
        if fraction > 0:
            p.fill(pygame.Rect(bar.x, bar.y, max(h, int(w * min(1.0, fraction))), h), pal.accent)
        p.text(label, "small", pal.dim, (rect.centerx, bar.bottom + m.px(14)), anchor="midtop")

    # --- data screens: charts and stat tiles (defaults on the palette; a skin may override them)
    def paint_chart(self, p: "Painter", rect: pygame.Rect, v: ChartView) -> None:
        from .charts import draw_chart
        draw_chart(p, self, rect, v)

    def paint_stat(self, p: "Painter", rect: pygame.Rect, v: StatView) -> None:
        from .charts import draw_stat
        draw_stat(p, self, rect, v)

    # --- layers (menus, help, shortcut editor): defaults built on the palette, skins override to differ
    def paint_panel(self, p: "Painter", rect: pygame.Rect, title: str) -> pygame.Rect:
        """Draw the panel; return the rectangle left for content."""
        pal, pad = self.palette, p.m.px(self.margin_u)
        p.fill(rect, pal.surface)
        p.border(rect, pal.line, 1.5)
        p.text(title, "title", pal.text, (rect.x + pad, rect.y + pad // 2), max_w=rect.w - 2 * pad)
        head = pad // 2 + p.line_h("title") + pad // 2
        p.hline(rect.x, rect.right, rect.y + head, pal.line, 1)
        return pygame.Rect(rect.x + pad // 2, rect.y + head + pad // 3, rect.w - pad, rect.h - head - pad // 2)

    def paint_menu_row(self, p: "Painter", rect: pygame.Rect, v: MenuRow) -> None:
        pal, pad = self.palette, p.m.px(self.margin_u)
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        if bg:
            p.fill(rect, bg)
        right = rect.right - pad
        if v.hint:
            right = p.text(v.hint, "cell", fg if v.focused else pal.dim, (right, rect.centery), anchor="midright").left - pad
        x = rect.x + pad
        if v.checked is not None:
            if v.checked:
                p.tick((x + p.m.px(5), rect.centery), p.m.px(5), fg)
            x += p.m.px(16)
        p.text(v.label, "body", fg, (x, rect.centery), anchor="midleft", bold=v.focused, max_w=right - x)

    def paint_help_row(self, p: "Painter", rect: pygame.Rect, v: HelpRow) -> None:
        pal, pad = self.palette, p.m.px(self.margin_u)
        if v.kind == "header":
            p.text(v.label.upper(), "label", pal.accent, (rect.x + pad, rect.centery), anchor="midleft", bold=True)
            return
        bg, fg = self.focus_colors() if v.focused else (None, pal.text)
        if bg:
            p.fill(rect, bg)
        keys = p.text(v.keys or "—", "cell", (fg if v.focused else pal.accent if v.customized else pal.dim),
                      (rect.right - pad, rect.centery), anchor="midright", max_w=rect.w // 2, bold=v.customized)
        p.text(v.label, "body", fg, (rect.x + pad, rect.centery), anchor="midleft", bold=v.focused,
               max_w=keys.left - rect.x - 2 * pad)

    def dialog_rect(self, m: Metrics, rows: int, extra_u: float = 0.0) -> pygame.Rect:
        """A compact centred panel for dialogs: title, `rows` rows and a few lines of text (`extra_u` more units)."""
        full = self.panel_rect(m)
        pad = m.px(self.margin_u)
        head = pad // 2 + m.px(self.type["title"].units * 1.4) + pad // 2
        h = min(full.h, head + pad + rows * m.px(self.layer_row_u) + m.px(extra_u))
        return pygame.Rect(full.x, (m.height - h) // 2, full.w, h)

    def paint_text_field(self, p: "Painter", rect: pygame.Rect, text: str, cursor: int, selection: tuple[int, int] | None,
                         error: bool = False) -> None:
        """A one-line input: border, selection highlight, caret."""
        pal, m = self.palette, p.m
        p.fill(rect, pal.bg)
        p.border(rect, pal.danger if error else pal.accent, 1.5)
        pad = m.px(8)
        x, cy = rect.x + pad, rect.centery
        inner = rect.w - 2 * pad
        shown, offset = text, 0
        if p.text_w(text, "body") > inner:  # scroll horizontally so that the caret stays visible
            while offset < cursor and p.text_w(text[offset:cursor], "body") > inner - m.px(10):
                offset += 1
            shown = text[offset:]
        if selection:
            a, b = max(selection[0] - offset, 0), max(selection[1] - offset, 0)
            xa, xb = x + p.text_w(shown[:a], "body"), x + p.text_w(shown[:b], "body")
            p.fill(pygame.Rect(xa, rect.y + m.px(3), max(1, min(xb, rect.right - pad) - xa), rect.h - m.px(6)), pal.accent)
        p.text(shown, "body", pal.text, (x, cy), anchor="midleft", max_w=inner)
        cx = x + p.text_w(shown[:cursor - offset], "body")
        if cx < rect.right - pad:
            p.fill(pygame.Rect(cx, rect.y + m.px(4), max(1, m.px(1.2)), rect.h - m.px(8)), pal.text if not selection else pal.on_accent)

    def viewer_bar_h(self, m: Metrics) -> int:
        return m.px(self.row_u * 0.8)

    def paint_viewer_bar(self, p: "Painter", rect: pygame.Rect, left: str, right: str, top: bool = True) -> None:
        """A thin bar over a picture or document: a name on the left, a position or zoom on the right."""
        pal, pad = self.palette, p.m.px(self.margin_u)
        p.fill(rect, pal.surface)
        (p.hline if top else p.hline)(rect.x, rect.right, rect.bottom - 1 if top else rect.y, pal.line)
        r = p.text(right, "small", pal.dim, (rect.right - pad, rect.centery), anchor="midright") if right else pygame.Rect(rect.right, 0, 0, 0)
        p.text(left, "label", pal.text, (rect.x + pad, rect.centery), anchor="midleft", max_w=max(1, rect.w - 3 * pad - r.w), mode="middle")

    def paint_viewer_info(self, p: "Painter", rect: pygame.Rect, rows: tuple) -> None:
        """A side panel of facts ((label, value), …) over a picture."""
        pal, m = self.palette, p.m
        p.fill(rect, pal.surface)
        p.vline(rect.x, rect.y, rect.bottom, pal.line)
        pad, y = m.px(self.margin_u), rect.y + m.px(self.margin_u) // 2
        line_h = p.line_h("cell") + m.px(4)
        for label, value in rows:
            if y + line_h > rect.bottom:
                break
            p.text(label, "small", pal.dim, (rect.x + pad, y), max_w=rect.w - 2 * pad)
            y += p.line_h("small") + m.px(1)
            p.text(value, "cell", pal.text, (rect.x + pad, y), max_w=rect.w - 2 * pad, mode="middle")
            y += line_h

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

    def paint_banner(self, p: "Painter", rect: pygame.Rect, text: str, active: bool) -> None:
        pal, pad = self.palette, p.m.px(self.margin_u)
        p.text(text, "small", pal.accent if active else pal.dim, (rect.x + pad, rect.centery), anchor="midleft", max_w=rect.w - 2 * pad)


# --- registry ------------------------------------------------------------------------------------
_REGISTRY: dict[str, type[Skin]] = {}
DEFAULT_SKIN = "silkscreen"


def register(cls: type[Skin]) -> type[Skin]:
    if not cls.key or not cls.variants or cls.default_variant not in cls.variants:
        raise ValueError(f"skin {cls.__name__}: needs key, variants and a default variant among them")
    _REGISTRY[cls.key] = cls
    return cls


def _load_builtin() -> None:
    from . import skins  # noqa: F401  (importing registers the built-in skins and the user's JSON ones)


def skin_keys() -> list[str]:
    _load_builtin()
    return list(_REGISTRY)


def skin_class(key: str) -> type[Skin]:
    _load_builtin()
    return _REGISTRY.get(key) or _REGISTRY[DEFAULT_SKIN]


def make_skin(key: str, variant: str | None = None) -> Skin:
    """An unknown skin or variant falls back to the default one: a stale setting never breaks the app."""
    return skin_class(key)(variant)


def next_variant(skin: Skin) -> str:
    names = list(skin.variants)
    return names[(names.index(skin.variant) + 1) % len(names)]


def next_skin_key(key: str) -> str:
    keys = skin_keys()
    return keys[(keys.index(key) + 1) % len(keys)] if key in keys else keys[0]
