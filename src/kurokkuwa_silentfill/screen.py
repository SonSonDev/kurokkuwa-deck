"""Geometry and drawing of the list screen. Drawing goes through the skin; this module only decides what goes where."""
from __future__ import annotations

from dataclasses import dataclass, replace

import pygame

from kurokkuwa_core.i18n import tr, tr_var, trn
from kurokkuwa_core.status import status_text
from kurokkuwa_ui.itemview import columns_for_width, draw_pane_items, pane_viewport
from kurokkuwa_ui.metrics import Metrics, Viewport
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.panes import PaneSpec, plan, split_widths
from kurokkuwa_ui.skin import Skin
from kurokkuwa_ui.views import Columns, FooterView, HeaderView, PreviewView

from .rows import row_view
from .state import FILTER_LABELS, ListState


@dataclass
class Pane:
    spec: PaneSpec
    rect: pygame.Rect
    title: str
    inner: pygame.Rect
    cols: Columns | None = None
    vp: Viewport | None = None


def compute_panes(skin: Skin, m: Metrics, layout: str) -> list[Pane]:
    """The list, and the preview beside it when the layout (or the width, for `auto`) allows."""
    content = skin.content_rect(m)
    specs = plan("single" if layout == "single" else "preview" if layout == "preview" else "auto", m.width_u)
    specs = [s for s in specs if s.kind in ("list", "preview")]          # no parent column: there are no folders
    out = []
    for spec, (x, w) in zip(specs, split_widths(content.w, specs)):
        rect = pygame.Rect(content.x + x, content.y, w, content.h)
        title = tr("Preview") if spec.kind == "preview" else ""
        strip = skin.pane_title_h(m) if title else 0
        inner = pygame.Rect(rect.x + (1 if x else 0), rect.y + strip, rect.w - (1 if x else 0), max(1, rect.h - strip))
        pane = Pane(spec, rect, title, inner)
        if spec.kind == "list":
            pane.cols = columns_for_width(m, inner.w)
            pane.vp = pane_viewport(skin, m, inner, "list", pane.cols)
        out.append(pane)
    return out


def list_viewport(panes: list[Pane]) -> Viewport:
    return next(p.vp for p in panes if p.vp is not None)


def draw_screen(p: Painter, panes: list[Pane], st: ListState, preview: PreviewView, *, server: str, hint_key: str, toast: str,
                busy: bool, transfer: str = "", icons: bool = True) -> None:
    skin, m = p.skin, p.m
    lay = skin.layout(m, col_heads=False)
    skin.paint_background(p)
    shown = st.shown
    counts = st.counts()
    meta = trn("{n} item", "{n} items", len(shown))
    if st.filter != "all":
        meta += "  ·  " + tr_var(FILTER_LABELS[st.filter]).lower()
    if st.query:
        meta += "  ·  " + tr("search: {text}", text=st.query)
    if st.tag:
        meta += "  ·  #" + st.tag
    crumbs = (tr("Silent Fill"), tr_var(FILTER_LABELS[st.filter]))
    skin.paint_header(p, pygame.Rect(0, 0, m.width, lay.header_h),
                      HeaderView(tr("Kurokkuwa · Silent Fill"), status_text(), crumbs, meta, highlight=bool(st.query or st.tag)))
    for i, pane in enumerate(panes):
        skin.paint_pane_frame(p, pane.rect, pane.title, False, i == 0)
        if pane.spec.kind == "preview":
            skin.paint_preview(p, pane.inner, preview)
            continue
        if st.error and not shown:
            skin.paint_message(p, pane.inner, tr("Cannot reach the server"), st.error)
        elif not st.loaded:
            skin.paint_message(p, pane.inner, tr("Loading…"), "")
        elif not shown:
            skin.paint_message(p, pane.inner, tr("No match") if (st.query or st.tag or st.filter != "all") else tr("Nothing here yet"), "")
        else:
            vp = pane.vp
            first, last = st.top, min(len(shown), st.top + vp.rows)
            rows = [row_view(i, shown[i], i == st.cursor, icons) for i in range(first, last)]
            draw_pane_items(p, pane.inner, rows, vp, "list", st.top, len(shown), replace(pane.cols, icons=icons))
    pending = tr("working…") if busy else ""
    status = "  ·  ".join(x for x in (transfer, pending, " ".join(f"{tr_var(FILTER_LABELS[f])} {n}" for f, n in counts.items() if f != "all" and n)) if x)
    skin.paint_footer(p, pygame.Rect(0, m.height - lay.footer_h, m.width, lay.footer_h), FooterView(hint_key, tr("shortcuts"), status, toast))
