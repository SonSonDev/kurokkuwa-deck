"""The comics of the library as the screens see them: entries with their reading state, filters, sorts.

Every screen reads comics through `Catalogue`, never from the index, and every comic goes through a `Gate`. Today the gate
lets everything through (`OpenGate`); the vault will be another gate that hides what is locked, so that totals, the
"continue reading" row, search and the covers all agree, without touching a screen. Pure: no Pygame."""
from __future__ import annotations

from dataclasses import dataclass, replace
from types import SimpleNamespace

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_core.sorting import natural_key
from kurokkuwa_media import collections as col
from kurokkuwa_media import tagging
from kurokkuwa_media.index import Item
from kurokkuwa_media.library import Library, normalize_tag
from kurokkuwa_media.scanner import ARCHIVE_EXTENSIONS
from kurokkuwa_media.progress import ProgressStore

FILTERS = ("all", "unread", "reading", "finished")
SORTS = ("title", "added", "read")        # "read": the ones read most recently first


class OpenGate:
    """Everything is visible: the library without a vault. `kurokkuwa_media.vault_gate.VaultGate` is the other gate."""

    def reload(self) -> None:
        """Look again at what is held (the rules, the tags and the collections may have changed)."""

    def visible(self, path: str) -> bool:
        """Whether this comic may appear at all (in a list, a count, a row, a search)."""
        return True

    def visible_tag(self, name: str) -> bool:
        return True

    def visible_collection(self, name: str) -> bool:
        return True

    def marked(self, path: str) -> bool:
        """Shown now, but to be marked as held."""
        return False

    def namespace_free(self, namespace: str) -> bool:
        """Whether the tags of a namespace may be renamed together now."""
        return True

    def renamed(self, kind: str, old: str, new: str) -> None:
        """A tag or a collection has another name."""

    def removed(self, kind: str, key: str) -> None:
        """A tag or a collection is gone."""

    def moved(self, pairs) -> None:
        """Files have another path."""


Gate = OpenGate                  # the type the screens ask of a gate


@dataclass(frozen=True)
class Entry:
    path: str
    title: str
    pages: int                  # 0 while the archive has not been read yet
    status: str                 # "new", "reading" or "finished"
    fraction: float             # how far the reader got, 0..1
    updated: float              # when it was last read (0: never)
    tags: tuple[str, ...] = ()
    favourite: bool = False
    held: bool = False          # in the vault, which is open: the cover says so

    @property
    def heading(self) -> str:
        """The first line under a cover: its title. Comics are grouped by tags (`serie:berserk`), not by a guessed series."""
        return self.title

    @property
    def caption(self) -> str:
        """The second line: how far the reader got, else the number of pages when the archive was read."""
        if self.status == "reading":
            text = f"{round(self.fraction * 100)}%"
        else:
            text = trn("{n} page", "{n} pages", self.pages) if self.pages else ""
        if not self.held:
            return text
        return " · ".join(part for part in (tr("Vault"), text) if part)


def _unread_archive(item: Item) -> bool:
    """A plain .zip, .rar or .7z is a comic only once it was found to hold pages: any other archive stays out of the library."""
    return item.path.lower().endswith(ARCHIVE_EXTENSIONS) and not item.meta.get("pages")


def single_tag(selectors) -> str:
    """The one tag a filter asks for, when it asks for exactly one plain tag (not a namespace, not a negation): the comics then
    have an order of their own. Empty otherwise."""
    one = list(selectors)
    return one[0] if len(one) == 1 and not one[0].startswith("-") and not one[0].endswith(":*") else ""


def _tagged(entry: Entry, selectors) -> bool:
    """Every selector holds for the comic. A selector is a tag name, `artist:*` (any tag of a namespace; `:*`: any tag without one),
    or either of them behind a minus (`-artist:*`: no tag of that namespace; `-sci-fi`: not that tag)."""
    names = {t.lower() for t in entry.tags}
    spaces = {tagging.split_tag(t)[0].lower() for t in entry.tags}

    def holds(selector: str) -> bool:
        want = not selector.startswith("-") or selector == "-"
        body = selector[1:] if selector.startswith("-") and selector != "-" else selector
        found = (body[:-2].lower() in spaces) if body.endswith(":*") else body.lower() in names
        return found == want

    return all(holds(s) for s in selectors)


def _wanted(entry, filter: str) -> bool:
    return filter == "all" or entry.status == {"unread": "new"}.get(filter, filter)


class Catalogue:
    def __init__(self, store: ProgressStore, gate: Gate | None = None, library: Library | None = None):
        self.store, self.gate, self.library = store, gate or OpenGate(), library

    @property
    def index(self):
        return self.store.index

    # --- reading the library
    def entries(self, filter: str = "all", sort: str = "title", tags: tuple[str, ...] | list[str] = ()) -> list[Entry]:
        self.store.flush()                                         # what the reader just recorded counts at once
        places = self.index.progress_map("comics")
        out = []
        for item in self.index.items("comics", order="added" if sort == "added" else "title"):
            if not self.gate.visible(item.path) or _unread_archive(item):
                continue
            entry = self._entry(item, places.get(item.path))
            if _wanted(entry, filter):
                out.append(entry)
        if sort == "title":
            out.sort(key=lambda e: natural_key(e.title))
        elif sort == "read":
            out.sort(key=lambda e: -e.updated)
        out = self._decorate(out)
        out = [e for e in out if _tagged(e, tags)] if tags else out
        one = single_tag(tags)
        return self._in_tag_order(out, one) if one else out

    def _in_tag_order(self, entries: list[Entry], tag: str) -> list[Entry]:
        """Under one tag the comics follow the order the owner gave them; those never placed come after, in the usual order."""
        if self.library is None:
            return entries
        place = {p: i for i, p in enumerate(tagging.tag_order(self.library, tag))}
        if not place:
            return entries
        return sorted(entries, key=lambda e: place.get(e.path, len(place)))              # (stable: the others keep their order)

    def reorder_tag(self, tag: str, shown: list[str]) -> None:
        """Keep the order given to the comics of a tag; comics the gate hides stay behind them, in their order."""
        if self.library is None:
            return
        hidden = [p for p in tagging.tag_order(self.library, tag) if p not in set(shown)]
        tagging.set_tag_order(self.library, tag, [*shown, *hidden])

    def recent(self, filter: str = "all", tags=()) -> list[Entry]:
        """What was opened, the latest first."""
        return [e for e in self.entries(filter, "read", tags) if e.updated > 0]

    def favourites(self, filter: str = "all", tags=()) -> list[Entry]:
        return [e for e in self.entries(filter, "title", tags) if e.favourite]

    def continuing(self, limit: int = 12) -> list[Entry]:
        """Started and not finished, most recently read first."""
        self.store.flush()
        out = []
        for item, place in self.index.continuing("comics", limit * 2):
            if self.gate.visible(item.path):
                out.append(self._entry(item, place))
        return self._decorate(out[:limit])

    def total(self) -> int:
        return sum(1 for i in self.index.items("comics") if self.gate.visible(i.path) and not _unread_archive(i))

    def can_open(self, path: str) -> bool:
        """The one question asked before any comic is opened, from the shelf, the command line or the explorer."""
        self.gate.reload()
        return self.gate.visible(path)

    # --- tags and favourites (all through the gate: a hidden comic cannot be tagged, listed or counted)
    @property
    def has_tags(self) -> bool:
        return self.library is not None

    def _decorate(self, entries: list[Entry]) -> list[Entry]:
        entries = [replace(e, held=True) if self.gate.marked(e.path) else e for e in entries]
        if self.library is None or not entries:
            return entries
        tags = self.library.tags_for([e.path for e in entries])
        favourites = set(self.library.favourites())
        return [replace(e, tags=tuple(tags.get(e.path, ())), favourite=e.path in favourites) for e in entries]

    def tags_of(self, path: str) -> list[str]:
        return self.library.tags_of(path) if self.library is not None and self.gate.visible(path) else []

    def tag(self, paths: list[str], add: list[str], remove: list[str] = ()) -> None:
        if self.library is None:
            return
        paths = [p for p in paths if self.gate.visible(p)]
        if add:
            self.library.tag(paths, add)
        if remove:
            self.library.untag(paths, remove)
        self.gate.reload()

    def toggle_favourite(self, paths: list[str]) -> bool | None:
        """Every one a favourite, or the missing ones become favourites; returns the new state (None: nothing to do)."""
        paths = [p for p in paths if self.gate.visible(p)]
        if self.library is None or not paths:
            return None
        on = not all(self.library.is_favourite(p) for p in paths)
        for p in paths:
            self.library.add_favourite(p) if on else self.library.remove_favourite(p)
        return on

    def tag_rows(self) -> list[tagging.NamespaceRow]:
        """The two-level list of tags, counted over the comics the gate lets through (not over every file the explorer tagged)."""
        counts: dict[str, int] = {}
        for e in self.entries():
            for name in e.tags:
                counts[name] = counts.get(name, 0) + 1
        groups: dict[str, list[tuple[str, int]]] = {}
        comics: dict[str, set[str]] = {}
        for e in self.entries():
            for name in e.tags:
                comics.setdefault(tagging.split_tag(name)[0], set()).add(e.path)
        for name, n in counts.items():
            groups.setdefault(tagging.split_tag(name)[0], []).append((name, n))
        return [tagging.NamespaceRow(ns, tuple(sorted(groups[ns], key=lambda t: tagging.split_tag(t[0])[1].lower())), len(comics[ns]))
                for ns in sorted(groups, key=lambda n: (n == "", n.lower()))]

    def carry(self, old: str, new: str) -> None:
        """A converted file takes the place of the old one: its tags, favourite, collections, order under a tag and reading place."""
        self.gate.moved([(old, new)])
        if self.library is not None:
            self.library.moved([(old, new)])
        place = self.store.get(old)
        if place is not None:
            self.store.put(new, place.position, place.total, finished=place.finished)
            self.store.forget(old)
            self.store.flush()

    def complete(self, text: str) -> str:
        if self.library is None:
            return text
        names = SimpleNamespace(all_tags=lambda: [(t, n) for t, n in self.library.all_tags() if self.gate.visible_tag(t)])
        return tagging.complete(text, names)

    def colours(self) -> dict[str, int]:
        return self.library.colours() if self.library is not None else {}

    # --- managing the tag vocabulary (it is shared with the explorer: a change reaches every file carrying the tag)
    def set_colour(self, namespace: str, slot: int | None) -> None:
        if self.library is not None:
            self.library.set_colour(namespace, slot)

    def rename_tag(self, old: str, new: str) -> None:
        """Rename a tag; when `new` exists already the two merge."""
        if self.library is not None and tagging.merge_tag(self.library, old, new):
            self.gate.renamed("tags", old, normalize_tag(new))
            self.gate.reload()

    def rename_namespace(self, old: str, new: str) -> bool:
        """False when it cannot be done now."""
        if self.library is None or not self.gate.namespace_free(old):
            return False
        names = [t for t, _ in self.library.all_tags() if tagging.split_tag(t)[0].lower() == old.strip().lower()]
        if tagging.rename_namespace(self.library, old, new):
            for name in names:
                self.gate.renamed("tags", name, normalize_tag(f"{new}:{tagging.split_tag(name)[1]}"))
            self.gate.reload()
        return True

    def delete_tags(self, names: list[str]) -> None:
        if self.library is not None:
            for name in names:
                if self.gate.visible_tag(name):
                    self.library.delete_tag(name)
                    self.gate.removed("tags", name)
            self.gate.reload()

    # --- collections: named reading lists in an order the owner chose (through the gate, like everything)
    def collection_rows(self) -> list[col.Collection]:
        """The collections, each counting the comics of the library it holds that the gate lets through."""
        if self.library is None:
            return []
        known = {i.path for i in self.index.items("comics") if not _unread_archive(i)}
        return [col.Collection(c.id, c.name, sum(1 for p in col.paths(self.library, c.id) if p in known and self.gate.visible(p)))
                for c in col.all_collections(self.library) if self.gate.visible_collection(c.name)]

    def collection_entries(self, collection_id: int, filter: str = "all", tags=()) -> list[Entry]:
        """The comics of a collection in its own order."""
        if self.library is None or collection_id not in {c.id for c in self.collection_rows()}:
            return []
        by_path = {e.path: e for e in self.entries(filter, "title", tags)}
        return [by_path[p] for p in col.paths(self.library, collection_id) if p in by_path]

    def create_collection(self, name: str) -> int | None:
        return col.create(self.library, name) if self.library is not None else None

    def rename_collection(self, collection_id: int, name: str) -> bool:
        old = self._collection_name(collection_id)
        if self.library is None or not col.rename(self.library, collection_id, name):
            return False
        self.gate.renamed("collections", old, col.clean_name(name))
        self.gate.reload()
        return True

    def delete_collection(self, collection_id: int) -> None:
        if self.library is not None:
            name = self._collection_name(collection_id)
            col.delete(self.library, collection_id)
            self.gate.removed("collections", name)
            self.gate.reload()

    def _collection_name(self, collection_id: int) -> str:
        found = col.all_collections(self.library) if self.library is not None else []
        return next((c.name for c in found if c.id == collection_id), "")

    def add_to_collection(self, collection_id: int, paths: list[str]) -> int:
        """Returns how many comics were added (those already there, or hidden, are not)."""
        if self.library is None:
            return 0
        added = col.add(self.library, collection_id, [p for p in paths if self.gate.visible(p)])
        self.gate.reload()
        return added

    def remove_from_collection(self, collection_id: int, paths: list[str]) -> None:
        if self.library is not None:
            col.remove(self.library, collection_id, [p for p in paths if self.gate.visible(p)])
            self.gate.reload()

    def reorder_collection(self, collection_id: int, shown: list[str]) -> None:
        """Keep the order the owner gave to what the screen shows; comics hidden by the gate stay behind them, in their order."""
        if self.library is None:
            return
        hidden = [p for p in col.paths(self.library, collection_id) if p not in set(shown)]
        col.set_order(self.library, collection_id, [*shown, *hidden])

    # --- changing it
    def mark(self, path: str, finished: bool) -> None:
        item = self.index.item(path)
        if item is None or not self.gate.visible(path):
            return
        if not finished:
            self.store.forget(path)
            return
        pages = int(item.meta.get("pages") or 1)
        self.store.put(path, pages - 1, pages, finished=True)

    # --- one entry
    @staticmethod
    def _entry(item: Item, place) -> Entry:
        pages = int(item.meta.get("pages") or 0)
        if place is None:
            status, fraction, updated = "new", 0.0, 0.0
        elif place.finished:
            status, fraction, updated = "finished", 1.0, place.updated
        else:
            total = place.total or pages or 1
            status, fraction, updated = "reading", min(1.0, (place.position + 1) / total), place.updated
        return Entry(item.path, item.title or item.path, pages, status, fraction, updated)
