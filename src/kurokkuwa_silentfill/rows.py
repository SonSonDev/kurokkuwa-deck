"""Turn items into view models: rows for the list, a preview for the pane. Pure (no Pygame: the picture is passed in)."""
from __future__ import annotations

import os
from datetime import datetime

from kurokkuwa_core.formatting import format_date, format_size
from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_core.file_icons import icon_of
from kurokkuwa_ui.views import PreviewView, RowView

from .client import Item

KIND_NAMES = {"file": N_("file"), "text": N_("text"), "link": N_("link")}
PREVIEW_LINES = 40


def epoch(iso: str | None) -> float:
    """Seconds since 1970 for a server timestamp (UTC ISO string); 0 when absent or unreadable."""
    if not iso:
        return 0.0
    try:
        return datetime.fromisoformat(iso).timestamp()
    except ValueError:
        return 0.0


def one_line(text: str, limit: int = 160) -> str:
    return " ".join(text.split())[:limit]


def _icon(item: Item, name: str) -> str:
    """A file by its name, a note as text, a link as a web page."""
    return icon_of(name) if item.kind == "file" else "text" if item.kind == "text" else "html"


def row_view(index: int, item: Item, focused: bool, icons: bool = False) -> RowView:
    name = item.title or one_line(item.body or "") or tr("(empty)")
    stem, ext = os.path.splitext(name) if item.kind == "file" else (name, "")
    size = format_size(item.size) if item.size is not None else ""
    date = format_date(epoch(item.created_at), short=True)
    pin = "* " if item.pinned else ""
    detail = (item.site or "") if item.kind == "link" else size
    meta = "  ·  ".join(x for x in (detail, date) if x)
    return RowView(index, pin + name, pin + (stem or name), ext if stem else "", tr_var(KIND_NAMES.get(item.kind, item.kind)),
                   False, size, date, meta, focused, icon_id=_icon(item, name) if icons else "")


def preview_view(item: Item | None, *, image=None, snippet: str = "", loading: bool = False) -> PreviewView:
    """What the preview pane shows for `item`; `image` is a Surface once its thumbnail arrived, `snippet` a text file's start."""
    if item is None:
        return PreviewView("empty")
    title = item.title or tr("(empty)")
    info = [(tr("Type"), tr_var(KIND_NAMES.get(item.kind, item.kind)))]
    if item.size is not None:
        info.append((tr("Size"), format_size(item.size)))
    if item.number is not None:
        info.append((tr("Number"), f"{item.number:03d}"))
    info.append((tr("Added"), format_date(epoch(item.created_at))))
    if item.expires_at:
        info.append((tr("Expires"), format_date(epoch(item.expires_at))))
    if item.tags:
        info.append((tr("Tags"), ", ".join(item.tags)))
    if item.kind == "text":
        lines = tuple((item.body or "").splitlines()[:PREVIEW_LINES])
        return PreviewView("text", tr("Text"), "", tuple(info[1:]), lines, None, "")
    if item.kind == "link":
        return PreviewView("info", title, item.site or "", tuple(info[1:]), (item.body or "",), image, "")
    if snippet:
        return PreviewView("text", title, item.mime or "", tuple(info[1:]), tuple(snippet.splitlines()[:PREVIEW_LINES]), None, "")
    note = tr("Loading…") if loading else ""
    return PreviewView("info", title, item.mime or "", tuple(info[1:]), (), image, note)

