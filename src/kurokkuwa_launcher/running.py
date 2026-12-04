"""Apps started by the launcher and kept in the background (Android style): start, resume, close, follow their windows.

Port of the previous launcher's logic. Windows are found through `wlrctl` (see windows.py): by `app_id` for graphical
apps, by title `launcher:<Name>` for terminal apps (run in their own `lxterminal`). The registry file is read by
`launcher-kill` (Ctrl+Alt+Q).
"""
from __future__ import annotations

import os
import signal
import subprocess
import time
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from kurokkuwa_core.jsonstore import write_json

from .desktop import HOME, AppEntry
from .windows import Windows
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

WINDOW_WAIT = 25      # seconds to wait for an app's window before giving up
EXIT_GRACE = 6        # an app that exited and still shows no window after this long failed
CLOSE_KILL_AFTER = 2.5  # polite close, then the process group is killed
CLOSE_FORGET_AFTER = 6


# The launcher names its own window through these variables; an app that inherited them would show up as "launcher-ui", which
# launcher-home does not minimise and the window matching ignores (so it could not stay in the background).
OWN_WINDOW_CLASS = ("SDL_VIDEO_WAYLAND_WMCLASS", "SDL_VIDEO_X11_WMCLASS")


@dataclass
class RunningApp:
    name: str
    icon: str
    proc: object                 # subprocess.Popen (or a fake)
    pid: int
    snap: set = field(default_factory=set)  # windows that existed before the start: not ours
    want: str | None = None      # expected window title (terminal apps)
    t0: float = 0.0
    by: str | None = None        # how the window is matched: "title" or "app_id"
    key: str | None = None       # the matcher value once the window appeared
    app: str = ""                # the window's app_id
    title: str = ""
    closing: float = 0.0

    @property
    def starting(self) -> bool:
        return self.key is None and not self.closing

    @property
    def visible(self) -> bool:
        return self.key is not None and not self.closing


class Running:
    def __init__(self, windows: Windows, registry: Path, own_app_id: str = "launcher-ui", *,
                 popen: Callable = subprocess.Popen, clock: Callable[[], float] = time.time,
                 killpg: Callable[[int, int], None] = os.killpg, vt: int = 0):
        self.vt = vt                      # the console: terminal apps of two homes must not join each other
        self.windows, self.registry, self.own_app_id = windows, Path(registry), own_app_id
        self.popen, self.clock, self.killpg = popen, clock, killpg
        self.entries: list[RunningApp] = []
        self.failed: list[str] = []  # apps that exited without ever showing a window; the app drains it

    # --- matching
    def match_args(self, e: RunningApp) -> list[str]:
        """wlrctl matchers for the app's window; the title is added when its app_id is shared with another app."""
        if e.by == "title":
            return ["title:" + e.key]
        args = ["app_id:" + e.key]
        if any(o is not e and o.app == e.key for o in self.entries):
            args.append("title:" + e.title)
        return args

    @staticmethod
    def _matches(e: RunningApp, w: tuple[str, str]) -> bool:
        if e.by == "app_id":  # terminal-wrapped apps ("launcher:<name>" titles) never belong to a GUI app
            return w[0] == e.key and not w[1].startswith("launcher:")
        return e.by == "title" and w[1] == e.key

    def write_registry(self) -> None:
        try:
            write_json(self.registry, [{"name": e.name, "pid": e.pid, "args": self.match_args(e)}
                                       for e in self.entries if e.key])
        except OSError as exc:
            log.debug("write_registry: ignored %s", exc)

    # --- actions
    def start(self, app: AppEntry, max_bg: int) -> bool:
        import shlex
        try:
            argv = ["lxterminal", "-t", "launcher:" + app.name, "-e", app.command] if app.terminal else shlex.split(app.command)
            env = {k: v for k, v in os.environ.items() if k not in OWN_WINDOW_CLASS}   # an app names its own window
            if app.terminal:  # lxterminal is single-instance (socket named after $DISPLAY): a fake one per app and console
                env["DISPLAY"] = ":%d" % (100 + zlib.crc32(f"{self.vt}:{app.name}".encode()) % 800)
            snap = set(self.windows.list() or [])
            p = self.popen(argv, cwd=HOME, stdin=subprocess.DEVNULL, start_new_session=True, env=env)
        except (OSError, ValueError):
            self.failed.append(app.name)
            return False
        self.entries.insert(0, RunningApp(app.name, app.icon, p, p.pid, snap, "launcher:" + app.name if app.terminal else None,
                                          self.clock()))
        live = [e for e in self.entries if not e.closing]
        while len(live) > max_bg:  # Android style: the least recently used app is closed
            self.close(live.pop())
        return True

    def resume(self, e: RunningApp) -> None:
        if not e.key:  # window not seen yet
            return
        self.windows.focus(self.match_args(e))
        self.entries.remove(e)
        self.entries.insert(0, e)

    def close(self, e: RunningApp) -> None:
        """Polite close now; `refresh` kills the process group if the window is still there later."""
        e.closing = self.clock()
        if e.key:
            self.windows.close(self.match_args(e))
        else:
            try:
                self.killpg(e.pid, signal.SIGTERM)
            except OSError as exc:
                log.debug("close: ignored %s", exc)

    def close_all(self) -> None:
        for e in list(self.entries):
            self.close(e)

    def find(self, name: str) -> RunningApp | None:
        return next((e for e in self.entries if e.name == name and not e.closing), None)

    def refresh(self) -> bool:
        """Sync the list with the real windows. Return True if it changed."""
        wins = self.windows.list()
        if wins is None:
            return False
        now, changed = self.clock(), False
        for e in list(self.entries):
            e.proc.poll()
            if e.key is None:  # still waiting for the app's window to appear
                claimed = [w for o in self.entries if o.key for w in wins if self._matches(o, w)]
                new = [w for w in wins if w not in e.snap and w[0] != self.own_app_id and w not in claimed]
                if new:
                    w = next((x for x in new if e.want and x[1] == e.want), new[0])
                    e.by, e.key = ("title", w[1]) if e.want and w[1] == e.want else ("app_id", w[0])
                    e.app, e.title, changed = w[0], w[1], True
                elif now - e.t0 > WINDOW_WAIT or (e.proc.returncode is not None and now - e.t0 > EXIT_GRACE):
                    if e.proc.returncode is not None and not e.closing:
                        self.failed.append(e.name)  # exited and never showed a window
                    self.entries.remove(e)
                    changed = True
                continue
            hit = [w for w in wins if self._matches(e, w)]
            if not hit:
                self.entries.remove(e)
                changed = True
                continue
            if hit[0][1] != e.title:
                e.title, changed = hit[0][1], True
            if e.closing and now - e.closing > CLOSE_KILL_AFTER:
                try:
                    self.killpg(e.pid, signal.SIGKILL)
                except OSError as exc:
                    log.debug("refresh: ignored %s", exc)
                if now - e.closing > CLOSE_FORGET_AFTER:
                    self.entries.remove(e)
                    changed = True
        if changed:
            self.write_registry()
        return changed
