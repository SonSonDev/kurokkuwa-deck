"""State of the list screen: the items shown, the filter, the cursor. Pure (no Pygame, no network)."""
from __future__ import annotations

from dataclasses import dataclass, field

from kurokkuwa_core.i18n import N_
from kurokkuwa_ui.metrics import Viewport, scroll_to

from .client import Item

FILTERS = ("all", "file", "text", "link", "pinned")
FILTER_LABELS = {"all": N_("All"), "file": N_("Files"), "text": N_("Texts"), "link": N_("Links"), "pinned": N_("Pinned")}


def matches(item: Item, flt: str) -> bool:
    return flt == "all" or (item.pinned if flt == "pinned" else item.kind == flt)


@dataclass
class ListState:
    items: list[Item] = field(default_factory=list)   # everything the server returned for the current search
    filter: str = "all"
    query: str = ""
    tag: str = ""
    cursor: int = 0
    top: int = 0
    loaded: bool = False                              # False until the first answer arrives
    error: str = ""

    @property
    def shown(self) -> list[Item]:
        return [i for i in self.items if matches(i, self.filter)]

    @property
    def current(self) -> Item | None:
        shown = self.shown
        return shown[self.cursor] if 0 <= self.cursor < len(shown) else None

    def counts(self) -> dict[str, int]:
        return {f: sum(1 for i in self.items if matches(i, f)) for f in FILTERS}

    def set_items(self, items: list[Item]) -> None:
        """New data from the server: the cursor stays on the same item when it is still there."""
        keep = self.current.id if self.current else None
        self.items, self.loaded, self.error = items, True, ""
        shown = self.shown
        ids = [i.id for i in shown]
        self.cursor = ids.index(keep) if keep in ids else min(self.cursor, max(0, len(shown) - 1))

    def set_filter(self, flt: str) -> None:
        self.filter, self.cursor, self.top = flt, 0, 0

    def next_filter(self, step: int = 1) -> str:
        self.set_filter(FILTERS[(FILTERS.index(self.filter) + step) % len(FILTERS)])
        return self.filter

    def remove(self, item_id: str) -> None:
        self.set_items([i for i in self.items if i.id != item_id])

    def move(self, action: str, vp: Viewport) -> None:
        total = len(self.shown)
        if not total:
            return
        step = {"nav.up": -1, "nav.down": 1, "nav.page_up": -vp.rows, "nav.page_down": vp.rows,
                "nav.scroll_up": -3, "nav.scroll_down": 3}.get(action)
        if step is not None:
            self.cursor = max(0, min(total - 1, self.cursor + step))
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = total - 1
        self.follow(vp)

    def follow(self, vp: Viewport) -> None:
        self.top = scroll_to(self.top, self.cursor, vp.rows, len(self.shown))
