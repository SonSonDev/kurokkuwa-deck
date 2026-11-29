"""List a folder with sorting. Pure logic: no Pygame import. Errors are values, not exceptions."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from enum import Enum

from zettai_media.filekinds import kind_of


class SortKey(Enum):
    NAME = "name"
    SIZE = "size"
    DATE = "date"
    KIND = "kind"


@dataclass(frozen=True)
class SortSpec:
    key: SortKey = SortKey.NAME
    reverse: bool = False
    dirs_first: bool = True


@dataclass(frozen=True)
class Entry:
    name: str
    path: str
    is_dir: bool
    is_link: bool
    size: int  # bytes, 0 for a folder
    mtime: float
    kind: str  # "dir" for a folder, else see filekinds.kind_of


@dataclass(frozen=True)
class Listing:
    path: str
    entries: tuple[Entry, ...]


@dataclass(frozen=True)
class ListingError:
    path: str
    reason: str  # "not_found", "not_a_directory", "permission_denied" or "io_error"
    detail: str = ""


_DIGITS = re.compile(r"(\d+)").split  # compiled once: this runs for every entry of every sort


def natural_key(name: str) -> list:
    """Case-insensitive, digits compared as numbers: 'img2' < 'img10'."""
    parts = _DIGITS(name.casefold())
    parts[1::2] = [int(t) for t in parts[1::2]]  # split() puts the digit runs at the odd positions
    return parts


def _entry(de: os.DirEntry) -> Entry:
    is_link = de.is_symlink()
    try:
        is_dir = de.is_dir()  # follows links
        st = de.stat()
        size, mtime = (0 if is_dir else st.st_size), st.st_mtime
    except OSError:  # broken link or vanished file: still listed
        is_dir, size, mtime = False, 0, 0.0
    return Entry(de.name, de.path, is_dir, is_link, size, mtime, "dir" if is_dir else kind_of(de.name))


entry_of = _entry  # a directory entry as an Entry (used by the scanner)


def sort_entries(entries, spec: SortSpec = SortSpec()) -> list[Entry]:
    keys = {
        SortKey.NAME: lambda e: natural_key(e.name),
        SortKey.SIZE: lambda e: (e.size, natural_key(e.name)),
        SortKey.DATE: lambda e: (e.mtime, natural_key(e.name)),
        SortKey.KIND: lambda e: (e.kind, natural_key(e.name)),
    }
    ordered = sorted(entries, key=keys[spec.key], reverse=spec.reverse)
    if spec.dirs_first:  # stable: keeps the order inside each group
        ordered = [e for e in ordered if e.is_dir] + [e for e in ordered if not e.is_dir]
    return ordered


def list_dir(path: str, *, show_hidden: bool = False, sort: SortSpec = SortSpec()) -> Listing | ListingError:
    try:
        with os.scandir(path) as it:
            entries = [_entry(de) for de in it if show_hidden or not de.name.startswith(".")]
    except FileNotFoundError:
        return ListingError(path, "not_found")
    except NotADirectoryError:
        return ListingError(path, "not_a_directory")
    except PermissionError as exc:
        return ListingError(path, "permission_denied", str(exc))
    except OSError as exc:
        return ListingError(path, "io_error", str(exc))
    return Listing(path, tuple(sort_entries(entries, sort)))
