"""The buttons per program in a text console: the defaults, what a console falls back to, which program is in front. Pure.

A program's view keeps only its changes over the console's own buttons (`/etc/gamepad-keys.conf`), as an app's view does
over its family.
"""
from __future__ import annotations

from collections.abc import Collection
from pathlib import Path

CONSOLE_CONF = "/etc/gamepad-keys.conf"
SHELLS = frozenset({"bash", "zsh", "sh", "dash", "fish"})
_CONSOLE = {"base": {"A": "KEY_ENTER", "B": "KEY_ESC", "L": "KEY_LEFTALT+KEY_LEFT", "R": "KEY_LEFTALT+KEY_RIGHT"},
            "long": {"B": "KEY_LEFTCTRL+KEY_C"}}                        # the service's own defaults
PROGRAMS = {
    "program:shell": {"base": {"B": "KEY_LEFTCTRL+KEY_C", "START": "TYPE:home"}, "long": {"SELECT": "TYPE:claude"}},
    "program:claude": {"base": {"A": "KEY_ENTER", "B": "KEY_ESC", "X": "KEY_LEFTCTRL+KEY_O", "Y": "KEY_LEFTCTRL+KEY_T",
                                "SELECT": "KEY_LEFTCTRL+KEY_B,KEY_LEFTCTRL+KEY_B"},        # twice: Ctrl+B is tmux's prefix
                       "long": {"B": "KEY_LEFTCTRL+KEY_C", "X": "KEY_ESC,KEY_ESC", "Y": "KEY_LEFTSHIFT+KEY_TAB",
                                "SELECT": "KEY_LEFTCTRL+KEY_R"}},
}


def read_console(path: str = CONSOLE_CONF) -> dict:
    """The console's buttons as the service reads them: `BUTTON = keys`, `BUTTON_LONG = keys`."""
    base, long, given = dict(_CONSOLE["base"]), dict(_CONSOLE["long"]), set()
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        lines = []
    for line in lines:
        key, sep, value = (x.strip() for x in line.split("#")[0].partition("="))
        if not sep or not value or key == "HOME":
            continue
        if key.endswith("_LONG"):
            long[key[:-5]] = value
            given.add(key[:-5])
        else:
            base[key] = value
            if key not in given:
                long.pop(key, None)                  # a redefined button drops the default long action
    keys = lambda m: {b: v for b, v in m.items() if v.startswith(("KEY_", "TYPE:"))}
    return {"base": keys(base), "long": keys(long)}


def program_in_front(command: str, shell_waiting: bool, known: Collection[str]) -> str | None:
    """The view ("program:…") for a console whose terminal runs `command`; None: the console's own buttons.
    A shell counts only while it waits for a command, never while one of its scripts runs."""
    if command in SHELLS:
        return "program:shell" if shell_waiting else None
    name = "program:" + command
    return name if name in known else None
