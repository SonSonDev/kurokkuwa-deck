"""The folders a media app scans, chosen by the user (the Gallery's pictures, Comics' books, the Player's music…).

They are the `roots` of the shared media index, one list per kind of medium. The first time an app asks for its kind, a
default folder is added (`~/Pictures`, `~/Comics`, `~/Music`, `~/Videos`) once: a user who removes them all keeps an empty
list. The screen is a checklist: the chosen folders are checked, nearby candidates (a Downloads folder, the memory card)
are offered unchecked, and a folder added by hand joins the list. Pure: no Pygame."""
from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .index import KINDS, MediaIndex
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

DEFAULT = {"pictures": "Pictures", "comics": "Comics", "music": "Music", "videos": "Videos"}
SUGGESTED = {"pictures": ("Pictures", "Downloads", "DCIM", "Documents", "Desktop"),
             "comics": ("Comics", "Books", "Downloads", "Documents"),
             "music": ("Music", "Downloads"),
             "videos": ("Videos", "Movies", "Downloads")}
MOUNT_PARENTS = ("/media", "/run/media")


def removable_mounts() -> list[str]:
    """Mounted memory cards and drives: `/media/<user>/<name>`, `/run/media/<user>/<name>`."""
    found = []
    for parent in MOUNT_PARENTS:
        try:
            for user in sorted(os.scandir(parent), key=lambda e: e.name):
                if user.is_dir():
                    found += [e.path for e in sorted(os.scandir(user.path), key=lambda e: e.name) if e.is_dir()]
        except OSError as exc:
            log.debug("removable_mounts: ignored %s", exc)
            continue
    return found


@dataclass(frozen=True)
class FolderRow:
    path: str
    checked: bool
    missing: bool = False      # chosen but not there now (an unplugged card): kept, shown as such


def _norm(path: str) -> str:
    return os.path.normpath(os.path.expanduser(path)).rstrip("/") or "/"


class LibraryFolders:
    def __init__(self, index: MediaIndex, kind: str, home: str | Path | None = None,
                 mounts: Callable[[], list[str]] = removable_mounts):
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        self.index, self.kind, self._mounts = index, kind, mounts
        self.home = _norm(str(home)) if home else os.path.expanduser("~")
        self._dropped: list[str] = []          # unchecked during this visit: still listed, so a mistake is one press away
        self.changed = False                   # the list differs from when this object was made
        self._ensure_default()

    def _ensure_default(self) -> None:
        key = f"folders-defaulted-{self.kind}"
        if self.index.meta_get(key):
            return
        if not self.index.roots(self.kind):
            self.index.add_root(self.kind, os.path.join(self.home, DEFAULT[self.kind]))
        self.index.meta_set(key, "1")

    # --- the list
    def chosen(self) -> list[str]:
        return self.index.roots(self.kind)

    def usable(self) -> list[str]:
        """The chosen folders that exist now: what the app scans."""
        return [p for p in self.chosen() if os.path.isdir(p)]

    def rows(self) -> list[FolderRow]:
        chosen = self.chosen()
        rows = [FolderRow(p, True, not os.path.isdir(p)) for p in chosen]
        seen = set(chosen)
        for p in self._dropped:
            if p not in seen:
                rows.append(FolderRow(p, False, not os.path.isdir(p)))
                seen.add(p)
        for p in self.suggestions():
            if p not in seen:
                rows.append(FolderRow(p, False))
                seen.add(p)
        return rows

    def suggestions(self) -> list[str]:
        out = [os.path.join(self.home, name) for name in SUGGESTED[self.kind]]
        return [p for p in [*out, *self._mounts()] if os.path.isdir(p)]

    # --- changing it
    def add(self, path: str) -> str:
        path = _norm(path)
        if path not in self.chosen():
            self.index.add_root(self.kind, path)
            self.changed = True
        return path

    def remove(self, path: str) -> None:
        path = _norm(path)
        if path in self.chosen():
            self.index.remove_root(self.kind, path)
            if path not in self._dropped:
                self._dropped.append(path)
            self.changed = True

    def settle(self) -> None:
        """The list was closed: what was unchecked during the visit is no longer offered."""
        self._dropped.clear()

    def toggle(self, path: str) -> bool:
        """Check or uncheck a folder; returns whether it is chosen now."""
        path = _norm(path)
        if path in self.chosen():
            self.remove(path)
            return False
        self.add(path)
        return True
