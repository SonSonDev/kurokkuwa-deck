"""Pane layouts: how many panes, in which proportions, for which window. Pure arithmetic, no drawing.

A *layout* is a row of panes. `single` is one list; `preview` is list | preview; `columns` is parent | list | preview (a
natural fit for the D-pad and the trackball: Left = parent, Right = enter, and the next level is always visible);
`dual` is two lists side by side. `auto` picks one from the window's width in units.
"""
from __future__ import annotations

from dataclasses import dataclass

LAYOUTS = ("auto", "single", "preview", "columns", "dual")
PROPORTIONS = ("balanced", "wide_list", "wide_preview")
MIN_WIDTH_U = {"single": 0, "preview": 460, "dual": 460, "columns": 600}   # narrowest window a layout is worth showing in
WIDE_WINDOW_U = 840


@dataclass(frozen=True)
class PaneSpec:
    kind: str        # "parent", "list", "preview", "list2"
    weight: float    # share of the width


_WEIGHTS = {
    "single": {"balanced": (1.0,), "wide_list": (1.0,), "wide_preview": (1.0,)},
    "preview": {"balanced": (0.55, 0.45), "wide_list": (0.65, 0.35), "wide_preview": (0.42, 0.58)},
    "columns": {"balanced": (0.22, 0.38, 0.40), "wide_list": (0.20, 0.48, 0.32), "wide_preview": (0.18, 0.30, 0.52)},
    "dual": {"balanced": (0.5, 0.5), "wide_list": (0.5, 0.5), "wide_preview": (0.5, 0.5)},
}
_KINDS = {"single": ("list",), "preview": ("list", "preview"), "columns": ("parent", "list", "preview"), "dual": ("list", "list2")}


def effective_layout(setting: str, width_u: float) -> str:
    """The layout to use: `auto` by width, and a forced layout that would not fit falls back to a narrower one."""
    if setting not in LAYOUTS or setting == "auto":
        setting = "single" if width_u < MIN_WIDTH_U["preview"] else "columns" if width_u >= WIDE_WINDOW_U else "preview"
    while width_u < MIN_WIDTH_U[setting]:
        setting = {"columns": "preview", "preview": "single", "dual": "single"}[setting]
    return setting


def plan(setting: str, width_u: float, proportions: str = "balanced") -> list[PaneSpec]:
    layout = effective_layout(setting, width_u)
    weights = _WEIGHTS[layout].get(proportions) or _WEIGHTS[layout]["balanced"]
    return [PaneSpec(k, w) for k, w in zip(_KINDS[layout], weights)]


def split_widths(total: int, specs: list[PaneSpec]) -> list[tuple[int, int]]:
    """(x offset, width) of each pane across `total` pixels; the last pane takes the rounding remainder."""
    out, x, sum_w = [], 0, sum(s.weight for s in specs)
    for i, s in enumerate(specs):
        w = total - x if i == len(specs) - 1 else round(total * s.weight / sum_w)
        out.append((x, w))
        x += w
    return out
