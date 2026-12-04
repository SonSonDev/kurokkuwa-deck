"""The text and Markdown viewer: a scrolling, wrapped reading layer. Keys: the usual list movements, W wraps, Esc closes."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pygame

from kurokkuwa_core.formatting import format_size
from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.fonts import text_width
from kurokkuwa_ui.layers import CLOSE, _Scroller
from kurokkuwa_ui.painter import Painter

from .screen_menus import TextViewerMenu
from .reading import MdLine, TextFile, load_text, render_markdown, wrap_line

_MD_ROLES = {"h1": ("display", True), "h2": ("title", True), "h3": ("body", True), "text": ("body", False), "bullet": ("body", False),
             "number": ("body", False), "quote": ("body", False), "code": ("cell", False)}


class TextViewerLayer(TextViewerMenu, _Scroller):
    context = "reader"
    wants_raw_keys = False
    live = False

    def __init__(self, path: str, settings: Callable[[str], object], *, markdown: bool | None = None, on_edit: Callable[[str], None] | None = None):
        self.path, self.get, self.on_edit = Path(path), settings, on_edit
        self.file: TextFile = load_text(path)
        self.markdown = markdown if markdown is not None else self.path.suffix.lower() in (".md", ".markdown")
        self.wrap = bool(settings("text.wrap"))
        self.closed = False
        self.after_close = None
        self._rows: list[tuple[str, str, int, str]] | None = None     # (kind, text, indent in chars, marker)
        self._rows_key: tuple | None = None
        self.hscroll = 0

    # --- actions
    def handle(self, action: str) -> str | None:
        if action in ("nav.cancel", "reader.close"):
            return CLOSE
        if action == "reader.wrap":
            self.wrap = not self.wrap
            self._rows_key = None
            self.hscroll = 0
        elif action == "reader.edit" and self.on_edit and not self.file.binary and not self.file.truncated:
            self.on_edit(str(self.path))
            return CLOSE
        elif action == "nav.left" and not self.wrap:
            self.hscroll = max(0, self.hscroll - 1)
        elif action == "nav.right" and not self.wrap:
            self.hscroll += 1
        else:
            self.move(action)
        return None

    # --- layout of the text into display rows
    def _layout(self, p: Painter, width: int) -> list[tuple[str, str, int, str]]:
        key = (width, self.wrap, self.markdown, p.skin.key, p.m.u)
        if key == self._rows_key and self._rows is not None:
            return self._rows
        rows: list[tuple[str, str, int, str]] = []
        blocks = render_markdown(self.file.lines) if self.markdown else [MdLine("code", l) for l in self.file.lines]
        for b in blocks:
            role = _MD_ROLES.get(b.kind, ("body", False))
            font = p.font(role[0], role[1])
            indent_px = p.m.px(8) * b.indent + (p.m.px(10) if b.kind in ("bullet", "number", "quote") else 0)
            room = width - indent_px
            pieces = wrap_line(b.text, room, lambda s: text_width(font, s)) if self.wrap else [b.text]
            for i, piece in enumerate(pieces):
                rows.append((b.kind, piece, indent_px, b.marker if i == 0 else ""))
        self._rows, self._rows_key = rows, key
        return rows

    # --- drawing
    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        pal = skin.palette
        p.fill(p.rect, pal.bg)
        bar_h = skin.viewer_bar_h(m)
        pad = m.px(skin.margin_u)
        area = pygame.Rect(pad, bar_h + m.px(4), p.rect.w - 2 * pad, p.rect.h - 2 * bar_h - m.px(8))
        if self.file.error or self.file.binary:
            skin.paint_message(p, pygame.Rect(0, bar_h, p.rect.w, p.rect.h - 2 * bar_h),
                               tr("This file cannot be shown") if self.file.error else tr("This is not a text file"), self.file.error)
            rows = []
        else:
            rows = self._layout(p, area.w)
        heights = [self._row_h(p, k) for k, *_ in rows]
        # how many rows fit from `top`
        self.total = len(rows)
        self.cursor = min(self.cursor, max(0, self.total - 1))
        self.top = self.cursor
        y, shown = area.y, 0
        clip = p.surface.get_clip()
        p.surface.set_clip(area)
        for i in range(self.top, len(rows)):
            if y + heights[i] > area.bottom and shown:
                break
            self._draw_row(p, rows[i], pygame.Rect(area.x, y, area.w, heights[i]))
            y += heights[i]
            shown += 1
        p.surface.set_clip(clip)
        self.visible = max(1, shown)
        skin.paint_scrollbar(p, area, self.top, self.visible, self.total)
        right = f"{min(self.top + 1, self.total)}–{min(self.top + self.visible, self.total)} / {self.total}" if self.total else ""
        note = tr("first {size} only", size=format_size(len("".join(self.file.lines)))) if self.file.truncated else ""
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), self.path.name, right + (f"   ·   {note}" if note else ""))
        skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h), self._hint(), "", top=False)

    def _hint(self) -> str:
        edit = " · E edit" if self.on_edit else ""
        return tr("Up and Down read · W wrap{edit} · Esc closes", edit=edit)

    def _row_h(self, p: Painter, kind: str) -> int:
        role = _MD_ROLES.get(kind, ("body", False))[0]
        extra = {"h1": 8, "h2": 6, "h3": 3, "rule": 6}.get(kind, 2)
        return p.line_h(role if kind != "rule" else "small") + p.m.px(extra)

    def _draw_row(self, p: Painter, row, rect: pygame.Rect) -> None:
        kind, text, indent, marker = row
        pal = p.skin.palette
        role, bold = _MD_ROLES.get(kind, ("body", False))
        color = pal.dim if kind == "quote" else pal.accent if kind in ("h1", "h2") else pal.text
        x = rect.x + indent - (p.m.px(self.hscroll * 8) if (not self.wrap and kind == "code") else 0)
        y = rect.y + p.m.px(2)
        if kind == "rule":
            p.hline(rect.x, rect.right, rect.centery, pal.line)
            return
        if kind == "quote":
            p.vline(rect.x + p.m.px(3), rect.y, rect.bottom, pal.line, 2)
        if marker:
            p.text(marker, role, pal.dim, (x - p.m.px(10) if marker == "•" else x - p.m.px(14), y))
        p.text(text, role, color, (x, y), bold=bold)
