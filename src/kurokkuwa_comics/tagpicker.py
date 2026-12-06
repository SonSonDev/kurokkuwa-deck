"""Adding and removing tags with the buttons: a checklist of the tags that exist, applied at once to the comics aimed at.

A checks or unchecks a tag for all of them (a tag some of them have shows « some »: A then gives it to all). Left and right
narrow the list to one namespace, so a long run of artists never hides the other tags. The tags written inside the archives
(a `ComicInfo.xml` made by a downloader, for instance) come first, and the first row takes them all. The last row makes a new tag
in one line (`artist:mimo`, Tab completes). Built on the toolkit's action list, so every skin draws it; the data goes through the
`Catalogue` (and its gate)."""
from __future__ import annotations

import os
from collections.abc import Callable

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media import comics, tagging
from kurokkuwa_ui.layers import CLOSE, ActionListLayer
from kurokkuwa_ui.typeahead import TypeAheadLayer
from kurokkuwa_ui.views import ChipsView, MenuRow

from .catalogue import Catalogue
from .newtag import NewTagModel

MAX_FILES = 40                                   # archives opened to read their tags: more would make the dialog wait
EVERY = None                                     # the namespace filter that lets every tag through


def _order(name: str) -> tuple:
    space, value = tagging.split_tag(name)
    return (space == "", space.lower(), value.lower())


def _rank(name: str, uses: dict[str, int]) -> tuple:
    """Namespaces in order, the most used tag first inside each, the others by name."""
    space, value = tagging.split_tag(name)
    return (space == "", space.lower(), -uses.get(name, 0), value.lower())


class TagPicker:
    def __init__(self, catalogue: Catalogue, paths: list[str], host, on_change: Callable[[], None]):
        self.cat, self.paths, self.host, self.on_change = catalogue, list(paths), host, on_change
        self.counts: dict[str, int] = {}                     # tag -> how many of the comics aimed at carry it
        for p in self.paths:
            for name in catalogue.tags_of(p):
                self.counts[name] = self.counts.get(name, 0) + 1
        self.in_files: set[str] = set()                      # tags written inside the archives
        for p in self.paths[:MAX_FILES]:
            self.in_files.update(comics.file_tags(p))
        self.space: str | None = EVERY                       # a namespace ("" none) to narrow the list to
        self.first = set(self.missing())                     # kept from the start so that ticking a tag does not move it
        self.uses = {name: n for row in catalogue.tag_rows() for name, n in row.tags}
        self.known = set(self.uses) | set(self.counts) | self.in_files
        self._layer: ActionListLayer | None = None

    # --- the list
    def spaces(self) -> list[str | None]:
        """The filters Left and Right go through: every tag, each namespace in use, the tags without one."""
        named = sorted({tagging.split_tag(n)[0] for n in self.known} - {""}, key=str.lower)
        return [EVERY, *named, *([""] if any(":" not in n for n in self.known) else [])]

    def step_space(self, step: int) -> None:
        spaces = self.spaces()
        at = spaces.index(self.space) if self.space in spaces else 0
        self.space = spaces[(at + step) % len(spaces)]
        if self._layer is not None:
            self._layer.cursor = 0

    def missing(self) -> list[str]:
        """The tags of the archives that not every comic aimed at carries yet (within the namespace in view)."""
        return sorted((n for n in self.in_files if self._in_view(n) and self.counts.get(n, 0) < len(self.paths)), key=_order)

    def _in_view(self, name: str) -> bool:
        return self.space is EVERY or tagging.split_tag(name)[0] == self.space

    def names(self) -> list[str]:
        """The tags shown: those of the archives first, then the others, the most used first within a namespace."""
        wanted = [n for n in self.known if self._in_view(n)]
        return sorted(wanted, key=lambda n: (n not in self.first, *_rank(n, self.uses)))

    def entries(self) -> list[tuple[str, str]]:
        """(kind, tag): the row that takes every tag of the archives, the tags, the row for a new one."""
        out = [("all", "")] if self.missing() else []
        return out + [("tag", n) for n in self.names()] + [("new", "")]

    def rows(self) -> list[MenuRow]:
        n, gap, out = len(self.paths), set(self.missing()), []
        for kind, name in self.entries():
            if kind == "all":
                out.append(MenuRow(tr("Add the tags of the file"), str(len(gap))))
            elif kind == "new":
                out.append(MenuRow(tr("New tag…")))
            else:
                have = self.counts.get(name, 0)
                hint = tr("in the file") if name in gap else tr("some of them") if 0 < have < n else ""
                out.append(MenuRow(name if self.space is EVERY else tagging.split_tag(name)[1], hint, have == n, mark="box"))
        return out

    def on_action(self, action: str, cursor: int) -> str | None:
        if action == "nav.cancel":
            return CLOSE
        if action in ("nav.left", "nav.right"):
            self.step_space(1 if action == "nav.right" else -1)
            return None
        if action not in ("ui.confirm_dialog", "ui.confirm"):
            return None
        entries = self.entries()
        kind, name = entries[min(cursor, len(entries) - 1)]
        if kind == "all":
            self.set_tags(self.missing(), True)
        elif kind == "new":
            self._new_tag()
        else:
            self.set_tags([name], self.counts.get(name, 0) < len(self.paths))
        return None

    def set_tags(self, names: list[str], on: bool) -> None:
        """Give the tags to all the comics aimed at, or take them from all of them."""
        self.cat.tag(self.paths, names) if on else self.cat.tag(self.paths, [], names)
        for name in names:
            self.counts[name] = len(self.paths) if on else 0
        self.known.update(names)
        self.on_change()
        if len(names) > 1:                                    # a bulk change: say how to take it back
            self.host.toast(trn("{n} tag added · Ctrl+Z undoes (once the list is closed)",
                                "{n} tags added · Ctrl+Z undoes (once the list is closed)", len(names)) if on
                            else tr("Tags taken off · Ctrl+Z undoes (once the list is closed)"))

    def set_tag(self, name: str, on: bool) -> None:
        self.set_tags([name], on)

    # --- a new tag: one line, the chips and the tags that fit
    def chips(self) -> ChipsView:
        """The strip: every tag, each namespace (in its colour), the tags without one."""
        spaces = self.spaces()
        colours = self.cat.colours() if self.cat.library is not None else {}
        labels = tuple(tr("All") if s is EVERY else tr("none") if s == "" else s for s in spaces)
        slots = tuple(tagging.namespace_slot(s, colours) if s else None for s in spaces)
        return ChipsView(labels, spaces.index(self.space) if self.space in spaces else 0, slots)

    def add_new(self, name: str) -> None:
        """Give the tag typed or chosen in « New tag… » to the comics aimed at, and put the cursor on it."""
        self.set_tag(name, True)
        if self._layer is not None and ("tag", name) in self.entries():
            self._layer.cursor = self.entries().index(("tag", name))        # under the cursor, ready to be checked off

    def _new_tag(self) -> None:
        self.host.push(TypeAheadLayer(tr("New tag"), tr("Start of the tag, or artist:mimo"), NewTagModel(self)))

    # --- the layer
    def layer(self) -> ActionListLayer:
        n = len(self.paths)
        title = tr("Tags") if n == 1 else trn("Tags · {n} comic", "Tags · {n} comics", n)
        self._layer = ActionListLayer(title, "dialog", self.rows, self.on_action, self._banner, strip=self.chips)
        return self._layer

    def _banner(self) -> list[str]:
        lines = [tr("A checks  ·  Left/Right: namespace  ·  B closes")]
        return lines + [os.path.basename(self.paths[0])] if len(self.paths) == 1 else lines                 # the file name helps
