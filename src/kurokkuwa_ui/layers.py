"""Modal layers drawn over a screen: actions menu, shortcut help, shortcut editor. They only talk to the skin.

Each layer has a `context` (which shortcuts apply while it is open), `handle(action) -> "close" | None` and `draw`.
`wants_raw_keys` layers (the editor while capturing) receive chords directly through `raw_chord`.
A layer may set `after_close`: the application runs it once the layer is gone (so its action reaches the layer below).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.keymap import Keymap, format_chord
from kurokkuwa_core.keymap_editor import KeymapEditor

from .layerstack import CLOSE
from .metrics import scroll_to
from .painter import Painter
from .views import ChipsView, HelpRow, MenuRow

_STEPS = {"nav.up": -1, "nav.down": 1, "nav.scroll_up": -1, "nav.scroll_down": 1, "nav.first": -10 ** 9, "nav.last": 10 ** 9}


DRAWER_VEIL = 90              # out of 255: enough to set the drawer apart


def _layer_frame(p: Painter, title: str) -> tuple[pygame.Rect, int, int]:
    """Veil, panel and content area: (content rect, row height, rows that fit)."""
    skin = p.skin
    p.veil(skin.palette.bg)
    content = skin.paint_panel(p, skin.panel_rect(p.m), title)
    row_h = p.m.px(skin.layer_row_u)
    return content, row_h, max(1, content.h // row_h)


def _drawer_frame(p: Painter, title: str) -> tuple[pygame.Rect, int, int]:
    """A drawer at one side, the screen barely veiled beside it: menus act on what stays visible. (content, row height, rows)"""
    skin = p.skin
    p.veil(skin.palette.bg, DRAWER_VEIL)
    content = skin.paint_panel(p, skin.drawer_rect(p.m), title)
    row_h = p.m.px(skin.layer_row_u)
    return content, row_h, max(1, content.h // row_h)


def _page_frame(p: Painter, title: str) -> tuple[pygame.Rect, int, int]:
    """The whole window, nothing of the screen below: where one goes to configure. (content, row height, rows)"""
    skin = p.skin
    skin.paint_background(p)
    content = skin.paint_panel(p, p.rect.copy(), title)
    row_h = p.m.px(skin.layer_row_u)
    return content, row_h, max(1, content.h // row_h)


def _dialog_frame(p: Painter, title: str, rows: int) -> tuple[pygame.Rect, int]:
    """Veil and a compact panel for `rows` rows: (content rect, row height)."""
    skin = p.skin
    p.veil(skin.palette.bg)
    content = skin.paint_panel(p, skin.dialog_rect(p.m, rows), title)
    return content, p.m.px(skin.layer_row_u)


class _Scroller:
    """Cursor and scroll position over a list of rows. A layer may show a strip of chips (`strip()` returns what to draw, or
    None) above its rows."""
    cursor = 0
    top = 0
    visible = 8
    total = 0
    strip: Callable[[], ChipsView | None] | None = None

    def _under_strip(self, p: Painter, content: pygame.Rect, row_h: int) -> pygame.Rect:
        """Draw the strip at the top of `content`; the rest is what is left for the rows."""
        view = self.strip() if self.strip else None
        if view is None:
            return content
        p.skin.paint_chips(p, pygame.Rect(content.x, content.y, content.w, row_h), view)
        return pygame.Rect(content.x, content.y + row_h, content.w, content.h - row_h)

    def move(self, action: str) -> bool:
        step = _STEPS.get(action)
        if action == "nav.page_up":
            step = -self.visible
        elif action == "nav.page_down":
            step = self.visible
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
    mark: str = "tick"           # see MenuRow
    excluded: bool = False
    dim: bool = False


class MenuLayer(_Scroller):
    context = "menu"
    wants_raw_keys = False

    def __init__(self, title: str, items: list[MenuItem], cursor: int = 0, key: str = "", back: Callable[[], None] | None = None):
        """`key` identifies the menu in code (`title` is translated and shown). `back`, for a submenu, runs when the menu is
        cancelled (Esc goes back to the parent menu instead of closing everything)."""
        self.title, self.items, self.total, self.cursor, self.key = title, items, len(items), cursor, key
        self.after_close: Callable[[], None] | None = None
        self.back = back
        self.validate: Callable[[], None] | None = None     # a multiple choice: Ctrl+Enter (Start) finishes it from any row

    def handle(self, action: str) -> str | None:
        if self.move(action):
            return None
        if action == "nav.cancel":
            self.after_close = self.back
            return CLOSE
        if action == "ui.confirm":
            self.after_close = self.items[self.cursor].run  # not run here: it must reach the layer below
            return CLOSE
        if action == "ui.validate" and self.validate is not None:
            self.after_close = self.validate                # the same way: it reaches the layer below
            return CLOSE
        return None

    def draw(self, p: Painter) -> None:
        content, row_h, self.visible = _drawer_frame(p, self.title)
        content = self._under_strip(p, content, row_h)
        self.visible = max(1, content.h // row_h)
        self.top = scroll_to(self.top, self.cursor, self.visible, self.total)
        for i in range(self.visible):
            idx = self.top + i
            if idx >= self.total:
                break
            it = self.items[idx]
            p.skin.paint_menu_row(p, pygame.Rect(content.x, content.y + i * row_h, content.w, row_h),
                                  MenuRow(it.label, it.hint, it.checked, idx == self.cursor, it.mark, it.excluded, it.dim))
        p.skin.paint_scrollbar(p, content, self.top, self.visible, self.total)


class ActionListLayer(_Scroller):
    """A list the application fills and handles: rows come from `rows()`, every action that is not a movement goes to
    `on_action(action, cursor)` (return "close" to close the layer). Used for recents, hidden apps, gamepad setup…

    `banner()` is an optional line under the list; `raw=(wants, handler)` makes the layer read keys raw (capture)."""

    wants_raw_keys = False

    def __init__(self, title: str, context: str, rows: Callable[[], list[MenuRow]],
                 on_action: Callable[[str, int], str | None], banner: Callable[[], str | list[str]] | None = None,
                 raw: tuple[Callable[[], bool], Callable[[str], None]] | None = None, compact: bool = False,
                 menu: Callable[[], list[tuple[str, list[str]]]] | None = None,
                 strip: Callable[[], ChipsView | None] | None = None):
        """`compact`: a small centred dialog sized to its rows and text lines instead of the full-height panel."""
        self.strip = strip
        self.title, self.context, self._rows, self._on_action, self._banner, self._raw = title, context, rows, on_action, banner, raw
        self.compact = compact
        if menu:
            self.menu_sections = menu                   # a screen of its own: what the Actions menu offers over it
        self.after_close: Callable[[], None] | None = None
        self.closed = False

    @property
    def wants_raw_keys(self) -> bool:  # type: ignore[override]
        return bool(self._raw and self._raw[0]())

    def raw_chord(self, chord: str) -> None:
        if self._raw:
            self._raw[1](chord)

    def handle(self, action: str) -> str | None:
        self.total = len(self._rows())
        if self.move(action):
            return None
        return self._on_action(action, self.cursor)

    def draw(self, p: Painter) -> None:
        rows = self._rows()
        self.total = len(rows)
        self.cursor = min(self.cursor, max(0, self.total - 1))
        notes = self._banner() if self._banner else ""
        lines = [notes] if isinstance(notes, str) and notes else list(notes) if notes else []
        if self.compact:
            content, row_h = _dialog_frame(p, self.title, len(rows) + len(lines))
        else:
            content, row_h, _ = _layer_frame(p, self.title)
        if lines:
            for i, line in enumerate(lines):
                p.skin.paint_banner(p, pygame.Rect(content.x, content.bottom - (len(lines) - i) * row_h, content.w, row_h), line,
                                    self.wants_raw_keys or i == 0)
            content = pygame.Rect(content.x, content.y, content.w, content.h - len(lines) * row_h)
        content = self._under_strip(p, content, row_h)
        self.visible = max(1, content.h // row_h)
        self.top = scroll_to(self.top, self.cursor, self.visible, self.total)
        if not rows:
            p.skin.paint_message(p, content, tr("Nothing here"), "")
        for i in range(self.visible):
            idx = self.top + i
            if idx >= self.total:
                break
            p.skin.paint_menu_row(p, pygame.Rect(content.x, content.y + i * row_h, content.w, row_h),
                                  replace(rows[idx], focused=idx == self.cursor))
        p.skin.paint_scrollbar(p, content, self.top, self.visible, self.total)


class HelpLayer(_Scroller):
    """Every shortcut that applies in `for_context`, grouped (own actions first, then the inherited ones)."""
    context = "help"
    wants_raw_keys = False

    def __init__(self, keymap: Keymap, for_context: str, unavailable: tuple[str, ...] = ()):
        self.rows: list[HelpRow] = []
        last = None
        for action, keys in keymap.help_entries(for_context):
            if action.id in unavailable:
                continue
            if action.context != last:
                self.rows.append(HelpRow("header", keymap.contexts[action.context].title))
                last = action.context
            self.rows.append(HelpRow("action", action.title, "   ·   ".join(format_chord(k) for k in keys),
                                     keymap.is_customized(action.id)))
        self.total = len(self.rows)
        self.title = tr("Shortcuts")

    def move(self, action: str) -> bool:  # no cursor: the keys scroll the page
        step = _STEPS.get(action)
        if action == "nav.page_up":
            step = -self.visible
        elif action == "nav.page_down":
            step = self.visible
        if step is None:
            return False
        self.top = min(max(self.top + step, 0), max(0, self.total - self.visible))
        return True

    def handle(self, action: str) -> str | None:
        if self.move(action):
            return None
        return CLOSE if action in ("nav.cancel", "ui.confirm_help") else None

    def draw(self, p: Painter) -> None:
        content, row_h, self.visible = _layer_frame(p, self.title)
        self.top = min(self.top, max(0, self.total - self.visible))
        for i in range(self.visible):
            idx = self.top + i
            if idx >= self.total:
                break
            p.skin.paint_help_row(p, pygame.Rect(content.x, content.y + i * row_h, content.w, row_h), self.rows[idx])
        p.skin.paint_scrollbar(p, content, self.top, self.visible, self.total)


class KeymapLayer:
    context = "keymap"

    def __init__(self, editor: KeymapEditor):
        self.editor = editor
        self.top = 0
        self.visible = 8
        self.after_close = None

    @property
    def wants_raw_keys(self) -> bool:
        return self.editor.wants_raw_keys

    def raw_chord(self, chord: str) -> None:
        self.editor.raw_chord(chord)

    def handle(self, action: str) -> str | None:
        ed = self.editor
        if action in ("nav.up", "nav.down", "nav.scroll_up", "nav.scroll_down"):
            ed.move(-1 if action in ("nav.up", "nav.scroll_up") else 1)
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
        ed, skin = self.editor, p.skin
        content, row_h, _ = _layer_frame(p, tr("Customize shortcuts"))
        banner = ed.message or (tr("Press the new shortcut…  Esc cancels") if ed.mode == "capture" else "")
        if banner:
            skin.paint_banner(p, pygame.Rect(content.x, content.bottom - row_h, content.w, row_h), banner, ed.mode != "browse")
            content = pygame.Rect(content.x, content.y, content.w, content.h - row_h)
        rows: list[HelpRow] = []
        last, cursor_row = None, 0
        for i, a in enumerate(ed.actions):
            if a.context != last:
                rows.append(HelpRow("header", ed.group_label(a.context)))
                last = a.context
            if i == ed.cursor:
                cursor_row = len(rows)
            keys = "   ·   ".join(format_chord(k) for k in ed.keymap.keys_for(a.id))
            rows.append(HelpRow("action", a.title, keys, ed.keymap.is_customized(a.id), i == ed.cursor))
        self.visible = max(1, content.h // row_h)
        self.top = scroll_to(self.top, cursor_row, self.visible, len(rows))
        for i in range(self.visible):
            idx = self.top + i
            if idx >= len(rows):
                break
            skin.paint_help_row(p, pygame.Rect(content.x, content.y + i * row_h, content.w, row_h), rows[idx])
        skin.paint_scrollbar(p, content, self.top, self.visible, len(rows))
