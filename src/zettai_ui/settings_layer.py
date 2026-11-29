"""The settings screen, generated from the registry (zettai_core.settings_schema): groups, then the settings of a group.

Readability rules the screen follows: groups are listed under their category's heading; a group lists its basic settings
first (under section headings when it has sections) and "Advanced" headings after; the value
is on the right (in the accent colour when it differs from the default); the two lines under the list always explain
the selected row (what it does, then what the current option means or what the default is); Left/Right change a value,
Enter cycles it or opens a sub-screen, R restores the default of one setting, Ctrl+Shift+R the whole group.
"""
from __future__ import annotations

from collections.abc import Callable

import pygame

from zettai_core.i18n import N_, tr, tr_var
from zettai_core.settings_schema import REGISTRY, Registry, Setting
from zettai_core.settings_store import SettingsStore

from .layers import CLOSE, _layer_frame, _STEPS
from .metrics import scroll_to
from .painter import Painter
from .views import HelpRow

HEADING_SCALE = 0.62   # a heading is this share of a setting's height
HANDLED_SETTING_ACTIONS = frozenset({"trackball.test", "gallery.clear_cache"})  # action rows the apps know how to run


def value_text(s: Setting, value) -> str:
    if s.kind == "toggle":
        return tr("On") if value else tr("Off")
    if s.kind == "choice":
        return next(c.title for c in s.choices if c.value == value)
    if s.kind == "number":
        return f"{value} {tr_var(s.unit)}".strip()
    return "›"


class SettingsLayer:
    context = "settings"
    wants_raw_keys = False
    live = False

    def __init__(self, store: SettingsStore, run_action: Callable[[str], None] = lambda a: None, registry: Registry = REGISTRY):
        self.store, self.registry, self._run = store, registry, run_action
        self.after_close: Callable[[], None] | None = None
        self.group: str | None = None      # None: the list of groups
        self.cursor = {"": 0}              # remembered cursor per level
        self.top = 0

    # --- what is shown
    def _entries(self) -> list[tuple[HelpRow, Setting | None, str]]:
        """(row, setting or None for a header/group, group key) for the current level."""
        if self.group is None:
            out = []
            for _, label, groups in self.registry.categories():
                out.append((HelpRow("header", tr_var(label)), None, ""))
                for g in groups:
                    changed = self.store.changed_count(g.key)
                    out.append((HelpRow("action", g.title, tr("{n} changed", n=changed) if changed else "›", changed > 0), None, g.key))
            return out
        out = []
        for advanced in (False, True):
            for section, items in self.registry.sections(self.group, advanced=advanced):
                heading = self._heading(section, advanced)
                if heading:
                    out.append((HelpRow("header", heading), None, ""))
                out += [(HelpRow("action", s.title, value_text(s, self.store.get(s.key)), not self.store.is_default(s.key)
                                 if s.kind != "action" else False), s, self.group) for s in items]
        return out

    @staticmethod
    def _heading(section: str, advanced: bool) -> str:
        """The heading above a block of settings: its section, "Advanced", or "Advanced · section"."""
        title = tr_var(section) if section else ""
        if advanced:
            return tr("Advanced · {section}", section=title) if title else tr("Advanced")
        return title

    def _selectable(self) -> list[int]:
        return [i for i, (row, _, _) in enumerate(self._entries()) if row.kind == "action"]

    def _level(self) -> str:
        return self.group or ""

    def _current(self) -> tuple[int, Setting | None, str] | None:
        entries, sel = self._entries(), self._selectable()
        if not sel:
            return None
        idx = sel[min(self.cursor.get(self._level(), 0), len(sel) - 1)]
        return idx, entries[idx][1], entries[idx][2]

    # --- keys
    def _move(self, delta: int) -> None:
        sel = self._selectable()
        lvl = self._level()
        self.cursor[lvl] = min(max(self.cursor.get(lvl, 0) + delta, 0), max(0, len(sel) - 1))

    def _change(self, s: Setting, direction: int) -> None:
        value = self.store.get(s.key)
        if s.kind == "toggle":
            self.store.set(s.key, not value)
        elif s.kind == "choice":
            values = [c.value for c in s.choices]
            self.store.set(s.key, values[(values.index(value) + direction) % len(values)])
        elif s.kind == "number":
            nxt = value + direction * s.step
            self.store.set(s.key, nxt if s.minimum <= nxt <= s.maximum else (s.minimum if direction > 0 else s.maximum))

    def handle(self, action: str) -> str | None:
        step = {**_STEPS, "nav.scroll_up": -1, "nav.scroll_down": 1, "nav.page_up": -6, "nav.page_down": 6}.get(action)
        if step is not None:
            self._move(step)
            return None
        cur = self._current()
        if action == "nav.cancel":
            if self.group is not None:
                self.group = None
                return None
            return CLOSE
        if cur is None:
            return None
        _, setting, group = cur
        if action in ("nav.left", "nav.right") and setting and setting.kind != "action":
            self._change(setting, -1 if action == "nav.left" else 1)
        elif action == "settings.activate":
            if setting is None:
                self.group = group
            elif setting.kind == "action":
                self._run(setting.action)
            else:
                self._change(setting, 1)
        elif action == "settings.reset" and setting and setting.kind != "action":
            self.store.reset(setting.key)
        elif action == "settings.reset_group":
            self.store.reset_group(group)
        return None

    # --- drawing
    def _notes(self) -> tuple[str, str]:
        cur = self._current()
        if cur is None:
            return "", ""
        _, s, group = cur
        if s is None:
            return self.registry.groups[group].description, ""
        second = ""
        if s.kind == "choice":
            c = next(c for c in s.choices if c.value == self.store.get(s.key))
            second = f"{c.title}: {c.explanation}"
        elif s.kind == "number":
            second = tr("From {low} to {high} {unit}", low=int(s.minimum), high=int(s.maximum), unit=tr_var(s.unit))
        if s.kind != "action" and not self.store.is_default(s.key):
            default = value_text(s, s.default)
            second = (second + "  ·  " if second else "") + tr("Default: {value}", value=default)
        return s.description, second

    def draw(self, p: Painter) -> None:
        title = tr("Settings") + (" · " + self.registry.groups[self.group].title if self.group else "")
        content, row_h, _ = _layer_frame(p, title)
        first, second = self._notes()
        notes = pygame.Rect(content.x, content.bottom - 2 * row_h, content.w, 2 * row_h)
        p.skin.paint_banner(p, pygame.Rect(notes.x, notes.y, notes.w, row_h), first, True)
        p.skin.paint_banner(p, pygame.Rect(notes.x, notes.y + row_h, notes.w, row_h), second, False)
        content = pygame.Rect(content.x, content.y, content.w, content.h - 2 * row_h)
        entries = self._entries()
        cur = self._current()
        cursor_row = cur[0] if cur else 0
        # Headings are slimmer than settings, so they cost little room: rows have two heights and the scrolling is by height.
        heights = [round(row_h * HEADING_SCALE) if e[0].kind == "header" else row_h for e in entries]
        # the heading above the first setting of a section is brought into view with it
        anchor = cursor_row - 1 if cursor_row > 0 and entries[cursor_row - 1][0].kind == "header" else cursor_row
        self.top = max(0, min(self.top, anchor, len(entries) - 1))
        while self.top < anchor and sum(heights[self.top:cursor_row + 1]) > content.h:
            self.top += 1
        y, visible = content.y, 0
        for idx in range(self.top, len(entries)):
            if y + heights[idx] > content.bottom and visible:
                break
            row = entries[idx][0]
            if idx == cursor_row and row.kind == "action":
                row = HelpRow(row.kind, row.label, row.keys, row.customized, True)
            p.skin.paint_help_row(p, pygame.Rect(content.x, y, content.w, heights[idx]), row)
            y += heights[idx]
            visible += 1
        p.skin.paint_scrollbar(p, content, self.top, visible, len(entries))
