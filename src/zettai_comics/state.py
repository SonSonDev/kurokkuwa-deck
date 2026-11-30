"""The state of the shelf screen: what is shown, and where the focus is. Pure: no Pygame, unit-tested.

Two zones: the "continue reading" row above, and the grid of the whole shelf below. Left/right move along a row, up/down
between rows and from one zone to the other; a filter other than "all" hides the continue row."""
from __future__ import annotations

from .catalogue import FILTERS, Entry


class ShelfState:
    def __init__(self):
        self.entries: list[Entry] = []
        self.continuing: list[Entry] = []
        self.filter = "all"
        self.zone = "grid"                 # "continue" or "grid"
        self.cursor = 0
        self.columns = 1                   # set by the screen from the window width
        self.scroll = 0                    # pixels scrolled, kept by the screen so the focus stays in view

    # --- data
    @property
    def row_visible(self) -> bool:
        return self.filter == "all" and bool(self.continuing)

    def set_data(self, entries: list[Entry], continuing: list[Entry]) -> None:
        """New data from the catalogue; the focus stays on the same comic when it is still there."""
        keep = self.current
        self.entries, self.continuing = entries, continuing
        if keep is not None and self._find(keep.path):
            return
        self.zone = "continue" if self.zone == "continue" and self.row_visible else "grid"
        self.cursor = min(self.cursor, max(0, len(self._items()) - 1))

    def _items(self) -> list[Entry]:
        return self.continuing if self.zone == "continue" and self.row_visible else self.entries

    def _find(self, path: str) -> bool:
        for zone, items in (("continue", self.continuing if self.row_visible else []), ("grid", self.entries)):
            for i, e in enumerate(items):
                if e.path == path and (zone == self.zone):
                    self.cursor = i
                    return True
        return False

    @property
    def current(self) -> Entry | None:
        items = self._items()
        return items[self.cursor] if 0 <= self.cursor < len(items) else None

    # --- moving
    def move(self, action: str, page_rows: int = 3) -> None:
        items, cols = self._items(), max(1, self.columns)
        if not items:
            return
        if self.zone == "continue" and not self.row_visible:
            self.zone = "grid"
        step = {"nav.left": -1, "nav.right": 1}.get(action)
        if step is not None:
            self.cursor = min(max(self.cursor + step, 0), len(items) - 1)
        elif action in ("nav.up", "nav.down", "nav.page_up", "nav.page_down"):
            self._vertical(action, cols, page_rows)
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = len(items) - 1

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

    # --- filter
    def step_filter(self, step: int) -> str:
        self.filter = FILTERS[(FILTERS.index(self.filter) + step) % len(FILTERS)]
        if not self.row_visible:
            self.zone = "grid"
        self.cursor = 0
        return self.filter
