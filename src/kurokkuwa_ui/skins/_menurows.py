"""The default look of a menu row and of a strip of chips, from the palette alone (a skin gets its character from its colours,
fonts and metrics). Kept apart from skin.py, which has no room left."""
from __future__ import annotations

import pygame

from ..painter import Painter
from ..skin import Skin
from ..views import ChipsView, MenuRow

BOX_U = 11             # side of the box of a "box" or "sign" mark, in units
COLUMN_U = 16          # room kept for a mark before the label
CHIP_PAD_U = 7         # room at each side of a chip's label
CHIP_GAP_U = 4
ARROW_U = 12           # room kept at each end of the strip for the hint that it goes on


def draw_menu_row(p: Painter, skin: Skin, rect: pygame.Rect, v: MenuRow) -> None:
    pal, pad = skin.palette, p.m.px(skin.margin_u)
    bg, fg = skin.focus_colors() if v.focused else (None, pal.text)
    if bg:
        p.fill(rect, bg)
    right = rect.right - pad
    if v.hint:
        right = p.text(v.hint, "cell", fg if v.focused else pal.dim, (right, rect.centery), anchor="midright").left - pad
    x = rect.x + pad
    if v.checked is not None:
        _mark(p, v, pygame.Rect(x, rect.centery - p.m.px(BOX_U) // 2, p.m.px(BOX_U), p.m.px(BOX_U)), fg)
        x += p.m.px(COLUMN_U)
    p.text(v.label, "body", pal.dim if v.dim and not v.focused else fg, (x, rect.centery), anchor="midleft", bold=v.focused, max_w=right - x)


def _mark(p: Painter, v: MenuRow, box: pygame.Rect, fg) -> None:
    if v.mark == "tick":                                       # the first look, kept for every list that does not ask for another
        if v.checked:
            p.tick((box.x + p.m.px(5), box.centery), p.m.px(5), fg)
        return
    p.border(box, fg, 1)
    inner = box.inflate(-p.m.px(4), -p.m.px(4))
    if v.mark == "sign" and (v.checked or v.excluded):
        p.hline(inner.left, inner.right, inner.centery, fg, 1.6)
        if not v.excluded:
            p.vline(inner.centerx, inner.top, inner.bottom, fg, 1.6)
    elif v.checked:
        p.tick(box.center, p.m.px(4), fg)


def draw_chips(p: Painter, skin: Skin, rect: pygame.Rect, v: ChipsView) -> None:
    """The chips side by side, the active one filled; when they do not all fit, a window that keeps the active one in view."""
    pal, gap, pad, arrow = skin.palette, p.m.px(CHIP_GAP_U), p.m.px(CHIP_PAD_U), p.m.px(ARROW_U)
    if not v.labels:
        return
    widths = [p.text_w(label, "cell") + 2 * pad for label in v.labels]
    room = rect.w - 2 * p.m.px(skin.margin_u) - 2 * arrow
    active = min(max(v.active, 0), len(v.labels) - 1)
    first = 0
    while first < active and sum(widths[first:active + 1]) + gap * (active - first) > room:
        first += 1                                             # drop chips on the left until the active one fits
    x, last = rect.x + p.m.px(skin.margin_u) + arrow, first
    for i in range(first, len(v.labels)):
        if i > first and x + widths[i] > rect.right - p.m.px(skin.margin_u) - arrow:
            break
        last = i
        chip = pygame.Rect(x, rect.y + p.m.px(3), widths[i], rect.h - p.m.px(6))
        slot = v.slots[i] if i < len(v.slots) else None
        tint = skin.tag_colour(slot) if slot is not None and hasattr(skin, "tag_colour") else None
        if i == active:
            p.fill(chip, tint or pal.accent)
            p.text(v.labels[i], "cell", pal.bg if tint else pal.on_accent, chip.center, anchor="center", bold=True)
        else:
            p.border(chip, pal.line, 1)
            p.text(v.labels[i], "cell", tint or pal.dim, chip.center, anchor="center")
        x += widths[i] + gap
    if first > 0:
        p.text("<", "cell", pal.dim, (rect.x + p.m.px(skin.margin_u), rect.centery), anchor="midleft")
    if last < len(v.labels) - 1:
        p.text(">", "cell", pal.dim, (rect.right - p.m.px(skin.margin_u), rect.centery), anchor="midright")
