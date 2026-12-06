"""The Tags view: one list of the tags with a strip of namespaces above it, to choose several and see the comics they find. Pure.

The strip (`space`: every tag, one namespace, or the tags without one) narrows the list; inside a namespace the first row stands for
all its tags (`artist:*`) and the last for the comics without any (`-artist:*`). Enter chooses a tag, X excludes it, and the first
row shows the comics found: they open in the same view (`results`), and Esc comes back to the choice, which is kept. The colour of
a row is its namespace's palette slot (tagging.namespace_slot)."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media import tagging
from kurokkuwa_ui.views import ChipsView

from .tagselect import TagSelection


@dataclass(frozen=True)
class TagRow:
    kind: str                   # "show" (the comics found), "tag", "all" (every tag of the namespace), "none" (comics without one), "clear"
    label: str
    hint: str                   # the comics it holds, or what it does
    slot: int | None            # palette slot of the namespace; None: no colour
    name: str                   # the selector (`artist:*`, `-artist:*`) or the full tag; "" for "show" and "clear"
    comics: int = 0
    state: str = ""             # "+" wanted, "-" excluded, "" not chosen (a row that can be chosen)


class TagBrowser:
    def __init__(self):
        self.groups: list[tagging.NamespaceRow] = []
        self.total = 0                      # comics in the library: those without any tag of a namespace are total - its comics
        self.chosen: dict[str, int] = {}
        self.comics: list[frozenset[str]] = []   # the tags of each comic (lower case), to count what a choice finds
        self.space: str | None = None       # the namespace in view; "" the tags without one; None every tag
        self.selection = TagSelection()
        self.results = False                # the comics found are shown instead of the list
        self.cursor = 0
        self.top = 0

    def set_data(self, groups: Sequence[tagging.NamespaceRow], chosen: dict[str, int], total: int = 0,
                 comics: Sequence[frozenset[str]] = ()) -> None:
        """New data; the cursor stays on the same row when it still exists, else on its neighbour."""
        keep = self.current
        self.groups, self.chosen, self.total, self.comics = list(groups), dict(chosen), total, list(comics)
        if self.space is not None and not any(g.namespace == self.space for g in self.groups):
            self.space = None                                  # the namespace was emptied meanwhile
        self.selection.keep({n.lower() for g in self.groups for n, _ in g.tags})
        rows = self.rows()
        if keep is not None:
            for i, r in enumerate(rows):
                if (r.kind, r.name) == (keep.kind, keep.name):
                    self.cursor = i
                    return
        self.cursor = min(self.cursor, max(0, len(rows) - 1))

    # --- what the choice finds
    def found(self) -> int:
        """How many comics the choice finds."""
        return sum(1 for tags in self.comics if self.selection.matches(tags))

    def matches(self, tags) -> bool:
        return self.selection.matches(tags)

    # --- the strip
    def spaces(self) -> list[str | None]:
        return [None, *(g.namespace for g in self.groups)]

    def chips(self) -> ChipsView:
        spaces = self.spaces()
        labels = tuple(tr("All") if s is None else s or tr("none") for s in spaces)
        slots = tuple(tagging.namespace_slot(s, self.chosen) if s else None for s in spaces)
        return ChipsView(labels, spaces.index(self.space) if self.space in spaces else 0, slots)

    def step_space(self, step: int) -> None:
        spaces = self.spaces()
        at = spaces.index(self.space) if self.space in spaces else 0
        self.space, self.cursor, self.top = spaces[(at + step) % len(spaces)], 0, 0
        if self.selection:
            self.cursor = 1                                    # past the row that shows the comics

    # --- the rows
    def rows(self) -> list[TagRow]:
        out: list[TagRow] = []
        if self.selection:
            out.append(TagRow("show", trn("Show {n} comic", "Show {n} comics", self.found()), "", None, "", self.found()))
        sel = self.selection
        if self.space is None:
            for g in self.groups:
                slot = tagging.namespace_slot(g.namespace, self.chosen)
                out += [TagRow("tag", name, str(count), slot, name, count, sel.state(name)) for name, count in g.tags]
        else:
            group = next(g for g in self.groups if g.namespace == self.space)
            slot = tagging.namespace_slot(self.space, self.chosen)
            if self.space:
                every = f"{self.space}:*"
                out.append(TagRow("all", tr("All of {namespace}", namespace=self.space), trn("{n} comic", "{n} comics", group.comics),
                                  slot, every, group.comics, sel.state(every)))
            out += [TagRow("tag", tagging.split_tag(name)[1] if self.space else name, str(count), slot, name, count, sel.state(name))
                    for name, count in group.tags]
            without = self.total - group.comics
            if without > 0:                                    # the comics that have no tag here: found by asking for none of them
                label = tr("No {namespace}", namespace=self.space) if self.space else tr("No plain tag")
                none = f"-{self.space}:*"
                out.append(TagRow("none", label, trn("{n} comic", "{n} comics", without), slot, none, without, sel.state(none)))
        if self.selection:
            out.append(TagRow("clear", tr("Clear the choice"), "", None, ""))
        return out

    @property
    def current(self) -> TagRow | None:
        rows = self.rows() if self.space is None or any(g.namespace == self.space for g in self.groups) else []
        return rows[self.cursor] if 0 <= self.cursor < len(rows) else None

    @property
    def title(self) -> str:
        return ""

    def labels(self) -> tuple[str, ...]:
        return self.selection.labels()

    # --- moving and choosing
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
        """Enter on the row: "show" opens the comics found, "clear" forgets the choice, and a tag is chosen (taken back when it
        was chosen). Returns what happened ("show", "clear", "chose") or None when there was no row."""
        row = self.current
        if row is None:
            return None
        if row.kind == "show":
            self.results, self.cursor, self.top = True, 0, 0
            return "show"
        if row.kind == "clear":
            self.selection.clear()
            self.cursor = min(self.cursor, max(0, len(self.rows()) - 1))
            return "clear"
        self.selection.toggle(row.name)
        self._follow(row)
        return "chose"

    def _follow(self, row: TagRow) -> None:
        """The rows shift when the first choice adds the row that shows the comics (or the last takes it away): stay on the tag."""
        for i, r in enumerate(self.rows()):
            if (r.kind, r.name) == (row.kind, row.name):
                self.cursor = i
                return

    def exclude(self) -> bool:
        """X on the row: leave this tag out of what is found. False for a row that cannot be excluded."""
        row = self.current
        if row is None or row.kind not in ("tag", "all"):
            return False
        self.selection.toggle(row.name, exclude=True)
        self._follow(row)
        return True

    def back(self) -> bool:
        """Esc or B: from the comics found back to the choice (kept). False when the list is already shown."""
        if not self.results:
            return False
        self.results, self.cursor, self.top = False, 0, 0
        return True

    # --- what an action on the row would touch
    def tags_under_cursor(self) -> list[str]:
        """The full tag names the current row stands for: one tag, or every tag of a namespace."""
        row = self.current
        if row is None or row.kind in ("none", "show", "clear"):
            return []                                          # not a tag: nothing to rename or delete
        if row.kind == "tag":
            return [row.name]
        group = next((g for g in self.groups if g.namespace == self.space), None)
        return [n for n, _ in group.tags] if group else []

    @property
    def namespace_under_cursor(self) -> str | None:
        """The namespace the current row belongs to (None: no row; "": the plain tags)."""
        row = self.current
        if row is None or row.kind in ("show", "clear"):
            return None
        return tagging.split_tag(row.name)[0] if row.kind == "tag" else self.space
