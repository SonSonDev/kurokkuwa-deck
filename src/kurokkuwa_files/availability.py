"""Which actions of the explorer can do something now, so the Actions menu offers no other (the shortcuts help still lists
every action, and pressing a key for one that does not apply says why). Pure: no Pygame."""
from __future__ import annotations

import os
from dataclasses import dataclass

from .archives import archive_kind


@dataclass(frozen=True)
class Facts:
    """What the explorer shows and holds when the menu opens."""
    entries: bool = False             # the list is not empty
    current: object = None            # the entry under the cursor
    targets: tuple[str, ...] = ()     # the selection, else the entry under the cursor
    selected: bool = False
    archive: bool = False             # looking inside an archive: read-only
    results: bool = False             # a list of results, not a folder
    has_parent: bool = True
    back: bool = False
    forward: bool = False
    clipboard: bool = False
    undo: bool = False
    two_lists: bool = False
    music: bool = False               # something plays in the background


def facts_of(browser, *, clipboard: bool, undo: bool, two_lists: bool, music: bool) -> Facts:
    archive, results = browser.site is not None, browser.results is not None
    return Facts(entries=bool(browser.entries), current=browser.current, targets=tuple(browser.targets()),
                 selected=bool(browser.selected), archive=archive, results=results,
                 has_parent=archive or results or os.path.dirname(browser.path) != browser.path,
                 back=bool(browser._back), forward=bool(browser._forward),         # the browser's own history, only read
                 clipboard=clipboard, undo=undo, two_lists=two_lists,
                 music=music)


def _writes(f: Facts) -> bool:
    """Something to act on that can be changed."""
    return bool(f.targets) and not f.archive


def _folder(f: Facts) -> bool:
    """A real folder is shown: things can be created or looked for in it."""
    return not f.archive and not f.results


def _extractable(f: Facts) -> bool:
    return bool(f.targets) if f.archive else any(archive_kind(os.path.basename(t)) and os.path.isfile(t) for t in f.targets)


def _file(f: Facts) -> bool:
    return f.current is not None and not f.current.is_dir


_RULES = {
    "browser.open": lambda f: f.current is not None,
    "browser.open_with": lambda f: _file(f) and not f.archive,
    "browser.edit": lambda f: _file(f) and not f.archive,
    "file.properties": _writes,
    "browser.new_folder": _folder,
    "browser.new_file": _folder,
    "file.paste": lambda f: f.clipboard and _folder(f),
    "file.copy_other": lambda f: f.two_lists and _writes(f),
    "file.move_other": lambda f: f.two_lists and _writes(f),
    "file.undo": lambda f: f.undo,
    "select.toggle": lambda f: f.entries,
    "select.extend_up": lambda f: f.entries,
    "select.extend_down": lambda f: f.entries,
    "select.all": lambda f: f.entries,
    "select.invert": lambda f: f.entries,
    "select.none": lambda f: f.selected,
    "browser.parent": lambda f: f.has_parent,
    "browser.back": lambda f: f.back,
    "browser.forward": lambda f: f.forward,
    "pane.switch": lambda f: f.two_lists,
    "browser.duplicates": _folder,
    "browser.exclude": _folder,
    "file.extract": _extractable,
    "file.cbz": _writes,
    **{a: _writes for a in ("file.copy", "file.cut", "file.rename", "file.trash", "file.delete", "file.copy_path", "file.favourite",
                            "file.tag", "file.zip")},
}


def available(action: str, f: Facts) -> bool:
    if action.startswith("media."):
        return f.music
    rule = _RULES.get(action)
    return bool(rule(f)) if rule else True
