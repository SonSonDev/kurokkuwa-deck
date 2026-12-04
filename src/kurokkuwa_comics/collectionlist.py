"""The Collections view as a list: the collections with how many comics each holds, then a row to make a new one.
Pure: no Pygame. Same shape as `TagBrowser` so the screen draws both the same way."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media.collections import Collection


@dataclass(frozen=True)
class CollectionRow:
    kind: str                   # "collection" or "new"
    label: str
    hint: str
    id: int = 0
    name: str = ""
    comics: int = 0


class CollectionList:
    def __init__(self):
        self.items: list[Collection] = []
        self.cursor = 0
        self.top = 0

    def set_data(self, items: Sequence[Collection]) -> None:
        """New data; the cursor stays on the same collection when it still exists."""
        keep = self.current
        self.items = list(items)
        rows = self.rows()
        if keep is not None and keep.kind == "collection":
            for i, r in enumerate(rows):
                if r.id == keep.id:
                    self.cursor = i
                    return
        self.cursor = min(self.cursor, max(0, len(rows) - 1))

    def rows(self) -> list[CollectionRow]:
        return [CollectionRow("collection", c.name, trn("{n} comic", "{n} comics", c.count), c.id, c.name, c.count) for c in self.items] + \
               [CollectionRow("new", tr("New collection…"), "")]

    @property
    def current(self) -> CollectionRow | None:
        rows = self.rows()
        return rows[self.cursor] if 0 <= self.cursor < len(rows) else None

    def move(self, action: str, page: int = 8) -> None:
        n = len(self.rows())
        step = {"nav.up": -1, "nav.down": 1, "nav.page_up": -page, "nav.page_down": page}.get(action)
        if step is not None:
            self.cursor = min(max(self.cursor + step, 0), max(0, n - 1))
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = max(0, n - 1)
