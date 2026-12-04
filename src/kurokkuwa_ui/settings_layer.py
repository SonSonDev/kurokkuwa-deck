"""The settings screen, generated from the registry (kurokkuwa_core.settings_schema): groups, then the settings of a group.

A wide window shows two columns, the groups on the left and the settings of the one under the cursor on the right; a
narrow one (a turned view) shows one level at a time. The groups of the running app come first, then those every app
shares, then the others'. An action row is shown only where the app can run it now.

Readability rules the screen follows: groups are listed under their category's heading; a group lists its basic settings
first (under section headings when it has sections) and "Advanced" headings after; the value
is on the right (in the accent colour when it differs from the default); the two lines under the list always explain
the selected row (what it does, then what the current option means or what the default is); Left/Right change a value,
Enter cycles it or opens a sub-screen, R restores the default of one setting, Ctrl+Shift+R the whole group.
"""
from __future__ import annotations

from collections.abc import Callable

import pygame

from kurokkuwa_core.i18n import tr, tr_var
from kurokkuwa_core.settings_schema import REGISTRY, Registry, Setting
from kurokkuwa_core.settings_store import SettingsStore

from .layers import CLOSE, _page_frame, _STEPS
from .painter import Painter
from .views import HelpRow

HEADING_SCALE = 0.62   # a heading is this share of a setting's height
HANDLED_SETTING_ACTIONS = frozenset({     # action rows some app knows how to run (see `AppShell.settings_actions`)
    "app.look", "app.size", "app.keymap", "trackball.test", "gallery.clear_cache", "browser.excluded", "library.export",
    "library.import", "library.tidy", "shelf.folders", "items.server", "items.logout", "home.pad", "home.reset_order",
    "vault.code"})
TWO_COLUMNS_U = 520     # a window narrower than this shows one level at a time
LEFT_SHARE = 0.36
SHARED_CATEGORIES = ("general", "controls")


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

    def __init__(self, store: SettingsStore, run_action: Callable[[str], None] = lambda a: None, registry: Registry = REGISTRY, *,
                 can_run: Callable[[str], bool] = lambda a: True, own: tuple[str, ...] = (), own_title: str = "",
                 hidden: Callable[[str], bool] = lambda g: False):
        """`own` are the groups of the running app, listed first under `own_title`; `can_run` hides the other action rows,
        `hidden` whole groups."""
        self.store, self.registry, self._run = store, registry, run_action
        self._can_run, self.own, self.own_title = can_run, own, own_title
        self._hidden = hidden
        self.after_close: Callable[[], None] | None = None
        self.group: str | None = None      # None: the list of groups
        self.cursor = {"": 0}              # remembered cursor per level
        self.tops: dict[str, int] = {}     # and first row shown

    # --- what is shown
    @property
    def top(self) -> int:
        return self.tops.get(self._level(), 0)

    def _blocks(self) -> list[tuple[str, list]]:
        """The groups as (heading, groups)."""
        cats = self.registry.categories()
        if not self.own:
            return [(tr_var(label), groups) for _, label, groups in cats]
        listed = {g.key: g for _, _, groups in cats for g in groups}
        blocks = [(self.own_title, [listed[k] for k in self.own if k in listed])]
        blocks += [(tr_var(label), [g for g in groups if g.key not in self.own]) for key, label, groups in cats if key in SHARED_CATEGORIES]
        others = [g for key, _, groups in cats if key not in SHARED_CATEGORIES for g in groups if g.key not in self.own]
        return blocks + [(tr("Other apps"), others)]

    def _group_list(self, short: bool = False) -> list[tuple[HelpRow, Setting | None, str]]:
        """`short`: a narrow column, where the number of changed settings stands alone."""
        out = []
        for heading, groups in self._blocks():
            groups = [g for g in groups if not self._hidden(g.key)]
            if groups:
                out.append((HelpRow("header", heading), None, ""))
            for g in groups:
                changed = self.store.changed_count(g.key)
                note = str(changed) if short else tr("{n} changed", n=changed)
                out.append((HelpRow("action", g.title, note if changed else "›", changed > 0), None, g.key))
        return out

    def _group_entries(self, group: str) -> list[tuple[HelpRow, Setting | None, str]]:
        out = []
        for advanced in (False, True):
            for section, items in self.registry.sections(group, advanced=advanced):
                items = [s for s in items if s.kind != "action" or self._can_run(s.action)]
                heading = self._heading(section, advanced) if items else ""
                if heading:
                    out.append((HelpRow("header", heading), None, ""))
                out += [(HelpRow("action", s.title, value_text(s, self.store.get(s.key)), not self.store.is_default(s.key)
                                 if s.kind != "action" else False), s, group) for s in items]
        return out

    def _entries(self) -> list[tuple[HelpRow, Setting | None, str]]:
        """(row, setting or None for a header/group, group key) for the current level."""
        return self._group_list() if self.group is None else self._group_entries(self.group)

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
        if action == "nav.right" and setting is None:
            self.group = group                                  # into the right column
        elif action in ("nav.left", "nav.right") and setting and setting.kind != "action":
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
        content, row_h, _ = _page_frame(p, title)
        first, second = self._notes()
        notes = pygame.Rect(content.x, content.bottom - 2 * row_h, content.w, 2 * row_h)
        p.skin.paint_banner(p, pygame.Rect(notes.x, notes.y, notes.w, row_h), first, True)
        p.skin.paint_banner(p, pygame.Rect(notes.x, notes.y + row_h, notes.w, row_h), second, False)
        content = pygame.Rect(content.x, content.y, content.w, content.h - 2 * row_h)
        cur = self._current()
        cursor_row = cur[0] if cur else 0
        if p.m.width_u < TWO_COLUMNS_U:
            self._draw_list(p, content, row_h, self._entries(), self._level(), cursor_row)
            return
        gap = p.m.px(p.skin.margin_u) // 2
        left = pygame.Rect(content.x, content.y, round(content.w * LEFT_SHARE), content.h)
        right = pygame.Rect(left.right + gap, content.y, content.right - left.right - gap, content.h)
        groups = self._group_list(short=True)
        if self.group is None:
            self._draw_list(p, left, row_h, groups, "", cursor_row)
            if cur:                                             # a preview of the group under the cursor
                self._draw_list(p, right, row_h, self._group_entries(cur[2]), cur[2], None)
        else:
            here = next(i for i, (row, _, key) in enumerate(groups) if key == self.group)
            self._draw_list(p, left, row_h, groups, "", here, focused=False)
            self._draw_list(p, right, row_h, self._entries(), self.group, cursor_row)
        p.vline(left.right + gap // 2, content.y, content.bottom, p.skin.palette.line, 1)

    def _draw_list(self, p: Painter, area: pygame.Rect, row_h: int, entries: list, level: str, cursor_row: int | None, *,
                   focused: bool = True) -> None:
        """One list of rows, scrolled so that `cursor_row` is seen. Not `focused`: that row only gets a mark at its edge.
        No `cursor_row`: a preview from the top, which leaves the remembered scrolling alone."""
        # Headings are slimmer than settings, so they cost little room: rows have two heights and the scrolling is by height.
        heights = [round(row_h * HEADING_SCALE) if e[0].kind == "header" else row_h for e in entries]
        top = 0
        if cursor_row is not None:
            # the heading above the first setting of a section is brought into view with it
            anchor = cursor_row - 1 if cursor_row > 0 and entries[cursor_row - 1][0].kind == "header" else cursor_row
            top = max(0, min(self.tops.get(level, 0), anchor, len(entries) - 1))
            while top < anchor and sum(heights[top:cursor_row + 1]) > area.h:
                top += 1
            self.tops[level] = top
        y, visible = area.y, 0
        for idx in range(top, len(entries)):
            if y + heights[idx] > area.bottom and visible:
                break
            row, rect = entries[idx][0], pygame.Rect(area.x, y, area.w, heights[idx])
            if focused and idx == cursor_row and row.kind == "action":
                row = HelpRow(row.kind, row.label, row.keys, row.customized, True)
            p.skin.paint_help_row(p, rect, row)
            if not focused and idx == cursor_row:
                p.fill(pygame.Rect(rect.x, rect.y, p.m.px(3), rect.h), p.skin.palette.accent)
            y += heights[idx]
            visible += 1
        p.skin.paint_scrollbar(p, area, top, visible, len(entries))
