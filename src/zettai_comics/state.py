"""The state of the shelf screen: what is shown, and where the focus is. Pure: no Pygame, unit-tested.

Zones: the "continue reading" row above the grid (library view only), the grid of the shelf, and, on wide screens, the rail
of views on the side. Left/right move along a row (left from the first column goes to the rail, right comes back), up/down
between rows and from one zone to the other; up/down in the rail change the view. A filter other than "all" hides the
continue row."""
from __future__ import annotations

from .catalogue import FILTERS, Entry, single_tag
from .collectionlist import CollectionList
from .tagbrowser import TagBrowser

VIEWS = ("library", "collections", "tags", "recent", "favourites")


class ShelfState:
    def __init__(self):
        self.entries: list[Entry] = []
        self.continuing: list[Entry] = []
        self.filter = "all"
        self.view = "library"
        self.tags: list[str] = []          # the tag filter: tag names, or `artist:*` (a whole namespace); all of them must match
        self.browser = TagBrowser()        # the Tags view, a two-level list instead of a grid of covers
        self.clist = CollectionList()      # the Collections view: the list of collections, until one is opened
        self.collection: int | None = None # the collection opened (its comics are the grid, in its own order)
        self.collection_name = ""
        self.grab: str | None = None       # the comic being moved inside a collection (path of its cover)
        self.selected: set[str] = set()    # tiles picked for an action on several (by the path of their cover)
        self.rail = False                  # set by the screen: the rail of views is shown (wide screens)
        self.zone = "grid"                 # "continue", "grid" or "rail"
        self.cursor = 0
        self.columns = 1                   # set by the screen from the window width
        self.scroll = 0                    # pixels scrolled, kept by the screen so the focus stays in view

    # --- data
    @property
    def is_list(self) -> bool:
        """The screen is a list (tags, collections), not a grid of covers."""
        return self.view == "tags" or (self.view == "collections" and self.collection is None)

    def reorder_scope(self) -> tuple[str, object] | None:
        """What the comics on screen may be reordered within: ("collection", id) inside a whole collection, ("tag", name) on the
        library filtered by exactly one tag; None anywhere else (a partial or mixed list cannot give the order of a whole)."""
        if self.filter != "all":
            return None
        if self.view == "collections" and self.collection is not None and not self.tags:
            return ("collection", self.collection)
        one = single_tag(self.tags)
        return ("tag", one) if self.view == "library" and one else None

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
        if self.is_list:
            return self._in_list(action, page_rows)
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

    def _in_list(self, action: str, page_rows: int) -> bool:
        """The Tags and Collections views are lists: up/down move, left goes up a level (then to the rail), Enter is the app's."""
        tags = self.view == "tags"
        if action == "nav.left":
            if not (tags and self.browser.back()) and self.rail:
                self.zone = "rail"
        else:
            (self.browser if tags else self.clist).move(action, max(1, page_rows * 3))
        return False

    def _in_rail(self, action: str) -> bool:
        if action in ("nav.up", "nav.down"):
            return self.step_view(1 if action == "nav.down" else -1)
        if action == "nav.right" and (self.entries or self.is_list):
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
        self.collection, self.collection_name, self.grab = None, "", None
        if self.zone == "continue":
            self.zone = "grid"

    # --- collections
    def open_collection(self, collection_id: int, name: str) -> None:
        self.collection, self.collection_name, self.cursor, self.scroll, self.zone = collection_id, name, 0, 0, "grid"
        self.selected.clear()

    def close_collection(self) -> None:
        self.collection, self.collection_name, self.grab, self.cursor, self.scroll = None, "", None, 0, 0
        self.selected.clear()

    def reorder_move(self, action: str) -> bool:
        """While a comic is grabbed in a collection: the arrows carry it along the grid (it swaps places with its neighbours).
        True when it moved. Only the order in memory changes; the app writes it when the comic is dropped."""
        if self.grab is None or not self.entries:
            return False
        i = next((k for k, e in enumerate(self.entries) if e.path == self.grab), None)
        if i is None:
            return False
        step = {"nav.left": -1, "nav.right": 1, "nav.up": -max(1, self.columns), "nav.down": max(1, self.columns)}.get(action)
        if step is None:
            return False
        j = min(max(i + step, 0), len(self.entries) - 1)
        if j == i:
            return False
        self.entries[i], self.entries[j] = self.entries[j], self.entries[i]
        self.cursor = j
        return True
