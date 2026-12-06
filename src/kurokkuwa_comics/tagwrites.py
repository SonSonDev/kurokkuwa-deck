"""The changes the Catalogue makes to tags, kept apart from reading: copies of the library file before a bulk change, one step of
undo for tags given to or taken off comics, and the renaming and deleting of whole tags. Mixed into `Catalogue`, which supplies
`library` and `gate`."""
from __future__ import annotations

import sqlite3

from kurokkuwa_core.log import get
from kurokkuwa_media import tagging
from kurokkuwa_media.library import normalize_tag

log = get(__name__)


class TagWrites:
    _undo: tuple[dict[str, list[str]], dict[str, list[str]]] | None = None   # the last tag change: (given, taken), tag -> paths

    def _protect(self) -> None:
        """A copy of the library file before a change that touches many tags. A copy that cannot be made is logged and never
        stops the change: the owner asked for it."""
        if self.library is None:
            return
        try:
            self.library.snapshot()
        except (OSError, sqlite3.Error):
            log.warning("could not copy the library before a bulk tag change", exc_info=True)

    def tag(self, paths: list[str], add: list[str], remove: list[str] = ()) -> None:
        if self.library is None:
            return
        paths = [p for p in paths if self.gate.visible(p)]
        if len(paths) > 1 or len(add) + len(remove) > 1:
            self._protect()
        before = self.library.tags_for(paths)
        if add:
            self.library.tag(paths, add)
        if remove:
            self.library.untag(paths, remove)
        self._undo = self._changes(before, paths, add, remove)
        self.gate.reload()

    @staticmethod
    def _changes(before: dict[str, list[str]], paths: list[str], add, remove) -> tuple[dict[str, list[str]], dict[str, list[str]]]:
        """What a change really did, tag by tag: (given, taken). A tag already there, or already missing, is not undone."""
        given: dict[str, list[str]] = {}
        taken: dict[str, list[str]] = {}
        for p in paths:
            have = {t.casefold() for t in before.get(p, ())}
            for name in dict.fromkeys(normalize_tag(n) for n in add):
                if name and name.casefold() not in have:
                    given.setdefault(name, []).append(p)
            for name in dict.fromkeys(normalize_tag(n) for n in remove):
                if name and name.casefold() in have:
                    taken.setdefault(name, []).append(p)
        return given, taken

    def undo_tags(self) -> bool:
        """Take back the last tag given or taken off comics (one step). False when there is nothing to undo."""
        if self.library is None or self._undo is None:
            return False
        (given, taken), self._undo = self._undo, None
        for name, paths in given.items():
            self.library.untag(paths, [name])
        for name, paths in taken.items():
            self.library.tag(paths, [name])
        self.gate.reload()
        return True

    def rename_tag(self, old: str, new: str) -> None:
        """Rename a tag; when `new` exists already the two merge."""
        self._protect()
        self._undo = None                                    # the names it remembers may be gone
        if self.library is not None and tagging.merge_tag(self.library, old, new):
            self.gate.renamed("tags", old, normalize_tag(new))
            self.gate.reload()

    def rename_namespace(self, old: str, new: str) -> bool:
        """False when it cannot be done now."""
        if self.library is None or not self.gate.namespace_free(old):
            return False
        self._protect()
        self._undo = None
        names = [t for t, _ in self.library.all_tags() if tagging.split_tag(t)[0].lower() == old.strip().lower()]
        if tagging.rename_namespace(self.library, old, new):
            for name in names:
                self.gate.renamed("tags", name, normalize_tag(f"{new}:{tagging.split_tag(name)[1]}"))
            self.gate.reload()
        return True

    def delete_tags(self, names: list[str]) -> None:
        if self.library is not None:
            self._protect()
            self._undo = None
            for name in names:
                if self.gate.visible_tag(name):
                    self.library.delete_tag(name)
                    self.gate.removed("tags", name)
            self.gate.reload()
