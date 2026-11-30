"""The state of the shelf screen: what is shown, and where the focus is. Pure: no Pygame, unit-tested.

Zones: the "continue reading" row above the grid (library view only), the grid of the shelf, and, on wide screens, the rail
of views on the side. Left/right move along a row (left from the first column goes to the rail, right comes back), up/down
between rows and from one zone to the other; up/down in the rail change the view. A filter other than "all" hides the
continue row."""
from __future__ import annotations

from .catalogue import FILTERS, Entry
from .tagbrowser import TagBrowser

VIEWS = ("library", "tags", "recent", "favourites")


class ShelfState:
    def __init__(self):
        self.entries: list[Entry] = []
        self.continuing: list[Entry] = []
        self.filter = "all"
        self.view = "library"
        self.tags: list[str] = []          # the tag filter: tag names, or `artist:*` (a whole namespace); all of them must match
        self.browser = TagBrowser()        # the Tags view, a two-level list instead of a grid of covers
        self.selected: set[str] = set()    # tiles picked for an action on several (by the path of their cover)
        self.rail = False                  # set by the screen: the rail of views is shown (wide screens)
        self.zone = "grid"                 # "continue", "grid" or "rail"
        self.cursor = 0
        self.columns = 1                   # set by the screen from the window width
        self.scroll = 0                    # pixels scrolled, kept by the screen so the focus stays in view

    # --- data
    @property
    def row_visible(self) -> bool:
        return self.filter == "all" and bool(self.continuing) and self.view == "library"

    def set_data(self, entries: list, continuing: list[Entry]) -> None:
        """New data from the catalogue; the focus stays on the same comic when it is still there."""
        keep = self.current
        self.entries, self.continuing = entries, continuing
        if self.zone == "continue" and not self.row_visible:
            self.zone = "grid"
        if self.zone == "rail" or (keep is not None and self._find(keep.path)):
            return
        self.cursor = min(self.cursor, max(0, len(self._items()) - 1))

    def _items(self) -> list:
        return self.continuing if self.zone == "continue" and self.row_visible else self.entries

    def _find(self, path: str) -> bool:
        for i, e in enumerate(self._items()):
            if e.path == path:
                self.cursor = i
                return True
        return False

    @property
    def current(self):
        if self.zone == "rail":
            return None
        items = self._items()
        return items[self.cursor] if 0 <= self.cursor < len(items) else None

    # --- moving
    def move(self, action: str, page_rows: int = 3) -> bool:
        """Move the focus; True when the view changed (the app reads the new one)."""
        if self.zone == "rail":
            return self._in_rail(action)
        if self.view == "tags":
            return self._in_tags(action, page_rows)
        items, cols = self._items(), max(1, self.columns)
        if not items:
            return False
        step = {"nav.left": -1, "nav.right": 1}.get(action)
        if step is not None:
            if step < 0 and self.rail and self.cursor % cols == 0 and self.zone == "grid":
                self.zone = "rail"
            else:
                self.cursor = min(max(self.cursor + step, 0), len(items) - 1)
        elif action in ("nav.up", "nav.down", "nav.page_up", "nav.page_down"):
            self._vertical(action, cols, page_rows)
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = len(items) - 1
        return False

    def _in_tags(self, action: str, page_rows: int) -> bool:
        """The Tags view is a list: up/down move, left goes up a level (then to the rail), Enter is handled by the app."""
        if action == "nav.left":
            if not self.browser.back() and self.rail:
                self.zone = "rail"
        else:
            self.browser.move(action, max(1, page_rows * 3))
        return False

    def _in_rail(self, action: str) -> bool:
        if action in ("nav.up", "nav.down"):
            return self.step_view(1 if action == "nav.down" else -1)
        if action == "nav.right" and (self.entries or self.view == "tags"):
            self.zone, self.cursor = "grid", 0
        return False

    def _vertical(self, action: str, cols: int, page_rows: int) -> None:
        up = action in ("nav.up", "nav.page_up")
        rows = 1 if action in ("nav.up", "nav.down") else page_rows
        if self.zone == "continue":
            if not up and self.entries:
                self.zone, self.cursor = "grid", min(self.cursor, len(self.entries) - 1, cols - 1)
            return
        target = self.cursor + (-1 if up else 1) * rows * cols
        if target < 0:
            if self.row_visible and self.cursor < cols:
                self.zone, self.cursor = "continue", min(self.cursor, len(self.continuing) - 1)
            else:
                self.cursor = self.cursor % cols if up else self.cursor
        elif target >= len(self.entries):
            last_row_start = ((len(self.entries) - 1) // cols) * cols
            if self.cursor < last_row_start:                        # a short last row: land on its last cover
                self.cursor = len(self.entries) - 1
        else:
            self.cursor = target

    # --- filter and views
    def step_filter(self, step: int) -> str:
        self.filter = FILTERS[(FILTERS.index(self.filter) + step) % len(FILTERS)]
        if not self.row_visible and self.zone == "continue":
            self.zone = "grid"
        self.cursor = 0
        self.scroll = 0
        return self.filter

    def step_view(self, step: int) -> bool:
        """Next or previous view (the rail, or the V key)."""
        self.show_view(VIEWS[(VIEWS.index(self.view) + step) % len(VIEWS)])
        return True

    def show_view(self, view: str) -> None:
        self.view, self.cursor, self.scroll = view, 0, 0
        self.selected.clear()
        if self.zone == "continue":
            self.zone = "grid"
