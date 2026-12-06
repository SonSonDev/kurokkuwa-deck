"""Lay out and draw the explorer: header, a row of panes (parent | list | preview, or two lists…), footer.

`compute_panes` is the single source of truth for geometry: the application uses it to know how many rows a pane shows
(paging, keeping the cursor visible) and `draw_explorer` uses it to draw, so the two can never disagree.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.status import status_text
from kurokkuwa_ui.itemview import NAME_ONLY, columns_for_width, draw_pane_items, pane_viewport
from kurokkuwa_ui.metrics import Metrics, Viewport, scroll_to
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.panes import PaneSpec, plan, split_widths
from kurokkuwa_ui.skin import Skin
from kurokkuwa_ui.views import Columns, FooterView, HeaderView, PreviewView

from .browser import BrowserState
from kurokkuwa_media.file_icons import icon_of

from .browser_screen import SORT_NAMES, crumbs_of, row_view
from .listing import Listing, SortSpec, list_dir
from kurokkuwa_core.i18n import tr_var, trn


@dataclass
class PaneGeometry:
    spec: PaneSpec
    rect: pygame.Rect                 # the whole pane
    title: str                        # "" = no title strip
    inner: pygame.Rect                # where the content goes (below the title strip)
    cols: Columns | None = None       # list panes: which columns fit
    vp: Viewport | None = None        # list panes: rows and columns that fit
    browser: int = -1                 # which browser a list pane shows (0, 1); -1 for parent and preview panes


def compute_panes(skin: Skin, m: Metrics, layout: str, proportions: str, browsers: list[BrowserState]) -> list[PaneGeometry]:
    content = skin.content_rect(m)
    specs = plan(layout, m.width_u, proportions)
    parts = split_widths(content.w, specs)
    dual = any(s.kind == "list2" for s in specs)
    out = []
    for spec, (x, w) in zip(specs, parts):
        rect = pygame.Rect(content.x + x, content.y, w, content.h)
        title = {"parent": tr("Parent"), "preview": tr("Preview")}.get(spec.kind, "")
        index = 1 if spec.kind == "list2" else 0 if spec.kind == "list" else -1
        if dual and index >= 0:
            title = os.path.basename(browsers[index].path.rstrip("/")) or "/"
        strip = skin.pane_title_h(m) if title else 0
        inner = pygame.Rect(rect.x + (1 if x else 0), rect.y + strip, rect.w - (1 if x else 0), max(1, rect.h - strip))
        geom = PaneGeometry(spec, rect, title, inner, browser=index)
        if spec.kind in ("list", "list2"):
            b = browsers[index]
            geom.cols = columns_for_width(m, inner.w)
            geom.vp = pane_viewport(skin, m, inner, b.view, geom.cols)
        elif spec.kind == "parent":
            geom.cols = NAME_ONLY
            geom.vp = pane_viewport(skin, m, inner, "list", NAME_ONLY)
        out.append(geom)
    return out


class ParentColumn:
    """The listing of the folder above, with the current folder marked; cached so that it is read once per change."""

    def __init__(self):
        self.top = 0
        self._key: tuple | None = None
        self._listing: Listing | None = None

    def entries(self, path: str, show_hidden: bool, sort: SortSpec, shown=lambda path, link=False: True):
        parent = os.path.dirname(path.rstrip("/"))
        if parent == path or not parent:
            return None, ()
        try:
            stamp = os.stat(parent).st_mtime_ns
        except OSError:
            return parent, ()
        key = (parent, stamp, show_hidden, sort)
        if key != self._key:
            res = list_dir(parent, show_hidden=show_hidden, sort=sort)
            self._key, self._listing = key, res if isinstance(res, Listing) else None
        return parent, tuple(e for e in (self._listing.entries if self._listing else ()) if shown(e.path, e.is_link))


def draw_explorer(p: Painter, geoms: list[PaneGeometry], browsers: list[BrowserState], active: int, parent: ParentColumn,
                  preview: PreviewView, *, hint_key: str, toast: str, playing: str = "", cut=frozenset(),
                  notes=lambda paths: {}, title: str = "", hint: str = "", icons: bool = True) -> None:
    skin, m = p.skin, p.m
    lay = skin.layout(m, col_heads=False)
    skin.paint_background(p)
    b = browsers[active]
    n_sel = len(b.selected)
    meta = trn("{n} item", "{n} items", len(b.entries)) + (("  ·  " + tr("{n} selected", n=n_sel)) if n_sel else "")
    crumbs = crumbs_of(b.path) + b.crumbs_inside()
    if b.results is not None:
        src = b.results.source
        state = tr("searching…") if src.running else tr("limit reached, refine the search") if getattr(src, "truncated", False) else ""
        crumbs = (b.results.title,)
        meta += ("  ·  " + state) if state else ""
    if b.filter:
        meta += "  ·  " + tr("filter: {text}", text=b.filter)
    skin.paint_header(p, pygame.Rect(0, 0, m.width, lay.header_h),
                      HeaderView(title or tr("Kurokkuwa · Files"), status_text(), crumbs, meta, highlight=bool(n_sel) or b.results is not None))
    for i, g in enumerate(geoms):
        skin.paint_pane_frame(p, g.rect, g.title, g.browser == active and g.title != "" and g.browser >= 0, i == 0)
        if g.spec.kind in ("list", "list2"):
            _draw_list(p, g, browsers[g.browser], g.browser == active, cut, notes, icons)
        elif g.spec.kind == "parent":
            _draw_parent(p, g, b, parent, icons)
        else:
            cur = browsers[active].current
            skin.paint_preview(p, g.inner, replace(preview, icon_id=icon_of(cur.name, cur.is_dir)) if icons and cur and preview.kind != "empty" else preview)
    arrow = "↓" if b.sort.reverse else "↑"
    status = tr("sort: {key} {arrow}", key=tr_var(SORT_NAMES[b.sort.key.value]), arrow=arrow) + (("  ·  " + tr("hidden shown")) if b.show_hidden else "")
    status = f"{playing}  ·  {status}" if playing else status
    status = f"{hint}  ·  {status}" if hint else status
    skin.paint_footer(p, pygame.Rect(0, m.height - lay.footer_h, m.width, lay.footer_h), FooterView(hint_key, tr("shortcuts"), status, toast))


def _draw_list(p: Painter, g: PaneGeometry, b: BrowserState, is_active: bool, cut, notes, icons: bool = True) -> None:
    skin = p.skin
    if b.error:
        skin.paint_message(p, g.inner, tr("Cannot show this folder"), b.error)
    elif not b.entries:
        searching = b.results is not None and b.results.source.running
        skin.paint_message(p, g.inner, tr("Searching…") if searching else tr("No match") if (b.filter or b.results) else tr("This folder is empty"), "")
    else:
        vp = g.vp
        per_row = vp.columns if b.view == "grid" else 1
        first = b.top * per_row
        last = min(len(b.entries), first + vp.rows * per_row)
        shown = notes([b.entries[i].path for i in range(first, last)])
        views = [row_view(i, b.entries[i], is_active and i == b.cursor, b.entries[i].path in b.selected, b.entries[i].path in cut,
                          shown.get(b.entries[i].path, ""), icons)
                 for i in range(first, last)]
        cols = replace(g.cols, marking=bool(b.selected), icons=icons) if g.cols is not None else None
        draw_pane_items(p, g.inner, views, vp, b.view, b.top, len(b.entries), cols)


def _draw_parent(p: Painter, g: PaneGeometry, b: BrowserState, parent: ParentColumn, icons: bool = True) -> None:
    skin = p.skin
    path, entries = parent.entries(b.path, b.show_hidden, b.sort, b.shown)
    if not entries:
        skin.paint_message(p, g.inner, tr("Top of the disk") if path is None else tr("Nothing here"), "")
        return
    name = os.path.basename(b.path.rstrip("/"))
    current = next((i for i, e in enumerate(entries) if e.name == name), 0)
    parent.top = scroll_to(parent.top, current, g.vp.rows, len(entries))
    rows = [row_view(i, entries[i], i == current, False, icons=icons) for i in range(parent.top, min(len(entries), parent.top + g.vp.rows))]
    draw_pane_items(p, g.inner, rows, g.vp, "list", parent.top, len(entries), replace(g.cols, icons=icons))
