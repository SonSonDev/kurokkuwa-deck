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
    dim: bool = False           # choosing it would find no comic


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
        self._version = 0                   # changes with the data, to know when the rows made are still good
        self._made: tuple[object, list[TagRow]] | None = None

    def set_data(self, groups: Sequence[tagging.NamespaceRow], chosen: dict[str, int], total: int = 0,
                 comics: Sequence[frozenset[str]] = ()) -> None:
        """New data; the cursor stays on the same row when it still exists, else on its neighbour."""
        keep = self.current
        self.groups, self.chosen, self.total, self.comics = list(groups), dict(chosen), total, list(comics)
        self._version += 1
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
        """The rows for the strip and the choice. Made once for a given state: the counts that narrow cost a pass over the comics."""
        key = (self._version, self.space, tuple(self.selection.picked.items()), self.selection.mode)
        if self._made is None or self._made[0] != key:
            self._made = (key, self._make_rows())
        return self._made[1]

    def _narrowing(self) -> tuple[dict[str, int], dict[str, int], int] | None:
        """With a choice made in the mode « all », how many of the comics it finds carry each tag and each namespace: what
        remains when one more is chosen. None in the other mode (a tag then widens the search), or with no choice."""
        if not self.selection or self.selection.mode != "all":
            return None
        names: dict[str, int] = {}
        spaces: dict[str, int] = {}
        found = 0
        for tags in self.comics:
            if self.selection.matches(tags):
                found += 1
                for t in tags:
                    names[t] = names.get(t, 0) + 1
                for s in {tagging.split_tag(t)[0] for t in tags}:
                    spaces[s] = spaces.get(s, 0) + 1
        return names, spaces, found

    def _make_rows(self) -> list[TagRow]:
        out: list[TagRow] = []
        sel = self.selection
        narrow = self._narrowing()

        def row(kind: str, label: str, count: int, slot, name: str, left: int | None) -> TagRow:
            state = sel.state(name)
            if state or left is None:
                return TagRow(kind, label, str(count) if kind != "all" and kind != "none" else trn("{n} comic", "{n} comics", count),
                              slot, name, count, state)
            more = trn("{n} comic", "{n} comics", count) if kind in ("all", "none") else str(count)
            return TagRow(kind, label, f"{more} → {left}", slot, name, count, state, dim=left == 0)

        def left_of(name: str, kind: str) -> int | None:
            if narrow is None:
                return None
            names, spaces, found = narrow
            if kind == "tag":
                return names.get(name.lower(), 0)
            space = name.lstrip("-")[:-2].lower()
            return spaces.get(space, 0) if kind == "all" else found - spaces.get(space, 0)

        if sel:
            out.append(TagRow("show", trn("Show {n} comic", "Show {n} comics", self.found()), "", None, "", self.found()))
        if self.space is None:
            for g in self.groups:
                slot = tagging.namespace_slot(g.namespace, self.chosen)
                out += [row("tag", name, count, slot, name, left_of(name, "tag")) for name, count in g.tags]
        else:
            group = next(g for g in self.groups if g.namespace == self.space)
            slot = tagging.namespace_slot(self.space, self.chosen)
            if self.space:
                every = f"{self.space}:*"
                out.append(row("all", tr("All of {namespace}", namespace=self.space), group.comics, slot, every, left_of(every, "all")))
            out += [row("tag", tagging.split_tag(name)[1] if self.space else name, count, slot, name, left_of(name, "tag"))
                    for name, count in group.tags]
            without = self.total - group.comics
            if without > 0:                                    # the comics that have no tag here: found by asking for none of them
                label = tr("No {namespace}", namespace=self.space) if self.space else tr("No plain tag")
                none = f"-{self.space}:*"
                out.append(row("none", label, without, slot, none, left_of(none, "none")))
        if sel:
            out.append(TagRow("clear", tr("Clear the choice"), "", None, ""))
        return out

    @property
    def current(self) -> TagRow | None:
        rows = self.rows() if self.space is None or any(g.namespace == self.space for g in self.groups) else []
        return rows[self.cursor] if 0 <= self.cursor < len(rows) else None

    @property
    def title(self) -> str:
        return ""

    def look_alikes(self) -> list[tuple[str, list[str]]]:
        """The tags that differ only by case, underscores or dashes: (the one to keep, those that go into it)."""
        return tagging.look_alikes(t for g in self.groups for t in g.tags)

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

    def show(self) -> bool:
        """The comics the choice finds, in this view (as the first row does), from any row. False when nothing is chosen."""
        if not self.selection:
            return False
        self.results, self.cursor, self.top = True, 0, 0
        return True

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
