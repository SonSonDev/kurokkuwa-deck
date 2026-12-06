"""Turn the explorer's data into view models: path crumbs, one row per entry."""
from __future__ import annotations

import os

from kurokkuwa_core.formatting import format_date, format_size
from kurokkuwa_core.i18n import N_, tr
from kurokkuwa_ui.views import RowView

from kurokkuwa_media.file_icons import icon_of

from .listing import Entry


SORT_NAMES = {"name": N_("name"), "size": N_("size"), "date": N_("date"), "kind": N_("type")}


def crumbs_of(path: str) -> tuple[str, ...]:
    """('~', 'Images', 'Holidays'): the path from the home folder when inside it, else from the root."""
    home = os.path.expanduser("~")
    if path == home or path.startswith(home + os.sep):
        rel = os.path.relpath(path, home)
        return ("~",) + (() if rel == "." else tuple(rel.split(os.sep)))
    parts = tuple(p for p in path.split(os.sep) if p)
    return parts or ("/",)


def row_view(i: int, e: Entry, focused: bool, selected: bool, cut: bool = False, note: str = "", icons: bool = False) -> RowView:
    stem, ext = os.path.splitext(e.name) if not e.is_dir else (e.name, "")
    size = "" if e.is_dir else format_size(e.size)
    date = format_date(e.mtime, short=True)
    meta = tr("Folder") if e.is_dir else f"{size}  ·  {date}"
    if note:
        meta += "  ·  " + note
    return RowView(i, e.name, stem or e.name, ext if stem else "", e.kind, e.is_dir, size, date, meta, focused, selected, cut=cut,
                   icon_id=icon_of(e.name, e.is_dir) if icons else "", link=e.is_link, hidden=e.name.startswith("."))
