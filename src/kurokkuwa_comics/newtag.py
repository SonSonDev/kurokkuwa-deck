"""« New tag… » in the tag checklist: one line to type, the namespaces as chips, and the tags that fit what is typed. Enter adds the
one under the cursor; the last row creates what was typed when nothing fits. The picker owns the namespace in view, so the chips
here and in the checklist behind are the same."""
from __future__ import annotations

from kurokkuwa_core.i18n import tr
from kurokkuwa_media import tagging
from kurokkuwa_media.library import normalize_tag
from kurokkuwa_ui.views import ChipsView, MenuRow

MAX_ROWS = 200                                      # more rows than this are noise: the typing narrows them


class NewTagModel:
    def __init__(self, picker):
        self.pk = picker
        self._names: list[str] = []                 # the tag each row stands for, in the order of the rows

    def _typed(self, text: str) -> tuple[str | None, str]:
        """(namespace, word): `artist:gl` is the namespace artist and the word gl; a word alone takes the namespace in view."""
        space, colon, word = text.strip().lstrip("#").partition(":")
        if colon and space.strip().lower() in {s.lower() for s in self.pk.spaces() if s}:
            return next(s for s in self.pk.spaces() if s and s.lower() == space.strip().lower()), word.strip()
        return (None, text.strip().lstrip("#")) if not colon else ("", text.strip().lstrip("#"))

    def _name_for(self, text: str) -> str:
        """The tag that typing `text` would create."""
        space, word = self._typed(text)
        if space:
            return normalize_tag(f"{space}:{word}")
        if space is None and self.pk.space:
            return normalize_tag(f"{self.pk.space}:{word}")
        return normalize_tag(text)

    def edited(self, text: str) -> None:
        space, _ = self._typed(text)
        if space:
            self.pk.space = space                   # a namespace written before the colon is the chip

    def rows(self, text: str) -> list[MenuRow]:
        space, word = self._typed(text)
        pk, low = self.pk, word.lower()
        named = [n for n in pk.names() if low in tagging.split_tag(n)[1].lower() or low in n.lower()]
        names = sorted(named, key=lambda n: (tagging.split_tag(n)[1].lower() != low, not tagging.split_tag(n)[1].lower().startswith(low)))
        names = names[:MAX_ROWS]
        gap = pk.first
        rows = [MenuRow(self._label(n), tr("in the file") if n in gap else self._hint(n)) for n in names]
        self._names = list(names)
        made = self._name_for(text)
        if word and made and not any(n.casefold() == made.casefold() for n in pk.known):
            rows.append(MenuRow(tr("Create “{name}”", name=made)))
            self._names.append(made)
        return rows

    def _label(self, name: str) -> str:
        return tagging.split_tag(name)[1] if self.pk.space else name

    def _hint(self, name: str) -> str:
        have, n = self.pk.counts.get(name, 0), len(self.pk.paths)
        return tr("already there") if have == n else str(self.pk.uses.get(name, "")) if self.pk.uses.get(name) else ""

    def chips(self) -> ChipsView:
        return self.pk.chips()

    def step(self, delta: int) -> None:
        self.pk.step_space(delta)

    def pick(self, index: int, text: str) -> str | None:
        name = self._names[index] if 0 <= index < len(self._names) else ""
        if not name or name.endswith(":") or name.startswith(":"):
            return tr("Type the tag, such as artist:mimo")
        self.pk.add_new(name)
        return None

    def complete(self, text: str) -> str:
        library = self.pk.cat.library
        return tagging.complete(text, library).rstrip() if library is not None else text

    def note(self, text: str) -> str:
        return tr("Enter adds  ·  Tab completes  ·  Left/Right: namespace")
