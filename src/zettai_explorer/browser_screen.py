"""Turn a BrowserState into view models and draw the whole browser screen through the skin."""
from __future__ import annotations

import os

import pygame

from zettai_core.formatting import format_date, format_size
from zettai_core.i18n import N_, tr, trn, tr_var
from zettai_core.status import status_text
from zettai_ui.itemview import columns_for, draw_items, viewport_for
from zettai_ui.metrics import Viewport
from zettai_ui.painter import Painter
from zettai_ui.views import FooterView, HeaderView, RowView

from .browser import BrowserState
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


def row_view(i: int, e: Entry, focused: bool, selected: bool, cut: bool = False) -> RowView:
    stem, ext = os.path.splitext(e.name) if not e.is_dir else (e.name, "")
    size = "" if e.is_dir else format_size(e.size)
    date = format_date(e.mtime, short=True)
    meta = tr("Folder") if e.is_dir else f"{size}  ·  {date}"
    return RowView(i, e.name, stem or e.name, ext if stem else "", e.kind, e.is_dir, size, date, meta, focused, selected, cut)


def viewport(p_skin, metrics, st: BrowserState) -> Viewport:
    return viewport_for(p_skin, metrics, st.view)


def draw_browser(p: Painter, st: BrowserState, vp: Viewport, *, hint_key: str, toast: str, cut: frozenset | set = frozenset()) -> None:
    skin, m = p.skin, p.m
    lay = skin.layout(m, col_heads=st.view == "list")
    skin.paint_background(p)
    n_sel = len(st.selected)
    meta = trn("{n} item", "{n} items", len(st.entries)) + (("  ·  " + tr("{n} selected", n=n_sel)) if n_sel else "")
    skin.paint_header(p, pygame.Rect(0, 0, m.width, lay.header_h),
                      HeaderView(tr("Zettai · Files"), status_text(), crumbs_of(st.path), meta, highlight=bool(n_sel)))
    if lay.col_head_h:
        skin.paint_col_heads(p, pygame.Rect(0, lay.header_h, m.width, lay.col_head_h), columns_for(m))
    if st.error:
        skin.paint_message(p, lay.body, tr("Cannot show this folder"), st.error)
    elif not st.entries:
        skin.paint_message(p, lay.body, tr("This folder is empty"), "")
    else:
        per_row = vp.columns if st.view == "grid" else 1
        first = st.top * per_row
        last = min(len(st.entries), first + vp.rows * per_row)
        views = [row_view(i, st.entries[i], i == st.cursor, st.entries[i].path in st.selected, st.entries[i].path in cut)
                 for i in range(first, last)]
        draw_items(p, views, vp, st.view, st.top, len(st.entries))
    arrow = "↓" if st.sort.reverse else "↑"
    status = tr("sort: {key} {arrow}", key=tr_var(SORT_NAMES[st.sort.key.value]), arrow=arrow) + (("  ·  " + tr("hidden shown")) if st.show_hidden else "")
    skin.paint_footer(p, pygame.Rect(0, m.height - lay.footer_h, m.width, lay.footer_h),
                      FooterView(hint_key, tr("shortcuts"), status, toast))
