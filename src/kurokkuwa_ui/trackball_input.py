"""The trackball as the applications use it: settings + engine + reader, polled once per frame."""
from __future__ import annotations

import time
from collections.abc import Callable

from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_core.trackball import BallStep, TrackballConfig, TrackballEngine

from .layers import CLOSE, ActionListLayer
from .turn import turned_motion
from .views import MenuRow

_STATES = {"idle": N_("waiting"), "dead zone": N_("inside the dead zone"), "rolling": N_("rolling"),
           "blocked: off": N_("off (setting)"), "blocked: typing": N_("paused after typing"),
           "blocked: shift": N_("waiting for Shift"), "blocked: ctrl": N_("waiting for Ctrl"), "blocked: alt": N_("waiting for Alt")}


class TrackballInput:
    turn = ""                    # the side of a turned view (set by the application's shell)
    sink: Callable[[list, frozenset], bool] | None = None   # the shell: a layer that follows the ball itself takes the movements

    def __init__(self, store: SettingsStore, reader=None, clock: Callable[[], float] = time.monotonic):
        self.store, self.reader, self.clock = store, reader, clock
        self.engine = TrackballEngine(TrackballConfig.from_store(store))
        store.subscribe(self._on_setting)

    def _on_setting(self, key: str) -> None:
        if key.startswith("trackball."):
            self.engine.configure(TrackballConfig.from_store(self.store))

    # --- device
    def start(self, reader=None) -> bool:
        from .trackball_reader import TrackballReader
        self.reader = reader or self.reader or TrackballReader()
        return self.reader.start()

    def stop(self) -> None:
        if self.reader:
            self.reader.stop()

    @property
    def status(self) -> str:
        return self.reader.status if self.reader else tr("not started")

    # --- per frame
    def feed(self, dx: int, dy: int, held: frozenset = frozenset(), now: float | None = None) -> list[BallStep]:
        return self.engine.feed(dx, dy, self.clock() if now is None else now, held)

    def note_key(self, now: float | None = None) -> None:
        self.engine.note_key(self.clock() if now is None else now)

    def poll(self, held: frozenset = frozenset(), active: bool = True) -> list[BallStep]:
        """Steps for the movements read since the last frame; movements are dropped while the window is not in use."""
        if not self.reader:
            return []
        read = self.reader.drain()                       # always read: what came while the window was not in use is dropped
        moves = [(t, *turned_motion(dx, dy, self.turn)) for t, dx, dy in read] if active else []
        if moves and self.sink is not None and self.sink(moves, held):
            return []                                    # a strip or a zoomed page follows the ball: no steps
        steps: list[BallStep] = []
        for t, dx, dy in moves:
            steps += self.engine.feed(dx, dy, t, held)
        return steps

    def motion(self, dx: int, dy: int, t: float, held: frozenset = frozenset()):
        """What a layer that follows the ball continuously gets for a movement: counts, or None (see `TrackballEngine.motion`)."""
        return self.engine.motion(dx, dy, t, held)


MAX_REPEAT = 12  # a very fast roll never triggers more than this many repeats of an action at once


def route_ball_steps(steps, keymap, context: str, top_layer, run_action: Callable[[str], None]) -> bool:
    """Turn steps into actions through the keymap: the ball is remappable like any key. A layer that captures keys (the
    shortcut editor) receives the chord itself, once, so ball chords can be bound. True if anything was handled."""
    handled = False
    for step in steps:
        if top_layer is not None and top_layer.wants_raw_keys:
            top_layer.raw_chord(step.chord)
            handled = True
            continue
        action = keymap.resolve(context, step.chord)
        if action:
            handled = True
            for _ in range(min(step.count, MAX_REPEAT)):
                run_action(action)
    return handled


def trackball_test_layer(ball: TrackballInput) -> ActionListLayer:
    """Live view of what the ball reports and what the engine makes of it: to tune the settings by feel."""
    def rows() -> list[MenuRow]:
        st = ball.engine.stats
        return [MenuRow(tr("Device"), ball.status), MenuRow(tr("Movement (counts)"), tr("x {x:+d}   y {y:+d}", x=st.total_x, y=st.total_y)),
                MenuRow(tr("Speed"), tr("{n} counts/s", n=round(st.speed))), MenuRow(tr("State"), tr_var(_STATES.get(st.state, st.state))),
                MenuRow(tr("Steps so far"), str(st.steps)), MenuRow(tr("Last steps"), st.last or "—"),
                *[MenuRow(tr("Before"), entry) for entry in reversed(st.log[:-1][-3:])]]

    def on_action(action: str, cursor: int) -> str | None:
        if action == "nav.cancel":
            return CLOSE
        if action == "ui.confirm":
            st = ball.engine.stats
            st.total_x = st.total_y = st.steps = 0
            st.last, st.log = "", []
        return None

    layer = ActionListLayer(tr("Trackball test"), "menu", rows, on_action,
                            lambda: tr("Roll the ball. Enter clears the counters, Esc closes."))
    layer.live = True
    return layer
