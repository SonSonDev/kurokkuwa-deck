"""The user's console agent: tells `gamepad-keys` which program is in front on each text console, and types the commands
bound to buttons. Runs as the user (a systemd user service); needs tmux, without which consoles keep their own buttons.

The service types no text itself: it writes a request, which is honoured only if the same view still applies to that
console, the text is one bound there, and (at a shell) the shell is still waiting.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from kurokkuwa_core.log import get as get_logger, setup as setup_log

from .pad import PadPublisher, PadStore
from .paths import Paths
from .programs import PROGRAMS, program_in_front
log = get_logger(__name__)

REQUEST = "/run/gamepad-keys.request"
FRESH = 3.0                      # a request older than this is forgotten
LOOK_EVERY, TICK = 0.5, 0.1
_FORMAT = "#{client_tty}\t#{pane_id}\t#{pane_current_command}\t#{pane_pid}\t#{pane_in_mode}"


@dataclass(frozen=True)
class Console:
    vt: int
    pane: str
    command: str
    shell_waiting: bool
    copying: bool                # tmux's copy mode: typing would drive it


def run(*args: str) -> tuple[int, str]:
    try:
        done = subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return done.returncode, done.stdout


def shell_waiting(pid: int, proc: str = "/proc") -> bool:
    """Is the pane's own process (its shell) the foreground of its terminal?"""
    try:
        fields = Path(f"{proc}/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()
        return int(fields[2]) == int(fields[5])          # process group == terminal's foreground group
    except (OSError, ValueError, IndexError):
        return False


def consoles(tmux: Callable = run, waiting: Callable[[int], bool] = shell_waiting) -> dict[int, Console]:
    """What tmux shows on each text console."""
    code, out = tmux("list-clients", "-F", _FORMAT)
    found = {}
    for line in out.splitlines() if code == 0 else []:
        parts = line.split("\t")
        if len(parts) == 5 and parts[0].startswith("/dev/tty") and parts[0][8:].isdigit() and parts[3].isdigit():
            vt = int(parts[0][8:])
            found[vt] = Console(vt, parts[1], parts[2], waiting(int(parts[3])), parts[4] != "0")
    return found


class Agent:
    def __init__(self, paths: Paths, store: PadStore, tmux: Callable = run, waiting: Callable[[int], bool] = shell_waiting,
                 request: str = REQUEST, clock: Callable[[], float] = time.time):
        self.paths, self.store, self.tmux, self.waiting = paths, store, tmux, waiting
        self.request, self.clock = Path(request), clock
        self.published: dict[int, tuple[str, dict]] = {}
        self.seen = self._read_request().get("seq")             # whatever was there before is not for us

    def _publisher(self, vt: int) -> PadPublisher:
        return PadPublisher(self.paths.pad_state, vt, suffix=".agent")

    def _program(self, c: Console) -> str | None:
        return program_in_front(c.command, c.shell_waiting, {*PROGRAMS, *self.store.profiles})

    def look(self) -> None:
        """Publish the view of every console whose program has one; remove the others."""
        self.store.reload_if_changed()
        now = {}
        for vt, c in consoles(self.tmux, self.waiting).items():
            view = self._program(c)
            if view:
                now[vt] = (view, self.store.profile_for(view))
        for vt in set(self.published) - set(now):
            self._publisher(vt).clear()
        for vt, (view, profile) in now.items():
            if self.published.get(vt) != (view, profile):
                self._publisher(vt).publish(view, profile)
        self.published = now

    def _read_request(self) -> dict:
        try:
            data = json.loads(self.request.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def serve(self) -> bool:
        """Type what a new request asks for, after a last check. True when something was typed."""
        r = self._read_request()
        if r.get("seq") is None or r["seq"] == self.seen:
            return False
        self.seen = r["seq"]
        vt, text, when = r.get("vt"), r.get("text"), r.get("time")
        if vt not in self.published or not isinstance(when, (int, float)) or not 0 <= self.clock() - when <= FRESH:
            return False
        view, profile = self.published[vt]
        bound = {v for m in ("base", "long") for v in profile[m].values()}
        c = consoles(self.tmux, self.waiting).get(vt)
        if r.get("context") != view or "TYPE:" + str(text) not in bound or c is None or c.copying or self._program(c) != view:
            log.info("not typed on console %s: the situation changed", vt)
            return False
        if view == "program:shell" and self.store.clear_line:
            self.tmux("send-keys", "-t", c.pane, "C-e", "C-u")          # a line already begun (Ctrl+Y brings it back)
        self.tmux("send-keys", "-t", c.pane, "-l", "--", text)
        self.tmux("send-keys", "-t", c.pane, "Enter")
        return True

    def close(self) -> None:
        for vt in self.published:
            self._publisher(vt).clear()
        self.published = {}


def main() -> None:
    setup_log("pad-agent")
    paths = Paths(vt=0)
    agent = Agent(paths, PadStore(paths.pad))
    stop = []
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: stop.append(True))
    next_look = 0.0
    try:
        while not stop:
            if time.monotonic() >= next_look:
                agent.look()
                next_look = time.monotonic() + LOOK_EVERY
            if agent.serve():
                next_look = 0.0
            time.sleep(TICK)
    finally:
        agent.close()


if __name__ == "__main__":
    os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    main()
