"""Screen metrics: one scale unit derived from the real pixel density, and Android-style size classes. Pure."""
from __future__ import annotations

from dataclasses import dataclass

BASE_PPI = 160.0     # at 160 ppi one unit is one pixel (Android's dp)
COMPACT_MAX = 600    # width in units: below = compact (phone portrait), below MEDIUM_MAX = medium, else expanded
MEDIUM_MAX = 840


@dataclass(frozen=True)
class Metrics:
    width: int
    height: int
    u: float  # pixels per unit

    def px(self, units: float) -> int:
        return max(1, round(units * self.u))

    @property
    def width_u(self) -> float:
        return self.width / self.u

    @property
    def height_u(self) -> float:
        return self.height / self.u

    @property
    def size_class(self) -> str:
        w = self.width_u
        return "compact" if w < COMPACT_MAX else "medium" if w < MEDIUM_MAX else "expanded"

    @property
    def landscape(self) -> bool:
        return self.width >= self.height


def make_metrics(width: int, height: int, ppi: float = BASE_PPI, user_scale: float = 1.0) -> Metrics:
    ppi = ppi if ppi and ppi > 0 else BASE_PPI
    return Metrics(max(1, width), max(1, height), max(0.5, ppi / BASE_PPI * min(3.0, max(0.5, user_scale))))


def scroll_to(top: int, cursor: int, visible: int, total: int) -> int:
    """New first visible row so that `cursor` is shown with the least movement, kept inside [0, total - visible]."""
    visible = max(1, visible)
    if cursor < top:
        top = cursor
    elif cursor >= top + visible:
        top = cursor - visible + 1
    return max(0, min(top, max(0, total - visible)))


@dataclass(frozen=True)
class Viewport:
    """What a list or grid currently shows: needed to move by a page or a grid row."""
    rows: int = 10
    columns: int = 1
