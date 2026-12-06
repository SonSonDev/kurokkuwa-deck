"""The state of the shelf screen: what is shown, and where the focus is. Pure: no Pygame, unit-tested.

Two zones. On wide screens the **menu** (the rail of views, on the left) holds the focus first: up and down choose a view and
the grid beside it shows that view as a preview. A or right enters the grid; **only B or Escape leaves it** (left never does, so
nobody walks out of the grid or into the menu by accident). On narrow screens there is no menu on screen: V cycles the views."""
from __future__ import annotations

from .catalogue import FILTERS, Entry, single_tag
from .collectionlist import CollectionList
from .tagbrowser import TagBrowser

VIEWS = ("continue", "library", "collections", "tags", "recent", "favourites")


class ShelfState:
    def __init__(self):
        self.entries: list[Entry] = []
        self.filter = "all"
        self.view = "library"
        self.tags: list[str] = []          # the tag filter: tag names, or `artist:*` (a whole namespace); all of them must match
        self.browser = TagBrowser()        # the Tags view, a two-level list instead of a grid of covers
        self.clist = CollectionList()      # the Collections view: the list of collections, until one is opened
        self.collection: int | None = None # the collection opened (its comics are the grid, in its own order)
        self.collection_name = ""
        self.grab: str | None = None       # the comic being moved inside a collection (path of its cover)
        self.selected: set[str] = set()    # tiles picked for an action on several (by the path of their cover)
        self.rail = False                  # set by the screen: the menu of views is on screen (wide windows)
        self.zone = "grid"                 # "rail" (the menu) or "grid" (what the view shows)
        self.cursor = 0
        self.columns = 1                   # set by the screen from the window width
        self.scroll = 0                    # pixels scrolled, kept by the screen so the focus stays in view

    def focus_menu(self) -> None:
        """Start on the menu (the app asks when it starts; the screen takes the focus back if there is no menu on screen)."""
        self.zone = "rail"

    def sync_rail(self, visible: bool) -> None:
        """The screen tells whether the menu fits: without it the focus can only be on the grid."""
        self.rail = visible
        if not visible and self.zone == "rail":
            self.zone = "grid"

    # --- data
    @property
    def is_list(self) -> bool:
        """The screen is a list (tags, collections), not a grid of covers."""
        return (self.view == "tags" and not self.browser.results) or (self.view == "collections" and self.collection is None)

    def reorder_scope(self) -> tuple[str, object] | None:
        """What the comics on screen may be reordered within: ("collection", id) inside a whole collection, ("tag", name) on the
        library filtered by exactly one tag; None anywhere else (a partial or mixed list cannot give the order of a whole)."""
        if self.filter != "all":
            return None
        if self.view == "collections" and self.collection is not None and not self.tags:
            return ("collection", self.collection)
        one = single_tag(self.tags)
        return ("tag", one) if self.view == "library" and one else None

    def set_data(self, entries: list) -> None:
        """New data from the catalogue; the focus stays on the same comic when it is still there."""
        keep = self.current
        self.entries = entries
        if self.zone == "rail" or (keep is not None and self._find(keep.path)):
            return
        self.cursor = min(self.cursor, max(0, len(self.entries) - 1))

    def _find(self, path: str) -> bool:
        for i, e in enumerate(self.entries):
            if e.path == path:
                self.cursor = i
                return True
        return False

    @property
    def current(self):
        if self.zone == "rail":
            return None
        return self.entries[self.cursor] if 0 <= self.cursor < len(self.entries) else None

    # --- moving
    def move(self, action: str, page_rows: int = 3) -> bool:
        """Move the focus; True when the view changed (the app reads the new one)."""
        if self.zone == "rail":
            return self._in_rail(action)
        if self.is_list:
            return self._in_list(action, page_rows)
        items, cols = self.entries, max(1, self.columns)
        if not items:
            return False
        step = {"nav.left": -1, "nav.right": 1}.get(action)
        if step is not None:
            self.cursor = min(max(self.cursor + step, 0), len(items) - 1)       # left stops at the first cover: it never leaves the grid
        elif action in ("nav.up", "nav.down", "nav.page_up", "nav.page_down"):
            self._vertical(action, cols, page_rows)
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = len(items) - 1
        return False

    def _in_list(self, action: str, page_rows: int) -> bool:
        """The Tags and Collections views are lists: up and down move; going up a level, or out, is for B and Escape alone."""
        if action in ("nav.left", "nav.right"):
            if self.view == "tags":
                self.browser.step_space(1 if action == "nav.right" else -1)     # the strip of namespaces
            return False
        (self.browser if self.view == "tags" else self.clist).move(action, max(1, page_rows * 3))
        return False

    def _in_rail(self, action: str) -> bool:
        if action in ("nav.up", "nav.down"):
            return self.step_view(1 if action == "nav.down" else -1)
        if action == "nav.right":
            self.enter_grid()
        return False

    def enter_grid(self) -> bool:
        """From the menu into what the view shows (A or right); nothing to enter when the view is empty."""
        if not (self.entries or self.is_list):
            return False
        self.zone, self.cursor = "grid", 0
        return True

    def leave_grid(self) -> bool:
        """Back to the menu (B or Escape, the only way out); False when there is no menu on screen."""
        if not self.rail:
            return False
        self.zone, self.grab = "rail", None
        self.selected.clear()
        return True

    def _vertical(self, action: str, cols: int, page_rows: int) -> None:
        up = action in ("nav.up", "nav.page_up")
        rows = 1 if action in ("nav.up", "nav.down") else page_rows
        target = self.cursor + (-1 if up else 1) * rows * cols
        if target < 0:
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
        self.cursor = 0
        self.scroll = 0
        return self.filter

    def step_view(self, step: int) -> bool:
        """Next or previous view (the rail, or the V key)."""
        self.show_view(VIEWS[(VIEWS.index(self.view) + step) % len(VIEWS)])
        return True

    def show_view(self, view: str) -> None:
        self.view, self.cursor, self.scroll = view, 0, 0
        self.browser.results = False                         # leaving the Tags view closes the comics found (the choice stays)
        self.selected.clear()
        self.collection, self.collection_name, self.grab = None, "", None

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
