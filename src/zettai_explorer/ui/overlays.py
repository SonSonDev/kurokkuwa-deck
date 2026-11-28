"""Modal layers drawn over the browser: shortcut help, menus, the shortcut editor.

Each layer has a `context` (which shortcuts apply while it is open), `handle(action) -> "close" | None` and `draw`.
`wants_raw_keys` layers (the editor while capturing) receive chords directly through `raw_chord`.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import pygame

from ..keymap import Keymap, format_chord
from ..keymap_editor import GROUP_LABELS, KeymapEditor
from .draw import Painter
from .metrics import scroll_to
from .theme import mix

CLOSE = "close"


def _panel(p: Painter, title: str) -> tuple[pygame.Rect, int, int]:
    """Draw backdrop and panel; return (content rect, row height, visible rows)."""
    m, t = p.m, p.theme
    p.veil()
    margin = m.px(12)
    w = m.width - 2 * margin if m.size_class == "compact" else min(m.px(640), round(m.width * 0.9))
    h = m.height - 2 * margin
    rect = pygame.Rect((m.width - w) // 2, margin, w, h)
    p.rrect(rect, t.surface, border=t.surface2, radius=t.radius * 1.4)
    p.text(title, "title", t.text, (rect.x + margin * 1.5, rect.y + margin), bold=True, max_w=w - 3 * margin)
    head = margin * 2 + p.line_h("title")
    row_h = m.px(34)
    content = pygame.Rect(rect.x + margin, rect.y + head, w - 2 * margin, h - head - margin)
    return content, row_h, max(1, content.h // row_h)


def _scrollbar(p: Painter, content: pygame.Rect, top: int, visible: int, total: int) -> None:
    if total > visible:
        w, h = max(2, p.m.px(3)), max(p.m.px(20), content.h * visible // total)
        y = content.y + (content.h - h) * top // max(1, total - visible)
        p.rrect((content.right - w, y, w, h), mix(p.theme.surface, p.theme.dim, 0.7), radius=2)


class _Scroller:
    """Cursor and scroll position over a list of rows (shared by menus and the help)."""
    cursor = 0
    top = 0
    visible = 8
    total = 0

    def move(self, action: str) -> bool:
        step = {"nav.up": -1, "nav.down": 1, "nav.page_up": -self.visible, "nav.page_down": self.visible,
                "nav.first": -10 ** 9, "nav.last": 10 ** 9}.get(action)
        if step is None:
            return False
        self.cursor = min(max(self.cursor + step, 0), max(0, self.total - 1))
        return True


@dataclass(frozen=True)
class MenuItem:
    label: str
    hint: str = ""
    checked: bool | None = None  # None: no check mark
    run: Callable[[], None] | None = None


class MenuOverlay(_Scroller):
    context = "menu"
    wants_raw_keys = False

    def __init__(self, title: str, items: list[MenuItem]):
        self.title, self.items, self.total = title, items, len(items)
        self.after_close: Callable[[], None] | None = None  # run by the app once the menu is gone

    def handle(self, action: str) -> str | None:
        if self.move(action):
            return None
        if action == "nav.cancel":
            return CLOSE
        if action == "ui.confirm":
            self.after_close = self.items[self.cursor].run  # not run here: it must reach the layer below
            return CLOSE
        return None

    def draw(self, p: Painter) -> None:
        t = p.theme
        content, row_h, self.visible = _panel(p, self.title)
        self.top = scroll_to(self.top, self.cursor, self.visible, self.total)
        for i in range(self.visible):
            idx = self.top + i
            if idx >= self.total:
                break
            it = self.items[idx]
            r = pygame.Rect(content.x, content.y + i * row_h, content.w, row_h - p.m.px(3))
            if idx == self.cursor:
                p.rrect(r, t.surface2, border=t.accent, border_u=1.8)
            pad = p.m.px(14)
            mark = "✓ " if it.checked else "   " if it.checked is not None else ""
            right = p.text(it.hint, "small", t.dim, (r.right - pad, r.centery), anchor="midright") if it.hint else r
            p.text(mark + it.label, "body", t.text, (r.x + pad, r.centery), anchor="midleft",
                   bold=idx == self.cursor, max_w=right.left - r.x - 2 * pad)
        _scrollbar(p, content, self.top, self.visible, self.total)


class HelpOverlay(_Scroller):
    """Every shortcut that applies in `context`, grouped (own actions first, then the inherited ones)."""
    context = "help"
    wants_raw_keys = False

    def __init__(self, keymap: Keymap, for_context: str):
        self.rows: list[tuple[str, object]] = []
        last = None
        for action, keys in keymap.help_entries(for_context):
            if action.context != last:
                self.rows.append(("header", GROUP_LABELS.get(action.context, action.context)))
                last = action.context
            self.rows.append(("action", (action.label, keys)))
        self.total = len(self.rows)
        self.title = "Shortcuts"

    def move(self, action: str) -> bool:  # no cursor: the keys scroll the page
        step = {"nav.up": -1, "nav.down": 1, "nav.page_up": -self.visible, "nav.page_down": self.visible,
                "nav.first": -10 ** 9, "nav.last": 10 ** 9}.get(action)
        if step is None:
            return False
        self.top = min(max(self.top + step, 0), max(0, self.total - self.visible))
        return True

    def handle(self, action: str) -> str | None:
        if self.move(action):
            return None
        return CLOSE if action in ("nav.cancel", "ui.confirm_help") else None

    def draw(self, p: Painter) -> None:
        t = p.theme
        content, row_h, self.visible = _panel(p, self.title)
        self.top = min(self.top, max(0, self.total - self.visible))
        pad = p.m.px(14)
        for i in range(self.visible):
            idx = self.top + i
            if idx >= self.total:
                break
            kind, data = self.rows[idx]
            y = content.y + i * row_h + row_h // 2
            if kind == "header":
                p.text(str(data).upper(), "small", t.accent, (content.x + pad, y), anchor="midleft", bold=True)
                continue
            label, keys = data
            right = p.text("   ·   ".join(format_chord(k) for k in keys) or "—", "small", t.dim,
                           (content.right - pad, y), anchor="midright", max_w=content.w // 2)
            p.text(label, "body", t.text, (content.x + pad, y), anchor="midleft", max_w=right.left - content.x - 2 * pad)
        _scrollbar(p, content, self.top, self.visible, self.total)


class KeymapOverlay:
    context = "keymap"

    def __init__(self, editor: KeymapEditor):
        self.editor = editor
        self.top = 0
        self.visible = 8

    @property
    def wants_raw_keys(self) -> bool:
        return self.editor.wants_raw_keys

    def raw_chord(self, chord: str) -> None:
        self.editor.raw_chord(chord)

    def handle(self, action: str) -> str | None:
        ed = self.editor
        if action in ("nav.up", "nav.down"):
            ed.move(-1 if action == "nav.up" else 1)
        elif action in ("nav.page_up", "nav.page_down"):
            ed.move(-self.visible if action == "nav.page_up" else self.visible)
        elif action == "nav.first":
            ed.first()
        elif action == "nav.last":
            ed.last()
        elif action == "keymap.rebind":
            ed.begin_capture()
        elif action == "keymap.add":
            ed.begin_capture(add=True)
        elif action == "keymap.clear":
            ed.clear()
        elif action == "keymap.reset":
            ed.reset()
        elif action == "keymap.reset_all":
            ed.reset_all()
        elif action == "nav.cancel":
            return CLOSE
        return None

    def draw(self, p: Painter) -> None:
        t, ed = p.theme, self.editor
        content, row_h, visible = _panel(p, "Customize shortcuts")
        banner = ed.message or ("Press the new shortcut…  Esc cancels" if ed.mode == "capture" else "")
        if banner:
            content = pygame.Rect(content.x, content.y, content.w, content.h - row_h)
            p.text(banner, "small", t.accent if ed.mode != "browse" else t.dim,
                   (content.x + p.m.px(14), content.bottom + row_h // 2), anchor="midleft", max_w=content.w - p.m.px(28))
        # display rows: a header whenever the context changes, then the action
        rows: list[tuple[str, object]] = []
        last, cursor_row = None, 0
        for i, a in enumerate(ed.actions):
            if a.context != last:
                rows.append(("header", GROUP_LABELS.get(a.context, a.context)))
                last = a.context
            if i == ed.cursor:
                cursor_row = len(rows)
            rows.append(("action", a))
        self.visible = max(1, (content.h // row_h))
        self.top = scroll_to(self.top, cursor_row, self.visible, len(rows))
        pad = p.m.px(14)
        for i in range(self.visible):
            idx = self.top + i
            if idx >= len(rows):
                break
            kind, data = rows[idx]
            r = pygame.Rect(content.x, content.y + i * row_h, content.w, row_h - p.m.px(3))
            if kind == "header":
                p.text(str(data).upper(), "small", t.accent, (r.x + pad, r.centery), anchor="midleft", bold=True)
                continue
            on = idx == cursor_row
            if on:
                p.rrect(r, t.surface2, border=t.accent, border_u=1.8)
            keys = ed.keymap.keys_for(data.id)
            custom = ed.keymap.is_customized(data.id)
            shown = "   ·   ".join(format_chord(k) for k in keys) or "—"
            right = p.text(shown, "small", t.accent if custom else t.dim, (r.right - pad, r.centery), anchor="midright",
                           bold=custom, max_w=r.w // 2)
            p.text(data.label, "body", t.text, (r.x + pad, r.centery), anchor="midleft", bold=on,
                   max_w=right.left - r.x - 2 * pad)
        _scrollbar(p, content, self.top, self.visible, len(rows))
