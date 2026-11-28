"""Draw the folder browser (list or grid) from a BrowserState. Layout follows the real window size."""
from __future__ import annotations

import pygame

from ..browser import BrowserState, Viewport
from ..formatting import format_date, format_size
from .draw import Painter
from .metrics import Metrics
from .theme import Theme, mix

HEADER_U, FOOTER_U, MARGIN_U = 54.0, 30.0, 12.0
TILE_U = 112.0


def body_rect(m: Metrics) -> pygame.Rect:
    top, bottom = m.px(HEADER_U), m.px(FOOTER_U)
    return pygame.Rect(0, top, m.width, max(1, m.height - top - bottom))


def viewport_for(m: Metrics, theme: Theme, view: str) -> Viewport:
    """How many rows and columns fit: needed before drawing, to move by pages and keep the cursor visible."""
    body = body_rect(m)
    if view == "grid":
        tile = m.px(TILE_U)
        return Viewport(rows=max(1, body.h // tile), columns=max(1, (body.w - 2 * m.px(MARGIN_U)) // tile))
    return Viewport(rows=max(1, body.h // m.px(theme.row)), columns=1)


def draw_browser(p: Painter, st: BrowserState, vp: Viewport, *, shortcut_hint: str, toast: str) -> None:
    _header(p, st)
    body = body_rect(p.m)
    if st.error:
        _message(p, body, "Cannot show this folder", st.error)
    elif not st.entries:
        _message(p, body, "This folder is empty", "")
    elif st.view == "grid":
        _grid(p, st, vp, body)
    else:
        _list(p, st, vp, body)
    _footer(p, st, shortcut_hint, toast)


def _header(p: Painter, st: BrowserState) -> None:
    m, t = p.m, p.theme
    pad = m.px(MARGIN_U) * 2
    title = st.path.rstrip("/").rsplit("/", 1)[-1] or "/"
    count = f"{len(st.selected)} selected" if st.selected else f"{len(st.entries)} items"
    right = p.text(count, "body", t.accent if st.selected else t.dim, (m.width - pad, m.px(HEADER_U) // 2),
                   anchor="midright", bold=bool(st.selected))
    avail = right.left - 2 * pad
    p.text(title, "title", t.text, (pad, m.px(8)), bold=True, max_w=avail, mode="middle")
    p.text(st.path, "small", t.dim, (pad, m.px(8) + p.line_h("title")), max_w=avail, mode="middle")
    pygame.draw.line(p.surface, t.surface2, (0, m.px(HEADER_U) - 1), (m.width, m.px(HEADER_U) - 1))


def _footer(p: Painter, st: BrowserState, shortcut_hint: str, toast: str) -> None:
    m, t = p.m, p.theme
    y = m.height - m.px(FOOTER_U) // 2
    pad = m.px(MARGIN_U) * 2
    pygame.draw.line(p.surface, t.surface2, (0, m.height - m.px(FOOTER_U)), (m.width, m.height - m.px(FOOTER_U)))
    left = p.text(shortcut_hint, "small", t.dim, (pad, y), anchor="midleft")
    if toast:
        p.text(toast, "small", t.accent, (m.width - pad, y), anchor="midright", max_w=m.width - left.right - 3 * pad)
        return
    arrow = "↓" if st.sort.reverse else "↑"
    state = f"{st.sort.key.value} {arrow}" + ("  ·  hidden shown" if st.show_hidden else "")
    p.text(state, "small", t.dim, (m.width - pad, y), anchor="midright")


def _message(p: Painter, body: pygame.Rect, title: str, detail: str) -> None:
    p.text(title, "title", p.theme.text, (body.centerx, body.centery - p.m.px(10)), anchor="center", bold=True)
    if detail:
        p.text(detail, "body", p.theme.dim, (body.centerx, body.centery + p.m.px(18)), anchor="center",
               max_w=body.w - 4 * p.m.px(MARGIN_U))


def _scrollbar(p: Painter, body: pygame.Rect, top: int, rows: int, total: int) -> None:
    if total <= rows:
        return
    w = max(2, p.m.px(3))
    h = max(p.m.px(24), body.h * rows // total)
    y = body.top + (body.h - h) * top // max(1, total - rows)
    p.rrect((body.right - w - p.m.px(3), y, w, h), mix(p.theme.bg, p.theme.dim, 0.7), radius=2)


def _list(p: Painter, st: BrowserState, vp: Viewport, body: pygame.Rect) -> None:
    m, t = p.m, p.theme
    row_h, gap, pad = m.px(t.row), m.px(3), m.px(MARGIN_U)
    wide = m.size_class != "compact"
    col_size, col_date = (m.px(84), m.px(150)) if wide else (0, 0)
    col_kind = m.px(84) if m.size_class == "expanded" else 0
    for i in range(vp.rows):
        idx = st.top + i
        if idx >= len(st.entries):
            break
        e = st.entries[idx]
        rect = pygame.Rect(pad // 2, body.top + i * row_h, body.w - pad, row_h - gap)
        focus, picked = idx == st.cursor, e.path in st.selected
        fill = mix(t.surface2, t.accent, 0.18) if picked else t.surface2 if focus else t.surface
        p.rrect(rect, fill, border=t.accent if focus else None, border_u=1.8)
        icon_s = round(rect.h * 0.66)
        icon = pygame.Rect(rect.x + pad, rect.centery - icon_s // 2, icon_s, icon_s)
        p.icon(icon, e.kind, e.name)
        if picked:
            p.check((icon.right - icon_s // 8, icon.top + icon_s // 8), max(6, icon_s // 5))
        x = icon.right + pad
        right = rect.right - pad
        for width, text in ((col_kind, e.kind if e.kind != "dir" else "folder"),
                            (col_date, format_date(e.mtime)),
                            (col_size, "" if e.is_dir else format_size(e.size))):
            if width:
                p.text(text, "small", t.dim, (right, rect.centery), anchor="midright", max_w=width - pad)
                right -= width
        name_w = right - x - pad
        if wide:
            p.text(e.name, "body", t.text, (x, rect.centery), anchor="midleft", bold=focus, max_w=name_w, mode="middle")
        else:
            meta = "Folder" if e.is_dir else f"{format_size(e.size)}  ·  {format_date(e.mtime, short=True)}"
            ny = rect.centery - p.line_h("small") // 2
            p.text(e.name, "body", t.text, (x, ny), anchor="midleft", bold=focus, max_w=name_w, mode="middle")
            p.text(meta, "small", t.dim, (x, ny + p.line_h("body") * 0.75), anchor="midleft", max_w=name_w)
    _scrollbar(p, body, st.top, vp.rows, len(st.entries))


def _grid(p: Painter, st: BrowserState, vp: Viewport, body: pygame.Rect) -> None:
    m, t = p.m, p.theme
    tile, pad = m.px(TILE_U), m.px(MARGIN_U)
    x0 = body.left + (body.w - vp.columns * tile) // 2
    for i in range(vp.rows * vp.columns):
        idx = st.top * vp.columns + i
        if idx >= len(st.entries):
            break
        e = st.entries[idx]
        cell = pygame.Rect(x0 + (i % vp.columns) * tile, body.top + (i // vp.columns) * tile, tile, tile).inflate(-pad // 2, -pad // 2)
        focus, picked = idx == st.cursor, e.path in st.selected
        fill = mix(t.surface2, t.accent, 0.18) if picked else t.surface2 if focus else t.surface
        p.rrect(cell, fill, border=t.accent if focus else None, border_u=1.8)
        s = round(cell.h * 0.52)
        icon = pygame.Rect(cell.centerx - s // 2, cell.top + pad // 2, s, s)
        p.icon(icon, e.kind, e.name)
        if picked:
            p.check((icon.right, icon.top), max(6, s // 5))
        p.text(e.name, "small", t.text, (cell.centerx, cell.bottom - pad // 2), anchor="midbottom", bold=focus,
               max_w=cell.w - pad, mode="middle")
    _scrollbar(p, body, st.top, vp.rows, -(-len(st.entries) // vp.columns))
