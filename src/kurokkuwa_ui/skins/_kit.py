"""Small helpers shared by the built-in skins."""
from __future__ import annotations

from collections.abc import Sequence

import pygame

from ..painter import Painter
from ..skin import Color


def split_columns(rect: pygame.Rect, pad: int, fixed: Sequence[int], flex_at: int) -> list[tuple[int, int]]:
    """(x, width) of each column across `rect` minus `pad` on both sides; `fixed` are pixel widths, the column
    `flex_at` takes what is left."""
    flex = max(0, rect.w - 2 * pad - sum(w for i, w in enumerate(fixed) if i != flex_at))
    out, x = [], rect.x + pad
    for i, w in enumerate(fixed):
        w = flex if i == flex_at else w
        out.append((x, w))
        x += w
    return out


def draw_crumbs(p: Painter, x: int, y: int, crumbs: Sequence[str], avail: int, role: str, color: Color, sep_color: Color,
                sep: str = "/") -> None:
    """Path pieces joined by coloured separators. Too long: leading pieces become an ellipsis, then the last one is cut."""
    gap = p.text_w(f" {sep} ", role, True)

    def total(items: list[str]) -> int:
        return sum(p.text_w(s, role, True) for s in items) + gap * (len(items) - 1)

    items = list(crumbs) or [""]
    dropped = False
    while len(items) > 1 and total(["…"] * dropped + items) > avail:
        items.pop(0)
        dropped = True
    items = ["…"] * dropped + items
    x0 = x
    for i, s in enumerate(items):
        last = i == len(items) - 1
        if last:
            s = p.fit(s, role, avail - (x - x0), bold=True, mode="middle")
        x = p.text(s, role, color, (x, y), bold=True).right
        if not last:
            x = p.text(f" {sep} ", role, sep_color, (x, y), bold=True).right


def monogram(name: str) -> str:
    return (name.strip()[:1] or "?").upper()


def data_columns(cols) -> list[str]:
    """Names of the data columns a row shows, in order: "kind", "size", "date" (none in compact two-line rows)."""
    if cols.compact:
        return []
    return [n for n, on in (("kind", cols.kind), ("size", cols.size), ("date", cols.date)) if on]
