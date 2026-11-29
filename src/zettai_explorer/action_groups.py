"""The sections of the explorer's action menu (Tab). Pure: no Pygame.

The menu opens on a short list of sections instead of every action at once. An action that is not listed here still shows up,
in a last section "More" (a test keeps that section empty so a new action gets a proper place)."""
from __future__ import annotations

from collections.abc import Iterable

from zettai_core.i18n import tr

# (key, English title, action ids in display order). Titles go through tr() where they are shown.
GROUPS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("open", "Open and create", ("browser.open", "browser.open_with", "browser.edit", "browser.new_folder", "browser.new_file",
                                 "file.properties")),
    ("files", "Copy, move, delete", ("file.copy", "file.cut", "file.paste", "file.copy_other", "file.move_other", "file.rename",
                                     "file.trash", "file.delete", "file.undo", "file.copy_path")),
    ("select", "Select", ("select.toggle", "select.extend_up", "select.extend_down", "select.all", "select.none", "select.invert")),
    ("goto", "Go to", ("browser.goto", "browser.parent", "browser.back", "browser.forward", "browser.places", "browser.search",
                       "browser.favourites", "browser.tags", "browser.show_kind", "browser.gallery", "browser.trash_view")),
    ("view", "View", ("browser.sort", "browser.view", "browser.layout", "browser.hidden", "browser.filter", "browser.refresh",
                      "pane.switch")),
    ("organise", "Favourites and tags", ("file.favourite", "file.tag", "browser.duplicates", "browser.exclude", "browser.excluded",
                                         "library.export", "library.import", "library.tidy")),
    ("archives", "Archives", ("file.extract", "file.zip")),
    ("music", "Background music", ("media.toggle", "media.next", "media.prev", "media.stop")),
)


def group_title(key: str, english: str) -> str:
    return {
        "open": tr("Open and create"), "files": tr("Copy, move, delete"), "select": tr("Select"), "goto": tr("Go to"),
        "view": tr("View"), "organise": tr("Favourites and tags"), "archives": tr("Archives"), "music": tr("Background music"),
        "more": tr("More"),
    }.get(key, english)


def grouped(available: Iterable[str]) -> list[tuple[str, str, list[str]]]:
    """[(key, English title, [action ids])] for the sections that have at least one available action, in menu order."""
    have = list(available)
    placed: set[str] = set()
    sections = []
    for key, title, ids in GROUPS:
        found = [a for a in ids if a in have]
        placed.update(found)
        if found:
            sections.append((key, title, found))
    rest = [a for a in have if a not in placed]
    if rest:
        sections.append(("more", "More", rest))
    return sections
