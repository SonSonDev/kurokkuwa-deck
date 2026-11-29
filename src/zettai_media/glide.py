"""Smooth motion without a window: a distance still to travel that eases to zero.

The viewer knows where it *is* (the page being read, the place in a strip) the moment a key is pressed; what it shows follows
a little behind and catches up. `Glide` is that lag. It is a critically damped spring (no bounce), solved in closed form, so:

 - it does not depend on the frame rate (a slow frame just moves further);
 - a push while it is moving adds to the distance and keeps the speed: the picture never jumps, however fast the keys repeat;
 - a push in the opposite direction brakes smoothly instead of snapping back.

Units are the caller's: pixels for a strip, pages for a page turn. Time is passed in (`now`, in seconds), never read here."""
from __future__ import annotations

import math

SETTLE = 6.6          # (1 + w t) e^(-w t) is under 1 % at w t = 6.6: `duration` is when the motion is done for the eye
MAX_STEP = 0.05       # seconds: a frame that was slow to draw slows the motion down instead of making the picture leap


class Glide:
    def __init__(self, duration: float = 0.3, epsilon: float = 0.3):
        """`duration` seconds to settle (0: no animation). `epsilon`: a remaining distance below this is nothing."""
        self.duration, self.epsilon = duration, epsilon
        self.offset = 0.0           # distance the display still lags behind the real position (signed)
        self.velocity = 0.0         # its rate of change per second
        self._at: float | None = None

    @property
    def active(self) -> bool:
        return self.offset != 0.0 or self.velocity != 0.0

    @property
    def omega(self) -> float:
        return SETTLE / self.duration if self.duration > 0 else math.inf

    def snap(self) -> None:
        """Arrive at once (a jump to another place: nothing worth animating)."""
        self.offset = self.velocity = 0.0

    def step(self, now: float) -> float:
        """Move time on to `now`; returns what is left to travel."""
        if not self.active or self._at is None:
            self._at = now
            return self.offset
        dt = min(max(now - self._at, 0.0), MAX_STEP)
        self._at = now
        if dt == 0.0:
            return self.offset
        w = self.omega
        e = math.exp(-w * dt)
        push = self.velocity + w * self.offset
        self.offset, self.velocity = (self.offset + push * dt) * e, (self.velocity - w * push * dt) * e
        if abs(self.offset) < self.epsilon and abs(self.velocity) < self.epsilon * w:
            self.snap()
        return self.offset

    def hold(self, now: float) -> None:
        """Let time pass without moving (what is to be shown next is not ready): the motion resumes from where it stopped."""
        self._at = now

    def push(self, delta: float, now: float) -> None:
        """The real position moved by `delta`: the display now lags that much more, from where it is now."""
        if delta == 0.0:
            return
        if self.duration <= 0:
            self.snap()
            return
        self.step(now)
        if not self.active:
            self._at = now
        self.offset += delta
