"""Gamepad profiles: which key each button sends, per context (launcher, a family of windows, one app).

The `gamepad-keys` service turns the uConsole's buttons into keys, following the console on screen; each home publishes
the mapping of its own console as its focus changes. This module holds, edits, stores and publishes the profiles.
"""
from __future__ import annotations

import copy
import json
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

from zettai_core.i18n import N_, tr
from zettai_core.jsonstore import read_json, write_json
from zettai_core.log import get as get_logger
log = get_logger(__name__)

BUTTONS = ["A", "B", "X", "Y", "L", "R", "SELECT", "START"]  # L/R are the mouse buttons: their click always goes through, keys are added
BINDING_RE = re.compile(r"^KEY_[A-Z0-9_]+(\+KEY_[A-Z0-9_]+)*$")
HOME_KEYS = "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H"
_PAD = {"A": "KEY_ENTER", "B": "KEY_ESC", "X": HOME_KEYS, "Y": "KEY_TAB"}                 # the four face buttons, everywhere
_ONE_HAND = {"L": "KEY_ENTER", "R": "KEY_ESC"}                                           # L is A, R is B (one-hand use)
_EXTRA = {"SELECT": "KEY_F1", "START": "KEY_PAUSE"}                                      # help, play or pause
_COPY_PASTE = {"A": "KEY_LEFTCTRL+KEY_C", "Y": "KEY_LEFTCTRL+KEY_V"}
# The families of windows. L, R, Select and Start are only given to the programs made for them: zettai apps ignore mouse
# clicks, so L and R can stand for A and B there; anywhere else they would act on top of the click.
FAMILIES = ("default", "zettai", "terminal")
DEFAULT_PAD = {
    "launcher": {"layer": None, "layer_map": {}, "base": {**_PAD, **_ONE_HAND, **_EXTRA}},
    "zettai": {"layer": "X", "base": {**_PAD, **_ONE_HAND, **_EXTRA}, "layer_map": dict(_COPY_PASTE)},
    "terminal": {"layer": "X", "base": dict(_PAD),                                        # interrupt, copy, paste
                 "layer_map": {"A": "KEY_LEFTCTRL+KEY_C", "B": "KEY_LEFTCTRL+KEY_LEFTSHIFT+KEY_C",
                               "Y": "KEY_LEFTCTRL+KEY_LEFTSHIFT+KEY_V"}},
    "default": {"layer": "X", "base": dict(_PAD), "layer_map": dict(_COPY_PASTE)},
}
PAD_VERSION = 4   # 2: L, R, Select and Start exist; 3: L is A and R is B; 4: families, other apps keep plain clicks. See `_migrate`.
STATE_VERSION = 2                                                                         # the protocol of gamepad-keys
NEW_IN_V2 = ("L", "R", "SELECT", "START")
OLD_L, OLD_R = "KEY_LEFTALT+KEY_LEFT", "KEY_LEFTALT+KEY_RIGHT"   # what L and R sent before version 3 (previous / next)
TERMINAL_APP_IDS = frozenset({"lxterminal", "foot", "xterm", "xfce4-terminal", "alacritty", "kitty", "qterminal"})
ZETTAI_APP_IDS = frozenset({"launcher-ui", "blackbox-view", "silentfill"})              # plus every "zettai-*" window


def family_of(app_id: str = "", terminal: bool = False) -> str:
    """Which family a window (or an app, by the window class it opens) belongs to."""
    if terminal or app_id in TERMINAL_APP_IDS:
        return "terminal"
    if app_id.startswith("zettai-") or app_id in ZETTAI_APP_IDS:
        return "zettai"
    return "default"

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
    """All profiles: the launcher's, one per family of windows, and app-specific ones created on first edit.
    `family` names the family of an app (by name); `on_change` runs after every edit."""

    def __init__(self, path: Path, on_change: Callable[[], None] = lambda: None,
                 family: Callable[[str], str] = lambda name: "default"):
        self.path = Path(path)
        self.on_change, self.family = on_change, family
        self.profiles: dict[str, dict] = copy.deepcopy(DEFAULT_PAD)
        self.problems: list[str] = []
        self._seen = None
        self._load()

    def _stamp(self):
        try:
            s = self.path.stat()
            return s.st_mtime_ns, s.st_size
        except OSError:
            return None

    def reload_if_changed(self) -> bool:
        """Another home (on another console) may have saved the file."""
        if self._stamp() == self._seen:
            return False
        self.profiles = copy.deepcopy(DEFAULT_PAD)
        self._load()
        return True

    def _load(self) -> None:
        self._seen = self._stamp()
        try:
            raw = read_json(self.path)
            data = (raw or {}).get("profiles", {})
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
        version = raw.get("version", 1) if isinstance(raw, dict) else PAD_VERSION     # no file (a new install): nothing to do
        version = version if isinstance(version, int) else 1
        if raw is not None and version < PAD_VERSION:
            self._migrate(version, set(data))

    def _migrate(self, version: int, saved: set[str]) -> None:
        """Bring a saved file up to date, once; the file as it was is kept beside it. Before version 2 there was no binding
        for L, R, Select and Start: each saved profile gets the old default of the buttons it never had. Before version 3,
        L and R sent previous / next (Alt+arrows): those old defaults become Enter and Escape. Before version 4 one profile
        ("default") ruled every app: zettai apps take it over, and the others lose the old defaults of L, R, Select and
        Start, which acted on top of their own clicks and keys. What the user set himself stays in every case."""
        try:
            backup = self.path.with_name(f"{self.path.name}.v{version}.bak")
            backup.write_bytes(self.path.read_bytes())
        except OSError as exc:
            log.debug("_migrate: no backup: %s", exc)
        old = {**_ONE_HAND, **_EXTRA}
        for name in saved:
            prof = self.profiles.get(name)
            if prof is None:
                continue
            if version < 2:
                for button in NEW_IN_V2:
                    prof["base"].setdefault(button, old[button])
            if version < 3:
                for button, previous in (("L", OLD_L), ("R", OLD_R)):
                    if prof["base"].get(button) == previous:
                        prof["base"][button] = old[button]
        if "default" in saved:
            self.profiles["zettai"] = copy.deepcopy(self.profiles["default"])
        for name in saved:
            if name == "default" or (name.startswith("app:") and self.family(name[4:]) != "zettai"):
                prof = self.profiles[name]
                prof["base"] = {b: v for b, v in prof["base"].items() if old.get(b) != v}
        try:
            self.save()                                         # written with the new version: done once
        except OSError as exc:
            log.debug("_migrate: ignored %s", exc)

    def profile_for(self, ctx: str, family: str = "default") -> dict:
        """Profile used for a context: 'launcher', a family, or 'app:<Name>' (falls back to the app's family)."""
        return self.profiles.get(ctx) or self.profiles[family if family in self.profiles else "default"]

    def view(self, scope: str) -> tuple[dict, bool]:
        """(profile shown for `scope`, inherited?): an app without its own profile shows its family's."""
        if scope.startswith("app:") and scope not in self.profiles:
            return self.profiles[self.family(scope[4:])], True
        return self.profiles[scope], False

    def _edit(self, scope: str) -> dict:
        if scope.startswith("app:") and scope not in self.profiles:  # first edit: the app gets its own copy
            self.profiles[scope] = copy.deepcopy(self.profiles[self.family(scope[4:])])
        return self.profiles[scope]

    def save(self) -> None:
        write_json(self.path, {"version": PAD_VERSION, "profiles": self.profiles})
        self._seen = self._stamp()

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


def current_vt(environ=None, active: str = "/sys/class/tty/tty0/active") -> int:
    """The console this session is on: XDG_VTNR (set by `launcher-ui`), else the one on screen; 0 when unknown."""
    value = (os.environ if environ is None else environ).get("XDG_VTNR", "")
    if value.isdigit():
        return int(value)
    try:
        found = re.fullmatch(r"tty(\d+)", Path(active).read_text().strip())
    except OSError:
        return 0
    return int(found.group(1)) if found else 0


def _process_start(pid: int) -> int:
    try:
        return int(Path(f"/proc/{pid}/stat").read_bytes().rsplit(b")", 1)[1].split()[19])
    except (OSError, ValueError, IndexError):
        return 0


class PadPublisher:
    """Tells the `gamepad-keys` service what the buttons do on this home's console: `<folder>/vt<N>.json`, one file per
    console, so that several homes never overwrite each other. The service only believes a live process of the console's
    user, hence the pid and its start time."""

    def __init__(self, folder: Path, vt: int, pid: int | None = None):
        self.path, self.vt = Path(folder) / f"vt{vt}.json", vt
        self.pid = pid or os.getpid()

    def publish(self, context: str, profile: dict, raw: bool = False) -> None:
        try:
            write_json(self.path, {"version": STATE_VERSION, "vt": self.vt, "pid": self.pid,
                                   "start": _process_start(self.pid), "context": context, "raw": raw, "profile": profile})
        except OSError as exc:
            print(f"launcher: cannot publish the gamepad mapping {self.path}: {exc}", file=sys.stderr, flush=True)

    def clear(self) -> None:
        """Leaving: remove the file, unless another process has taken this console over."""
        try:
            if (read_json(self.path) or {}).get("pid") == self.pid:
                self.path.unlink()
        except (OSError, ValueError, AttributeError) as exc:
            log.debug("clear: ignored %s", exc)


def write_map_mode(path: str | Path, raw: bool) -> None:
    """The previous service's "raw or keys" file (see `write_map`)."""
    path = Path(path)
    if path.exists():
        try:
            path.write_text("raw" if raw else "keys")
        except OSError as exc:
            log.debug("write_map_mode: ignored %s", exc)


def write_map(path: str | Path, profile: dict | None) -> None:
    """For the previous `gamepad-keys` service only (until the new one is installed): its single mapping file in /run,
    which exists only while that service has run since the boot."""
    path = Path(path)
    if not path.exists():
        return
    try:
        path.write_text(json.dumps(profile or {}) + "\n", encoding="utf-8")   # in place: /run takes no new files
    except OSError as exc:
        print(f"launcher: cannot write the gamepad mapping {path}: {exc}", file=sys.stderr, flush=True)
