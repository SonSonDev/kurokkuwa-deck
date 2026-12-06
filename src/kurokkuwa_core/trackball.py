"""Turn the trackball's raw movement into discrete steps. Pure: no device, no Pygame (the reader and the apps feed it).

A trackball reports relative counts continuously; an interface works in steps. This engine accumulates counts into steps
with the behaviours the settings describe: a dead zone at the start of a roll, a lock on the main direction, a speed boost,
a pause after typing, activation only while a key is held, a reversed direction. Each step is a *chord* such as "ball+down"
that the application resolves through its keymap, so everything stays remappable and depends on the context.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .settings_store import SettingsStore

COUNTS_PER_STEP = {"very_low": 90, "low": 60, "medium": 40, "high": 26, "very_high": 16}
PAGE_FACTOR = 4  # in "page" mode one step needs this many times the distance of a normal step
# speed boost: multiplier = 1 + min(CAP, speed / SCALE), speed in counts per second
BOOST = {"off": (0.0, 1.0), "mild": (1.5, 1500.0), "strong": (4.0, 900.0)}
VERTICAL_CHORDS = {"focus": ("ball+up", "ball+down"), "scroll": ("ball+scrollup", "ball+scrolldown"),
                   "page": ("ball+pageup", "ball+pagedown")}
HORIZONTAL_CHORDS = {"focus": ("ball+left", "ball+right")}
MOTION_LOCK = 24         # counts of a roll after which `motion` keeps only its main direction
PAGE_DISTANCE = {"short": 40, "normal": 70, "long": 120}      # counts of one roll that turn a page
PAGE_PAUSE = 0.25      # seconds the ball must rest before another roll can turn a page
SCROLL_SPEED = {"slow": 0.15, "normal": 0.30, "fast": 0.50}   # share of the window a roll of 100 counts scrolls


@dataclass(frozen=True)
class TrackballConfig:
    enabled: bool = True
    activation: str = "always"
    vertical: str = "focus"
    horizontal: str = "off"
    counts_per_step: int = 40
    acceleration: str = "mild"
    invert: bool = False
    axis_lock: bool = True
    dead_zone: int = 6
    typing_guard_ms: int = 300
    idle_reset_ms: int = 250

    @classmethod
    def from_store(cls, store: SettingsStore) -> "TrackballConfig":
        g = lambda k: store.get("trackball." + k)
        return cls(g("enabled"), g("activation"), g("vertical"), g("horizontal"), COUNTS_PER_STEP[g("sensitivity")],
                   g("acceleration"), g("invert"), g("axis_lock"), g("dead_zone"), g("typing_guard"), g("idle_reset"))


@dataclass(frozen=True)
class BallStep:
    chord: str   # "ball+down", "ball+scrollup", "ball+pagedown", "ball+left"…
    count: int   # how many steps in a row (a fast roll gives several at once)


@dataclass
class BallStats:
    """What the test screen shows."""
    total_x: int = 0
    total_y: int = 0
    speed: float = 0.0           # counts per second
    state: str = "idle"          # idle, dead zone, rolling, blocked: <why>
    last: str = ""               # last steps produced, e.g. "ball+down ×2"
    steps: int = 0
    log: list = field(default_factory=list)


class TrackballEngine:
    def __init__(self, config: TrackballConfig = TrackballConfig()):
        self.config = config
        self.stats = BallStats()
        self._last_key = -1e9
        self._reset(0.0)

    def configure(self, config: TrackballConfig) -> None:
        self.config = config
        self._reset(self._last_t)

    def note_key(self, now: float) -> None:
        """A key was pressed (typing guard)."""
        self._last_key = now

    def _reset(self, now: float) -> None:
        self._gx = self._gy = 0.0        # counts since the roll started
        self._px = self._py = 0.0        # counts not yet turned into steps
        self._active = False             # the dead zone has been crossed
        self._axis: str | None = None
        self._mx = self._my = 0.0        # movement of the roll as `motion` gave it, to find its main direction
        self._maxis: str | None = None
        self._last_t = now

    def _admit(self, dx: int, dy: int, now: float, held: frozenset) -> bool:
        """Does this movement count at all (the ball is on, the key it needs is held, nobody is typing)?"""
        c, st = self.config, self.stats
        st.total_x += dx
        st.total_y += dy
        if not c.enabled:
            st.state = "blocked: off"
            return False
        if c.activation != "always" and c.activation not in held:
            self._reset(now)
            st.state = "blocked: " + c.activation
            return False
        if (now - self._last_key) * 1000 < c.typing_guard_ms:
            self._reset(now)
            st.state = "blocked: typing"
            return False
        return True

    def _advance(self, dx: int, dy: int, now: float) -> tuple[float, float] | None:
        """The movement once the dead zone is behind and the speed boost applied; None while still inside the dead zone."""
        c, st = self.config, self.stats
        gap = now - self._last_t
        if gap * 1000 > c.idle_reset_ms:
            self._reset(now)
        dt = min(max(now - self._last_t, 0.004), 0.1) if self._last_t > 0 and gap < 1 else 0.016
        self._last_t = now
        st.speed = 0.5 * st.speed + 0.5 * (math.hypot(dx, dy) / dt)
        self._gx += dx
        self._gy += dy
        if not self._active:
            mag = math.hypot(self._gx, self._gy)
            if mag <= c.dead_zone:
                st.state = "dead zone"
                return None
            self._active = True
            keep = (mag - c.dead_zone) / mag
            st.state = "rolling"
            return self._gx * keep, self._gy * keep
        boost = self._boost(st.speed)
        st.state = "rolling"
        return dx * boost, dy * boost

    def motion(self, dx: int, dy: int, now: float, held: frozenset = frozenset()) -> tuple[float, float] | None:
        """For a view that follows the ball continuously (a strip, a zoomed page): the movement in counts, with the dead zone, the
        speed boost, the direction and the lock on the main direction applied. None when it does not count."""
        if not self._admit(dx, dy, now, held):
            return None
        moved = self._advance(dx, dy, now)
        if moved is None:
            return None
        mx, my = moved
        c = self.config
        if c.axis_lock:                                      # decided once, early in the roll, then the other direction is ignored
            self._mx, self._my = self._mx + mx, self._my + my
            if self._maxis is None and max(abs(self._mx), abs(self._my)) >= MOTION_LOCK:
                self._maxis = "y" if abs(self._my) >= abs(self._mx) else "x"
            if self._maxis == "y":
                mx = 0.0
            elif self._maxis == "x":
                my = 0.0
        return (-mx, -my) if c.invert else (mx, my)

    def feed(self, dx: int, dy: int, now: float, held: frozenset = frozenset()) -> list[BallStep]:
        """Movement since the last call, at time `now` (seconds); `held` = modifiers down ("shift", "ctrl", "alt")."""
        c, st = self.config, self.stats
        if not self._admit(dx, dy, now, held):
            return []
        moved = self._advance(dx, dy, now)
        if moved is None:
            return []
        self._px += moved[0]
        self._py += moved[1]
        if c.axis_lock:
            if self._axis is None and (abs(self._px) >= c.counts_per_step or abs(self._py) >= c.counts_per_step):
                self._axis = "y" if abs(self._py) >= abs(self._px) else "x"
            if self._axis == "y":
                self._px = 0.0
            elif self._axis == "x":
                self._py = 0.0
        out: list[BallStep] = []
        for axis, sign_chords, per_step in (("y", VERTICAL_CHORDS.get(c.vertical), c.counts_per_step * (PAGE_FACTOR if c.vertical == "page" else 1)),
                                            ("x", HORIZONTAL_CHORDS.get(c.horizontal), c.counts_per_step)):
            pending = self._py if axis == "y" else self._px
            n = int(abs(pending) // per_step)
            if not n:
                continue
            direction = 1 if pending > 0 else -1
            if sign_chords is None:  # this axis does nothing: drop its counts so they do not pile up
                pending -= direction * n * per_step
            else:
                if c.invert:
                    direction = -direction
                out.append(BallStep(sign_chords[1 if direction > 0 else 0], n))
                pending -= (1 if pending > 0 else -1) * n * per_step
            if axis == "y":
                self._py = pending
            else:
                self._px = pending
        if out:
            st.steps += sum(s.count for s in out)
            st.last = ", ".join(f"{s.chord} ×{s.count}" for s in out)
            st.log = (st.log + [st.last])[-6:]
        return out

    def _boost(self, speed: float) -> float:
        cap, scale = BOOST[self.config.acceleration]
        return 1.0 + min(cap, speed / scale) if cap else 1.0


class PageGesture:
    """One roll of the ball turns one page: enough movement in the main direction turns it, then nothing more happens until the
    ball has rested for `pause` seconds. Pure: the caller says how far and when."""

    def __init__(self, distance: float = 70, pause: float = 0.25):
        self.distance, self.pause = distance, pause
        self._x = self._y = 0.0
        self._last = -1e9
        self._done = False

    def configure(self, distance: float, pause: float) -> None:
        self.distance, self.pause = distance, pause

    def reset(self) -> None:
        self._x = self._y = 0.0
        self._done = False

    def feed(self, dx: float, dy: float, now: float) -> tuple[str, int] | None:
        """("y", 1) when a roll down turns a page forward, ("x", -1) when a roll left turns one back; None otherwise."""
        if now - self._last > self.pause:
            self.reset()
        if dx or dy:
            self._last = now
        if self._done:
            return None
        self._x += dx
        self._y += dy
        axis, total = ("y", self._y) if abs(self._y) >= abs(self._x) else ("x", self._x)
        if abs(total) < self.distance:
            return None
        self._done = True
        return axis, 1 if total > 0 else -1

