"""The Tags view as a list with two levels: the namespaces, then the tags of one namespace. Pure: no Pygame.

Level 1 lists the namespaces (and « no namespace » for the plain tags) with how many tags and comics each holds; level 2 lists
the tags of the chosen one, after a row that stands for all of them (`serie:*`). Opening a tag asks the shelf to show only the
comics that carry it. The colour of each row is its namespace's palette slot (tagging.namespace_slot)."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media import tagging


@dataclass(frozen=True)
class TagRow:
    kind: str                   # "ns" (a namespace), "all" (every tag of it), "tag", or "none" (the comics without a tag of it)
    label: str
    hint: str                   # "3 tags · 12 comics"
    slot: int | None            # palette slot of the namespace; None: no colour
    name: str                   # the namespace for "ns", the selector (`serie:*`) for "all", the full tag for "tag"
    comics: int = 0


class TagBrowser:
    def __init__(self):
        self.groups: list[tagging.NamespaceRow] = []
        self.total = 0                      # comics in the library: those without any tag of a namespace are total - its comics
        self.chosen: dict[str, int] = {}
        self.space: str | None = None       # the namespace opened (level 2); None: level 1
        self.cursor = 0
        self.top = 0

    def set_data(self, groups: Sequence[tagging.NamespaceRow], chosen: dict[str, int], total: int = 0) -> None:
        """New data; the cursor stays on the same row when it still exists, else on its neighbour."""
        keep = self.current
        self.groups, self.chosen, self.total = list(groups), dict(chosen), total
        if self.space is not None and not any(g.namespace == self.space for g in self.groups):
            self.space = None                                  # the namespace was emptied meanwhile
        rows = self.rows()
        if keep is not None:
            for i, r in enumerate(rows):
                if (r.kind, r.name) == (keep.kind, keep.name):
                    self.cursor = i
                    return
        self.cursor = min(self.cursor, max(0, len(rows) - 1))

    def rows(self) -> list[TagRow]:
        if self.space is None:
            return [TagRow("ns", g.namespace or tr("(no namespace)"),
                           trn("{n} tag", "{n} tags", g.values) + " · " + trn("{n} comic", "{n} comics", g.comics),
                           tagging.namespace_slot(g.namespace, self.chosen), g.namespace, g.comics) for g in self.groups]
        group = next(g for g in self.groups if g.namespace == self.space)
        slot = tagging.namespace_slot(self.space, self.chosen)
        out = []
        if self.space:
            out.append(TagRow("all", tr("All of {namespace}", namespace=self.space), trn("{n} comic", "{n} comics", group.comics),
                              slot, f"{self.space}:*", group.comics))
        out += [TagRow("tag", tagging.split_tag(name)[1] if self.space else name, str(count), slot, name, count)
                for name, count in group.tags]
        without = self.total - group.comics
        if without > 0:                                        # the comics that have no tag here: found by asking for none of them
            label = tr("No {namespace}", namespace=self.space) if self.space else tr("No plain tag")
            out.append(TagRow("none", label, trn("{n} comic", "{n} comics", without), slot, f"-{self.space}:*", without))
        return out

    @property
    def current(self) -> TagRow | None:
        rows = self.rows() if self.space is None or any(g.namespace == self.space for g in self.groups) else []
        return rows[self.cursor] if 0 <= self.cursor < len(rows) else None

    @property
    def title(self) -> str:
        return "" if self.space is None else (self.space or tr("(no namespace)"))

    # --- moving
    def move(self, action: str, page: int = 8) -> None:
        n = len(self.rows())
        step = {"nav.up": -1, "nav.down": 1, "nav.page_up": -page, "nav.page_down": page}.get(action)
        if step is not None:
            self.cursor = min(max(self.cursor + step, 0), max(0, n - 1))
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = max(0, n - 1)

    def open(self) -> str | None:
        """Enter: a namespace opens; a tag, or « all of it », returns its selector for the shelf to filter by."""
        row = self.current
        if row is None:
            return None
        if row.kind == "ns":
            self.space, self.cursor, self.top = row.name, 0, 0
            return None
        return row.name

    def back(self) -> bool:
        """Esc or left: from a namespace to the list of them. False when already at the first level."""
        if self.space is None:
            return False
        space, self.space, self.top = self.space, None, 0
        self.cursor = next((i for i, g in enumerate(self.groups) if g.namespace == space), 0)
        return True

    # --- what an action on the row would touch
    def tags_under_cursor(self) -> list[str]:
        """The full tag names the current row stands for: one tag, or every tag of a namespace."""
        row = self.current
        if row is None:
            return []
        if row.kind == "tag":
            return [row.name]
        if row.kind == "none":
            return []                                          # it stands for comics, not for tags: nothing to rename or delete
        group = next((g for g in self.groups if g.namespace == (row.name if row.kind == "ns" else self.space)), None)
        return [n for n, _ in group.tags] if group else []

    @property
    def namespace_under_cursor(self) -> str | None:
        """The namespace the current row belongs to (None: no row; "": the plain tags)."""
        row = self.current
        if row is None:
            return None
        return row.name if row.kind == "ns" else self.space
