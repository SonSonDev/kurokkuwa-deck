"""Which shelf actions mean something right now. The Actions menu lists only those, so no entry is there that would do nothing
(« Reorder » outside a collection, « Rename the tag » outside the Tags view…); the shortcuts help still lists every action,
and pressing a key for one that does not apply says what to do. Pure: no Pygame."""
from __future__ import annotations

from kurokkuwa_media.comic_convert import can_convert

from .state import ShelfState


def _acts_on_comics(s: ShelfState) -> bool:
    """A grid of covers with a comic under the focus or a selection: what tagging, marking, collecting… apply to."""
    return s.zone != "rail" and not s.is_list and (bool(s.selected) or s.current is not None)


def available(s: ShelfState, action: str, collections_ok: bool = True) -> bool:
    """`collections_ok` is false when the library of tags and collections could not be opened."""
    if action in ("shelf.view_next", "shelf.sort", "shelf.rescan"):
        return True
    if action == "shelf.folders":                                     # in the settings; also here while the shelf is empty
        return not s.is_list and not s.entries
    if action in ("shelf.bigger", "shelf.smaller"):
        return not s.is_list
    if action in ("shelf.filter_next", "shelf.filter_prev"):
        return not s.is_list and s.view != "continue"                 # « Continue reading » is a filter of its own
    if action == "shelf.undo_tags":
        return collections_ok and _acts_on_comics(s)
    if action == "shelf.filter_tags":
        return not s.is_list and s.view != "continue" and collections_ok
    if action == "shelf.open":
        return s.zone == "rail" or s.is_list or s.current is not None
    if action == "shelf.read_now":
        return s.zone == "grid" and not s.is_list and s.current is not None
    if action == "shelf.vault":
        if s.view == "tags":
            return s.browser.current is not None and s.browser.current.kind == "tag"
        if s.view == "collections" and s.collection is None:
            return s.clist.current is not None and s.clist.current.kind == "collection"
        return _acts_on_comics(s)
    if action == "shelf.mark":
        return _acts_on_comics(s)
    if action in ("shelf.select", "shelf.select_all"):
        return s.zone != "rail" and not s.is_list and bool(s.entries)
    if action in ("shelf.tag", "shelf.favourite", "shelf.collect"):
        return _acts_on_comics(s) and (collections_ok or action == "shelf.favourite")
    if action == "shelf.convert":
        e = s.current if s.zone == "grid" and not s.is_list else None
        return e is not None and can_convert(e.path)
    if action == "shelf.reorder":
        return s.reorder_scope() is not None and s.zone == "grid" and s.current is not None
    if action in ("manage.rename", "manage.delete"):
        if s.view == "tags":
            row = s.browser.current
            if row is None or row.kind in ("none", "show", "clear"):
                return False
            return row.kind == "tag" or bool(s.browser.namespace_under_cursor)
        if s.view == "collections":
            if s.collection is not None:
                return action == "manage.rename" or _acts_on_comics(s)         # inside: rename it; delete takes comics out
            row = s.clist.current
            return row is not None and row.kind == "collection"
        return False
    if action == "tags.merge":
        row = s.browser.current if s.view == "tags" else None
        return row is not None and row.kind == "tag"
    if action == "tags.colour":
        return s.view == "tags" and s.is_list and bool(s.browser.namespace_under_cursor) and s.browser.current.kind not in ("none", "show", "clear")
    if action == "tags.show":
        return s.view == "tags" and s.is_list and bool(s.browser.selection)
    if action == "tags.dedupe":
        return s.view == "tags" and s.is_list and bool(s.browser.look_alikes())
    if action == "tags.exclude":
        return s.view == "tags" and s.is_list and s.browser.current is not None and s.browser.current.kind in ("tag", "all")
    return True
