"""The turned view: the window is composed upright for a device held sideways, then turned onto the screen. Pure.

A side names where the top of what is shown lies on the device: "left" or "right"; "" is the normal view. Directions are
converted on the way in, so that "up" stays the top of what the user reads.
"""
from __future__ import annotations

ANGLES = {"left": 90, "right": -90}      # degrees counterclockwise to turn the composed picture
_KEYS = {"left": {"left": "up", "right": "down", "up": "right", "down": "left"},
         "right": {"right": "up", "left": "down", "up": "left", "down": "right"}}


def turned_chord(chord: str, side: str) -> str:
    """A chord ending in a direction ("left", "ctrl+wheel+up") as meant by someone reading the turned view."""
    table = _KEYS.get(side)
    if not table:
        return chord
    head, plus, last = chord.rpartition("+")
    return head + plus + table.get(last, last)


def turned_motion(dx: int, dy: int, side: str) -> tuple[int, int]:
    """A trackball movement in the turned view's own axes (so that its settings apply to what is seen)."""
    if side == "left":
        return -dy, dx
    if side == "right":
        return dy, -dx
    return dx, dy
