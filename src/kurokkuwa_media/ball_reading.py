"""What the ball does in a viewer: it follows a zoomed page continuously, and one roll at the edge of a page turns one page."""
from __future__ import annotations

from kurokkuwa_core.trackball import PAGE_DISTANCE, PAGE_PAUSE, SCROLL_SPEED, PageGesture


def px_per_count(get, extent: float) -> float:
    """How many pixels one count of the ball scrolls, for a window `extent` pixels long (the setting is a share of it per 100 counts)."""
    return SCROLL_SPEED.get(get("trackball.scroll_speed"), SCROLL_SPEED["normal"]) * extent / 100


class BallReading:
    """Mixin of the picture viewer (it needs `get`, `state`, `_geometry`, `_flip_x` and `go`)."""

    def ball_motion(self, dx: float, dy: float, now: float) -> None:
        """The ball follows a zoomed page continuously; what cannot move it (the whole page is on screen, or its edge is reached)
        turns a page, once for each roll."""
        g = self._geometry()
        if g is None:
            return
        iw, ih, vw, vh, enlarge = g
        lx, ly = self.state.limits(iw, ih, vw, vh, enlarge)
        sign = lambda v: 1 if v > 0 else -1
        can_x = lx > 0.5 and not (dx and self.state.at_edge("x", sign(dx), iw, ih, vw, vh, enlarge))
        can_y = ly > 0.5 and not (dy and self.state.at_edge("y", sign(dy), iw, ih, vw, vh, enlarge))
        if can_x or can_y:
            self.state.pan(dx * px_per_count(self.get, vw) if can_x else 0.0, dy * px_per_count(self.get, vh) if can_y else 0.0,
                           iw, ih, vw, vh, enlarge)
        self._roll = self.__dict__.setdefault("_roll", PageGesture())            # one gesture for the viewer: one roll, one page
        self._roll.configure(PAGE_DISTANCE.get(self.get("trackball.page_distance"), PAGE_DISTANCE["normal"]), PAGE_PAUSE)
        turn = self._roll.feed(0.0 if can_x else dx, 0.0 if can_y else dy, now)
        if turn is not None and self.get("pictures.ball") == "auto":
            axis, step = turn
            self.go(-step if axis == "x" and self._flip_x() else step)
