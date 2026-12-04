"""Adding and removing tags with the buttons: a checklist of the tags that exist, applied at once to the comics aimed at.

A checks or unchecks a tag for all of them (a tag some of them have shows « some »: A then gives it to all), the last row
makes a new tag in two steps (the namespace from a list, then the value typed, with Tab to complete). Nothing is typed unless
a tag is new. Built on the toolkit's action list, so every skin draws it; the data goes through the `Catalogue` (and its gate)."""
from __future__ import annotations

import os
from collections.abc import Callable

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media import tagging
from kurokkuwa_media.library import normalize_tag
from kurokkuwa_ui.dialogs import TextInputLayer, choice_layer
from kurokkuwa_ui.layers import CLOSE, ActionListLayer
from kurokkuwa_ui.views import MenuRow

from .catalogue import Catalogue


def _order(name: str) -> tuple:
    space, value = tagging.split_tag(name)
    return (space == "", space.lower(), value.lower())


class TagPicker:
    def __init__(self, catalogue: Catalogue, paths: list[str], host, on_change: Callable[[], None]):
        self.cat, self.paths, self.host, self.on_change = catalogue, list(paths), host, on_change
        self.counts: dict[str, int] = {}                     # tag -> how many of the comics aimed at carry it
        for p in self.paths:
            for name in catalogue.tags_of(p):
                self.counts[name] = self.counts.get(name, 0) + 1
        self.known = {name for row in catalogue.tag_rows() for name, _ in row.tags} | set(self.counts)
        self._layer: ActionListLayer | None = None

    # --- the list
    def names(self) -> list[str]:
        return sorted(self.known, key=_order)

    def rows(self) -> list[MenuRow]:
        n = len(self.paths)
        out = []
        for name in self.names():
            have = self.counts.get(name, 0)
            out.append(MenuRow(name, tr("some of them") if 0 < have < n else "", have == n))
        return out + [MenuRow(tr("New tag…"))]

    def on_action(self, action: str, cursor: int) -> str | None:
        if action == "nav.cancel":
            return CLOSE
        if action not in ("ui.confirm_dialog", "ui.confirm"):
            return None
        names = self.names()
        if cursor >= len(names):
            self._new_tag()
        else:
            self.set_tag(names[cursor], self.counts.get(names[cursor], 0) < len(self.paths))
        return None

    def set_tag(self, name: str, on: bool) -> None:
        """Give the tag to all the comics aimed at, or take it from all of them."""
        self.cat.tag(self.paths, [name]) if on else self.cat.tag(self.paths, [], [name])
        self.counts[name] = len(self.paths) if on else 0
        self.known.add(name)
        self.on_change()

    # --- a new tag: the namespace, then the value
    def _new_tag(self) -> None:
        spaces = sorted({tagging.split_tag(n)[0] for n in self.known if tagging.split_tag(n)[0]} | set(tagging.SUGGESTED),
                        key=str.lower)
        options = [*spaces, tr("No namespace"), tr("Another namespace…")]

        def chosen(i: int) -> None:
            if i < len(spaces):
                self._ask_value(spaces[i])
            elif i == len(spaces):
                self._ask_value("")
            else:
                self._ask_namespace()

        self.host.push(choice_layer(tr("New tag"), [tr("In which namespace?")], options, chosen, cancel_index=None))

    def _ask_namespace(self) -> None:
        def submit(value: str) -> str | None:
            space = normalize_tag(value + ":x").partition(":")[0] if value.strip() else ""
            if not space or space == "x":
                return tr("A namespace is a word, such as artist")
            self._ask_value(space)
            return None

        self.host.push(TextInputLayer(tr("New namespace"), tr("Its name"), "", submit, select="end", max_len=20))

    def _ask_value(self, space: str) -> None:
        def submit(value: str) -> str | None:
            name = normalize_tag(f"{space}:{value}" if space else value)
            if not name or (space and name == space):
                return tr("Type the tag")
            self.set_tag(name, True)
            if self._layer is not None:
                self._layer.cursor = self.names().index(name)          # the new tag is under the cursor, ready to be checked off
            return None

        def complete(value: str) -> str:
            done = tagging.complete(f"{space}:{value}" if space else value, self.cat.library)
            return done.partition(":")[2].rstrip() if space else done.rstrip()

        self.host.push(TextInputLayer(tr("New tag"), f"{space}:" if space else tr("The tag"), "", submit, select="end",
                                      complete=complete if self.cat.library is not None else None,
                                      hint=tr("Enter adds it · Tab completes")))

    # --- the layer
    def layer(self) -> ActionListLayer:
        n = len(self.paths)
        title = tr("Tags") if n == 1 else trn("Tags · {n} comic", "Tags · {n} comics", n)
        name = os.path.basename(self.paths[0]) if n == 1 else ""                   # the file name helps to choose the tags
        self._layer = ActionListLayer(title, "dialog", self.rows, self.on_action,
                                      lambda: [tr("A checks or unchecks  ·  B closes"), name] if name else tr("A checks or unchecks  ·  B closes"))
        return self._layer
