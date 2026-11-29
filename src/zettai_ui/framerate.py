"""How often a loop draws: calmly while nothing moves (a still screen costs the battery), as often as a screen refreshes while
something does (a page sliding, a strip gliding). A layer says it is moving with an `animating` property."""
from __future__ import annotations

from collections.abc import Sequence

IDLE_FPS = 30
MOVING_FPS = 60


def frame_rate(layers: Sequence[object]) -> int:
    """The frame rate for the loop: MOVING_FPS when the top layer is animating, else IDLE_FPS."""
    top = layers[-1] if layers else None
    return MOVING_FPS if top is not None and getattr(top, "animating", False) else IDLE_FPS
