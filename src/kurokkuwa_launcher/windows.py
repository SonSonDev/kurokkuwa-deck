"""Talk to the compositor with `wlrctl`: list, focus and close windows. The runner is injectable (tests, other tools)."""
from __future__ import annotations

import subprocess
from collections.abc import Callable

Runner = Callable[..., tuple[int, str]]


def _wlrctl(*args: str) -> tuple[int, str]:
    try:
        r = subprocess.run(["wlrctl", "toplevel", *args], capture_output=True, text=True, timeout=1.5)
        return r.returncode, r.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


class Windows:
    def __init__(self, run: Runner = _wlrctl):
        self.run = run

    def list(self) -> list[tuple[str, str]] | None:
        """[(app_id, title), ...] of all windows, or None if wlrctl is unavailable."""
        rc, out = self.run("list")
        if rc != 0:
            return None
        return [tuple(line.split(": ", 1)) for line in out.splitlines() if ": " in line]

    def front(self) -> tuple[str, str] | None:
        """(app_id, title) of the window that has the focus, whoever started it."""
        rc, out = self.run("list", "state:active")
        if rc != 0:
            return None
        return next((tuple(line.split(": ", 1)) for line in out.splitlines() if ": " in line), None)

    def focus(self, matchers: list[str]) -> None:
        self.run("focus", *matchers)

    def close(self, matchers: list[str]) -> None:
        self.run("close", *matchers)

    def is_active(self, matchers: list[str]) -> bool:
        return self.run("find", "state:active", *matchers)[0] == 0
