"""Actions of the Comics app, added to the common ones (see kurokkuwa_core.common_actions). The reader has its own, in
`kurokkuwa_media.actions`."""
from kurokkuwa_core.i18n import N_
from kurokkuwa_core.actions import Action, Context, action as _a
from kurokkuwa_core.common_actions import COMMON_ACTIONS, COMMON_CONTEXTS
from kurokkuwa_media.actions import MEDIA_ACTIONS, MEDIA_CONTEXTS

CONTEXTS: dict[str, Context] = {
    **COMMON_CONTEXTS,
    **MEDIA_CONTEXTS,
    "shelf": Context("list", "Shelf"),
}

COMICS_ACTIONS: tuple[Action, ...] = (
    _a("shelf.open", "Read", "shelf", "enter"),
    _a("shelf.read_now", "Read at once", "shelf", "shift+enter"),
    _a("shelf.select", "Select", "shelf", "space", "insert"),
    _a("shelf.select_all", "Select all", "shelf", "ctrl+a"),
    _a("shelf.tag", "Tags…", "shelf", "t"),
    _a("shelf.favourite", "Favourite", "shelf", "ctrl+d"),
    _a("tags.show", "Show the comics of the choice", "shelf", "ctrl+enter", "pause"),
    _a("tags.exclude", "Leave the tag out", "shelf", "x"),
    _a("tags.dedupe", "Merge look-alike tags…", "shelf", "alt+d"),
    _a("shelf.undo_tags", "Undo the last tag change", "shelf", "ctrl+z"),
    _a("shelf.filter_tags", "Show only a tag…", "shelf", "g"),
    _a("manage.rename", "Rename…", "shelf", "f2"),
    _a("manage.delete", "Delete or take out…", "shelf", "delete"),
    _a("tags.merge", "Merge into another tag…", "shelf", "alt+m"),
    _a("tags.colour", "Next colour of the namespace", "shelf", "c"),
    _a("shelf.collect", "Add to a collection…", "shelf", "a"),
    _a("shelf.convert", "Convert to CBZ…", "shelf", "k"),
    _a("shelf.vault", "Put in or out of the vault…", "shelf", "alt+v"),
    _a("shelf.reorder", "Reorder the comics…", "shelf", "r"),
    _a("shelf.mark", "Mark as read or unread", "shelf", "m"),
    _a("shelf.filter_next", "Next filter", "shelf", "]", "ctrl+right"),
    _a("shelf.filter_prev", "Previous filter", "shelf", "[", "ctrl+left"),
    _a("shelf.view_next", "Next view", "shelf", "v"),
    _a("shelf.sort", "Sort by…", "shelf", "s"),
    _a("shelf.bigger", "Bigger covers", "shelf", "=", "+"),
    _a("shelf.smaller", "Smaller covers", "shelf", "-"),
    _a("shelf.folders", "Choose the folders…", "shelf", "f"),
    _a("shelf.rescan", "Look for new comics", "shelf", "f5", "ctrl+r"),
)

ACTIONS: tuple[Action, ...] = COMMON_ACTIONS + MEDIA_ACTIONS + COMICS_ACTIONS

# The Actions menu opens on a few sections, never a flat list: (key, English title, action ids).
MENU_GROUPS = (
    ("read", N_("Read"), ("shelf.open", "shelf.read_now")),
    ("organise", N_("Organise"), ("shelf.select", "shelf.select_all", "shelf.tag", "shelf.undo_tags", "shelf.favourite", "shelf.collect", "shelf.reorder", "shelf.convert", "shelf.mark", "shelf.vault")),
    ("manage", N_("Tags and collections"), ("tags.show", "tags.exclude", "tags.dedupe", "manage.rename", "manage.delete", "tags.merge", "tags.colour")),
    ("view", N_("View"), ("shelf.view_next", "shelf.sort", "shelf.filter_tags", "shelf.filter_next", "shelf.filter_prev", "shelf.bigger", "shelf.smaller")),
    ("library", N_("Library"), ("shelf.folders", "shelf.rescan")),
)
