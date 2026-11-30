"""Gamepad profiles: which key each button sends, per context (launcher, every app, one app).

The `gamepad-keys` service turns the uConsole's buttons into keys; the launcher tells it which mapping applies by
writing `/run/gamepad-keys.map` as the focus changes. This module only holds, edits and stores the profiles.
"""
from __future__ import annotations

import copy
import json
import sys
import re
from collections.abc import Callable
from pathlib import Path

from zettai_core.i18n import N_, tr
from zettai_core.jsonstore import read_json, write_json
from zettai_core.log import get as get_logger
log = get_logger(__name__)

BUTTONS = ["A", "B", "X", "Y", "L", "R", "SELECT", "START"]  # L/R are the mouse buttons: their click always goes through, keys are added
BINDING_RE = re.compile(r"^KEY_[A-Z0-9_]+(\+KEY_[A-Z0-9_]+)*$")
DEFAULT_PAD = {
    "launcher": {"layer": None, "layer_map": {},
                 "base": {"A": "KEY_ENTER", "B": "KEY_ESC", "X": "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H", "Y": "KEY_TAB",
                          "L": "KEY_ENTER", "R": "KEY_ESC",                       # one-hand use: L is A, R is B
                          "SELECT": "KEY_F1", "START": "KEY_PAUSE"}},
    "default": {"layer": "X", "base": {"A": "KEY_ENTER", "B": "KEY_ESC", "X": "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H", "Y": "KEY_TAB",
                         "L": "KEY_ENTER", "R": "KEY_ESC",
                         "SELECT": "KEY_F1", "START": "KEY_PAUSE"},
                "layer_map": {"A": "KEY_LEFTCTRL+KEY_C", "Y": "KEY_LEFTCTRL+KEY_V"}},
}
PAD_VERSION = 3   # 2: L, R, Select and Start exist; 3: L is A and R is B (one-hand use). See `_migrate`.
NEW_IN_V2 = ("L", "R", "SELECT", "START")
OLD_L, OLD_R = "KEY_LEFTALT+KEY_LEFT", "KEY_LEFTALT+KEY_RIGHT"   # what L and R sent before version 3 (previous / next)
KEY_LABELS = {"LEFTCTRL": "Ctrl", "RIGHTCTRL": "Ctrl", "LEFTALT": "Alt", "RIGHTALT": "AltGr", "LEFTSHIFT": "Shift",
              "RIGHTSHIFT": "Shift", "LEFTMETA": "Super", "ENTER": "Enter", "ESC": "Esc", "LEFT": "←", "RIGHT": "→",
              "UP": "↑", "DOWN": "↓", "PAGEUP": "Page ↑", "PAGEDOWN": "Page ↓", "SPACE": "Space", "BACKSPACE": "Backspace",
              "DELETE": "Del", "HOME": "Home", "END": "End", "TAB": "Tab", "INSERT": "Ins"}
PRESETS = [(N_("None"), ""), (N_("Capture a key…"), "@capture"), (N_("Enter"), "KEY_ENTER"), (N_("Esc"), "KEY_ESC"),
           (N_("Tab"), "KEY_TAB"), (N_("Space"), "KEY_SPACE"), (N_("Backspace"), "KEY_BACKSPACE"), (N_("Del"), "KEY_DELETE"),
           (N_("Ctrl (held)"), "KEY_LEFTCTRL"), (N_("Alt (held)"), "KEY_LEFTALT"), (N_("Shift (held)"), "KEY_LEFTSHIFT"),
           (N_("Ctrl+C"), "KEY_LEFTCTRL+KEY_C"), (N_("Ctrl+V"), "KEY_LEFTCTRL+KEY_V"), (N_("Ctrl+X"), "KEY_LEFTCTRL+KEY_X"),
           (N_("Ctrl+Z"), "KEY_LEFTCTRL+KEY_Z"), (N_("Ctrl+S"), "KEY_LEFTCTRL+KEY_S"), (N_("Ctrl+W"), "KEY_LEFTCTRL+KEY_W"),
           (N_("Ctrl+T"), "KEY_LEFTCTRL+KEY_T"), (N_("Ctrl+F"), "KEY_LEFTCTRL+KEY_F"), (N_("Alt+←"), "KEY_LEFTALT+KEY_LEFT"),
           (N_("Alt+→"), "KEY_LEFTALT+KEY_RIGHT"), (N_("Alt+Tab"), "KEY_LEFTALT+KEY_TAB"), (N_("Page ↑"), "KEY_PAGEUP"),
           (N_("Page ↓"), "KEY_PAGEDOWN"), (N_("Home"), "KEY_HOME"), (N_("End"), "KEY_END"), (N_("F5"), "KEY_F5"),
           (N_("Launcher home (Ctrl+Alt+H)"), "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H")]

_MOD_KEYS = {"ctrl": "KEY_LEFTCTRL", "alt": "KEY_LEFTALT", "shift": "KEY_LEFTSHIFT", "super": "KEY_LEFTMETA"}
_SPECIAL = {"enter": "ENTER", "escape": "ESC", "tab": "TAB", "space": "SPACE", "backspace": "BACKSPACE",
            "delete": "DELETE", "insert": "INSERT", "left": "LEFT", "right": "RIGHT", "up": "UP", "down": "DOWN",
            "home": "HOME", "end": "END", "pageup": "PAGEUP", "pagedown": "PAGEDOWN"}


def binding_label(b: str) -> str:
    if not b:
        return "—"
    txt = "+".join(KEY_LABELS.get(p[4:], p[4:]) for p in b.split("+"))
    return txt + (" " + tr("(Home)") if b == "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H" else "")


def chord_to_binding(chord: str) -> str | None:
    """'ctrl+c' -> 'KEY_LEFTCTRL+KEY_C'; a lone modifier ('ctrl') -> 'KEY_LEFTCTRL' (the button acts as that modifier
    while held); None when the key has no evdev name we support."""
    *mods, key = chord.split("+") if not chord.endswith("++") else [*chord[:-2].split("+"), "+"]
    if not mods and key in _MOD_KEYS:
        return _MOD_KEYS[key]
    if key in _SPECIAL:
        name = _SPECIAL[key]
    elif len(key) == 1 and key.isalnum():
        name = key.upper()
    elif re.fullmatch(r"f([1-9]|1[0-2])", key):
        name = key.upper()
    else:
        return None
    if any(m not in _MOD_KEYS for m in mods):
        return None
    return "+".join([_MOD_KEYS[m] for m in ("ctrl", "alt", "shift", "super") if m in mods] + ["KEY_" + name])


class PadStore:
    """All profiles, with the app-specific ones created on first edit. `on_change` runs after every edit."""

    def __init__(self, path: Path, on_change: Callable[[], None] = lambda: None):
        self.path = Path(path)
        self.on_change = on_change
        self.profiles: dict[str, dict] = copy.deepcopy(DEFAULT_PAD)
        self.problems: list[str] = []
        self._load()

    def _load(self) -> None:
        try:
            data = (read_json(self.path) or {}).get("profiles", {})
        except (OSError, ValueError, AttributeError) as exc:
            self.problems.append(tr("{path}: unreadable ({error}); default profiles used", path=self.path, error=exc))
            return
        if not isinstance(data, dict):
            return
        clean = lambda m: {b: v for b, v in (m or {}).items() if b in BUTTONS and BINDING_RE.match(str(v))}
        for name, prof in data.items():
            if isinstance(prof, dict):
                self.profiles[name] = {"layer": prof.get("layer") if prof.get("layer") in BUTTONS else None,
                                       "base": clean(prof.get("base")), "layer_map": clean(prof.get("layer_map"))}
        if self._version() < PAD_VERSION:
            self._migrate()

    def _version(self) -> int:
        try:
            raw = read_json(self.path)
        except (OSError, ValueError):
            return PAD_VERSION
        if not isinstance(raw, dict):
            return PAD_VERSION                                  # no file (a new install) or not ours: nothing to migrate
        v = raw.get("version", 1)
        return v if isinstance(v, int) else 1

    def _migrate(self) -> None:
        """Bring a saved file up to date, once. Before version 2 it had no binding for L, R, Select and Start and (replacing the
        whole default profile) they would do nothing for ever: each profile gets the default of the buttons it never had.
        Before version 3, L and R sent previous / next (Alt+arrows): those old defaults become Enter and Escape (A and B) for
        one-hand use. What the user set himself stays in both cases."""
        for name, prof in self.profiles.items():
            defaults = DEFAULT_PAD["launcher" if name == "launcher" else "default"]["base"]
            for button in NEW_IN_V2:
                if button in defaults and button not in prof["base"]:
                    prof["base"][button] = defaults[button]
            for button, old in (("L", OLD_L), ("R", OLD_R)):     # version 3: the old defaults become A and B; a choice of the user stays
                if prof["base"].get(button) == old:
                    prof["base"][button] = defaults[button]
        try:
            self.save()                                         # written with the new version: done once
        except OSError as exc:
            log.debug("_migrate: ignored %s", exc)

    def save(self) -> None:
        write_json(self.path, {"version": PAD_VERSION, "profiles": self.profiles})

    def profile_for(self, ctx: str) -> dict:
        """Profile used for a context: 'launcher', 'app:<Name>' (falls back to 'default')."""
        return self.profiles.get(ctx) if ctx == "launcher" or ctx in self.profiles else self.profiles["default"]

    def view(self, scope: str) -> tuple[dict, bool]:
        """(profile shown for `scope`, inherited?): an app without its own profile shows the default one."""
        if scope.startswith("app:") and scope not in self.profiles:
            return self.profiles["default"], True
        return self.profiles[scope], False

    def _edit(self, scope: str) -> dict:
        if scope.startswith("app:") and scope not in self.profiles:  # first edit: the app gets its own copy
            self.profiles[scope] = copy.deepcopy(self.profiles["default"])
        return self.profiles[scope]

    def set_binding(self, scope: str, button: str, layer_col: bool, binding: str) -> None:
        prof = self._edit(scope)
        m = prof["layer_map"] if layer_col else prof["base"]
        if binding:
            m[button] = binding
        else:
            m.pop(button, None)
        self._changed()

    def set_layer(self, scope: str, button: str | None) -> None:
        self._edit(scope)["layer"] = button
        self._changed()

    def reset(self, scope: str) -> None:
        """An app profile is deleted (it follows the default again); the others return to their factory values."""
        if scope.startswith("app:"):
            self.profiles.pop(scope, None)
        else:
            self.profiles[scope] = copy.deepcopy(DEFAULT_PAD[scope])
        self._changed()

    def _changed(self) -> None:
        self.save()
        self.on_change()


def write_map(path: str | Path, profile: dict | None) -> None:
    """Tell the gamepad-keys service which mapping applies now (`None`: it falls back to its own config)."""
    path = Path(path)
    text = json.dumps(profile or {}, indent=1, ensure_ascii=False) + "\n"
    try:
        # In place, not write_json's temporary file + rename: the file lives in /run, a folder this user cannot add files to
        # (the service created it world-writable), so the rename always failed and no profile ever reached the service.
        path.write_text(text, encoding="utf-8") if path.exists() else write_json(path, profile or {})
    except OSError as exc:
        print(f"launcher: cannot write the gamepad mapping {path}: {exc}", file=sys.stderr, flush=True)
