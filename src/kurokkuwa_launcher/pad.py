"""Gamepad profiles: which key each button sends, per context (launcher, a family of windows, one app).

The `gamepad-keys` service turns the uConsole's buttons into keys, following the console on screen; each home publishes
the mapping of its own console as its focus changes. This module holds, edits, stores and publishes the profiles.
"""
from __future__ import annotations

import copy
import os
import re
import sys
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_core.i18n import N_, tr
from kurokkuwa_core.jsonstore import read_json, write_json
from kurokkuwa_core.log import get as get_logger

from . import pad_migrate
from .programs import PROGRAMS, read_console
log = get_logger(__name__)

BUTTONS = ["A", "B", "X", "Y", "L", "R", "SELECT", "START"]  # L/R are the mouse buttons: their click always goes through, keys are added
_CHORD = r"KEY_[A-Z0-9_]+(\+KEY_[A-Z0-9_]+)*"
# keys held together; chords sent one after the other (","); or a text typed at a console ("TYPE:…", program views)
BINDING_RE = re.compile(rf"^({_CHORD}(,{_CHORD}){{0,7}}|TYPE:[^\x00-\x1f]{{1,200}})$")
PICKER_APP_ID, PICKER_CONTEXT = "kurokkuwa-picker", "picker"        # the explorer asked to choose for another app
CONFIRM_KEYS = "KEY_LEFTCTRL+KEY_ENTER"                                                  # what `pick.confirm` listens to
SPARSE = ("app:", "program:")           # views that keep only their changes over a parent
HOME_KEYS = "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H"
CLOSE_KEYS = "KEY_LEFTALT+KEY_F4"                                                        # the home's compositor closes the app
SETTINGS_KEYS = "KEY_LEFTCTRL+KEY_COMMA"
START_KEYS = "KEY_LEFTCTRL+KEY_ESC"                          # back to the start of the app's history (long B)
_FACE = {"A": "KEY_ENTER", "B": "KEY_ESC"}                                               # confirm and cancel, everywhere
_ONE_HAND = {"L": "KEY_ENTER", "R": "KEY_ESC"}                                           # L is A, R is B (one-hand use)
# The families of windows. X and Y are free. L, R and Select are only given to the programs made for them: kurokkuwa apps
# ignore mouse clicks, so L and R can stand for A and B there; anywhere else they would act on top of the click.
FAMILIES = ("default", "kurokkuwa", "terminal")
DEFAULT_PAD = {
    "launcher": {"base": {**_FACE, **_ONE_HAND, "SELECT": "KEY_F1"},
                 "long": {"SELECT": SETTINGS_KEYS, "START": CLOSE_KEYS}},
    "kurokkuwa": {"base": {**_FACE, **_ONE_HAND, "SELECT": HOME_KEYS, "START": CONFIRM_KEYS},      # Select leaves (long: closes), Start validates
               "long": {"B": START_KEYS, "SELECT": CLOSE_KEYS}},
    "terminal": {"base": {**_FACE, "START": HOME_KEYS}, "long": {"B": "KEY_LEFTCTRL+KEY_C", "START": CLOSE_KEYS}},
    "default": {"base": {**_FACE, "START": HOME_KEYS}, "long": {"START": CLOSE_KEYS}},
}
MAPS = ("base", "long")                # a short press (held with the button) and a long one (sent once)
LONG_MS, LONG_MIN, LONG_MAX, LONG_STEP = 500, 200, 2000, 100
PAD_VERSION = 7   # 2: L, R, Select, Start; 3: L is A, R is B; 4: families; 5: long presses, no layer, apps keep only changes;
#                   6: a long B goes back to the start in kurokkuwa apps; 7: in kurokkuwa apps Select leaves (long: closes), Start validates
STATE_VERSION = 2                                                                         # the protocol of gamepad-keys
TERMINAL_APP_IDS = frozenset({"lxterminal", "foot", "xterm", "xfce4-terminal", "alacritty", "kitty", "qterminal"})
KUROKKUWA_APP_IDS = frozenset({"launcher-ui", "blackbox-view", "silentfill"})              # plus every "kurokkuwa-*" window


def family_of(app_id: str = "", terminal: bool = False) -> str:
    """Which family a window (or an app, by the window class it opens) belongs to."""
    if terminal or app_id in TERMINAL_APP_IDS:
        return "terminal"
    if app_id.startswith("kurokkuwa-") or app_id in KUROKKUWA_APP_IDS:
        return "kurokkuwa"
    return "default"

KEY_LABELS = {"LEFTCTRL": "Ctrl", "RIGHTCTRL": "Ctrl", "LEFTALT": "Alt", "RIGHTALT": "AltGr", "LEFTSHIFT": "Shift",
              "RIGHTSHIFT": "Shift", "LEFTMETA": "Super", "ENTER": "Enter", "ESC": "Esc", "LEFT": "←", "RIGHT": "→",
              "UP": "↑", "DOWN": "↓", "PAGEUP": "Page ↑", "PAGEDOWN": "Page ↓", "SPACE": "Space", "BACKSPACE": "Backspace",
              "DELETE": "Del", "COMMA": ",", "HOME": "Home", "END": "End", "TAB": "Tab", "INSERT": "Ins"}
PRESETS = [(N_("None"), ""), (N_("Capture a key…"), "@capture"), (N_("Enter"), "KEY_ENTER"), (N_("Esc"), "KEY_ESC"),
           (N_("Tab"), "KEY_TAB"), (N_("Space"), "KEY_SPACE"), (N_("Backspace"), "KEY_BACKSPACE"), (N_("Del"), "KEY_DELETE"),
           (N_("Ctrl (held)"), "KEY_LEFTCTRL"), (N_("Alt (held)"), "KEY_LEFTALT"), (N_("Shift (held)"), "KEY_LEFTSHIFT"),
           (N_("Ctrl+C"), "KEY_LEFTCTRL+KEY_C"), (N_("Ctrl+V"), "KEY_LEFTCTRL+KEY_V"), (N_("Ctrl+X"), "KEY_LEFTCTRL+KEY_X"),
           (N_("Ctrl+Z"), "KEY_LEFTCTRL+KEY_Z"), (N_("Ctrl+S"), "KEY_LEFTCTRL+KEY_S"), (N_("Ctrl+W"), "KEY_LEFTCTRL+KEY_W"),
           (N_("Ctrl+T"), "KEY_LEFTCTRL+KEY_T"), (N_("Ctrl+F"), "KEY_LEFTCTRL+KEY_F"), (N_("Alt+←"), "KEY_LEFTALT+KEY_LEFT"),
           (N_("Alt+→"), "KEY_LEFTALT+KEY_RIGHT"), (N_("Alt+Tab"), "KEY_LEFTALT+KEY_TAB"), (N_("Page ↑"), "KEY_PAGEUP"),
           (N_("Page ↓"), "KEY_PAGEDOWN"), (N_("Home"), "KEY_HOME"), (N_("End"), "KEY_END"), (N_("F5"), "KEY_F5"),
           (N_("Ctrl+O"), "KEY_LEFTCTRL+KEY_O"), (N_("Ctrl+Shift+C"), "KEY_LEFTCTRL+KEY_LEFTSHIFT+KEY_C"),
           (N_("Ctrl+Shift+V"), "KEY_LEFTCTRL+KEY_LEFTSHIFT+KEY_V"), (N_("Help (F1)"), "KEY_F1"),
           (N_("Settings (Ctrl+,)"), SETTINGS_KEYS), (N_("Back to the start (Ctrl+Esc)"), START_KEYS), (N_("Play or pause"), "KEY_PAUSE"), (N_("Close app (Alt+F4)"), CLOSE_KEYS),
           (N_("Launcher home (Ctrl+Alt+H)"), HOME_KEYS),
           (N_("Turn the reading view (O)"), "KEY_O")]

PROGRAM_PRESETS = ("TYPE:claude", "TYPE:home", "KEY_ESC,KEY_ESC", "KEY_LEFTCTRL+KEY_B,KEY_LEFTCTRL+KEY_B",
                   "KEY_LEFTCTRL+KEY_R", "KEY_LEFTSHIFT+KEY_TAB", "KEY_LEFTCTRL+KEY_L")      # offered in program views only
_MOD_KEYS = {"ctrl": "KEY_LEFTCTRL", "alt": "KEY_LEFTALT", "shift": "KEY_LEFTSHIFT", "super": "KEY_LEFTMETA"}
_SPECIAL = {"enter": "ENTER", "escape": "ESC", "tab": "TAB", "space": "SPACE", "backspace": "BACKSPACE",
            "delete": "DELETE", "insert": "INSERT", "left": "LEFT", "right": "RIGHT", "up": "UP", "down": "DOWN",
            "home": "HOME", "end": "END", "pageup": "PAGEUP", "pagedown": "PAGEDOWN"}


def binding_label(b: str) -> str:
    if not b:
        return "—"
    if b.startswith("TYPE:"):
        return tr("Type “{text}”", text=b[5:])
    if "," in b:
        return ", ".join(binding_label(part) for part in b.split(","))
    txt = "+".join(KEY_LABELS.get(p[4:], p[4:]) for p in b.split("+"))
    return txt + (" " + tr("(Home)") if b == HOME_KEYS else "")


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
    """All profiles: the launcher's, one per family of windows, and per app or console program only what the user changed
    there (an empty binding there means "nothing"). `family` names the family of an app (by name), `console` gives the
    console's own buttons; `on_change` runs after every edit."""

    def __init__(self, path: Path, on_change: Callable[[], None] = lambda: None,
                 family: Callable[[str], str] = lambda name: "default", console: Callable[[], dict] = read_console):
        self.path = Path(path)
        self.on_change, self.family, self.console = on_change, family, console
        self.clear_line = True                     # at a shell, erase a line already begun before typing a command
        self.profiles: dict[str, dict] = copy.deepcopy(DEFAULT_PAD)
        self.long_ms = LONG_MS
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
        self.profiles, self.long_ms, self.clear_line = copy.deepcopy(DEFAULT_PAD), LONG_MS, True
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
        version = raw.get("version", 1) if raw is not None else PAD_VERSION     # no file (a new install): nothing to do
        version = version if isinstance(version, int) else 1
        if version < pad_migrate.LAYOUT_VERSION:
            self._migrate(data, version)
            return
        self.long_ms = clamp_long(raw.get("long_ms") if raw is not None else None)
        self.clear_line = (raw or {}).get("clear_line") is not False
        for name, prof in data.items():
            if isinstance(prof, dict):
                self.profiles[name] = {m: clean_map(prof.get(m), empty=name.startswith(SPARSE)) for m in MAPS}
        if version < PAD_VERSION:                               # the same format, with newer defaults to add
            pad_migrate.add_defaults(self.profiles, version, DEFAULT_PAD)
            pad_migrate.move_roles(self.profiles, version)
            self._upgraded(version)

    def _migrate(self, data: dict, version: int) -> None:
        """Bring a file of an older format up to date."""
        self.profiles.update(pad_migrate.upgrade(data, version, DEFAULT_PAD, self.family))
        self._upgraded(version)

    def _upgraded(self, version: int) -> None:
        """Save an upgraded file, once; the file as it was is kept beside it."""
        try:
            backup = self.path.with_name(f"{self.path.name}.v{version}.bak")
            backup.write_bytes(self.path.read_bytes())
        except OSError as exc:
            log.debug("_upgraded: no backup: %s", exc)
        try:
            self.save()                                         # written with the new version: done once
        except OSError as exc:
            log.debug("_migrate: ignored %s", exc)

    def effective(self, scope: str, family: str | None = None) -> dict:
        """The maps that apply for `scope`: an app's changes over its family's profile, a program's over the console's."""
        own = self.profiles.get(scope)
        if not scope.startswith(SPARSE):
            return {m: dict((own or self.profiles["default"])[m]) for m in MAPS}
        if scope.startswith("program:"):
            parent, layers = self.console(), [PROGRAMS.get(scope), own]
        else:
            family = family if family in self.profiles else self.family(scope[4:])
            parent, layers = self.profiles[family], [own]
        out = {m: dict(parent[m]) for m in MAPS}
        for layer in filter(None, layers):
            for button in BUTTONS:
                if button in layer["base"] and button not in layer["long"]:
                    out["long"].pop(button, None)          # a redefined button does not keep the parent's long action
            for m in MAPS:
                out[m].update(layer.get(m, {}))
                out[m] = {b: v for b, v in out[m].items() if v}
        return out

    def profile_for(self, ctx: str, family: str = "default") -> dict:
        """What is published for a context: 'launcher', a family, 'app:<Name>' (over the app's family) or 'program:<name>'."""
        if ctx == PICKER_CONTEXT:                  # a picker: its family's buttons, Start confirms the choice instead of going home
            prof = self.profile_for("kurokkuwa")
            return {**prof, "base": {**prof["base"], "START": CONFIRM_KEYS}}
        if not ctx.startswith(SPARSE) and ctx not in self.profiles:
            ctx = family if family in self.profiles else "default"
        return {**self.effective(ctx, family if ctx.startswith("app:") else None), "long_ms": self.long_ms}

    def changed(self, scope: str, button: str, kind: str) -> bool:
        """Does the app `scope` define this press itself (rather than following its family)?"""
        return button in self.profiles.get(scope, {}).get(kind, {})

    def has_own(self, scope: str) -> bool:
        return any(self.profiles.get(scope, {}).get(m) for m in MAPS)

    def save(self) -> None:
        write_json(self.path, {"version": PAD_VERSION, "long_ms": self.long_ms, "clear_line": self.clear_line,
                               "profiles": self.profiles})
        self._seen = self._stamp()

    def set_binding(self, scope: str, button: str, kind: str, binding: str | None) -> None:
        """Set one press (`kind`: "base" = short, "long"). "" = nothing; None = follow the parent again (sparse views)."""
        sparse = scope.startswith(SPARSE)
        short_before = self.effective(scope)["base"].get(button, "") if sparse else ""
        prof = self.profiles.setdefault(scope, {m: {} for m in MAPS})
        if binding or (binding == "" and sparse):
            prof[kind][button] = binding
        else:
            prof[kind].pop(button, None)
        if sparse and kind == "long" and binding and button not in prof["base"]:
            prof["base"][button] = short_before                    # so that the short press stays what it was
        if sparse and not any(prof.values()):
            del self.profiles[scope]
        self._changed()

    def set_clear_line(self, on: bool) -> None:
        self.clear_line = on
        self._changed()

    def set_long_ms(self, value: int) -> None:
        self.long_ms = clamp_long(value)
        self._changed()

    def reset(self, scope: str) -> None:
        """A sparse view forgets its changes; the others return to their factory values."""
        if scope.startswith(SPARSE):
            self.profiles.pop(scope, None)
        else:
            self.profiles[scope] = copy.deepcopy(DEFAULT_PAD[scope])
        self._changed()

    def _changed(self) -> None:
        self.save()
        self.on_change()


def clamp_long(value) -> int:
    return min(LONG_MAX, max(LONG_MIN, value)) if type(value) is int else LONG_MS


def clean_map(found, empty: bool = False) -> dict:
    """The valid entries of a saved map; `empty` keeps "" (an app saying "nothing")."""
    if not isinstance(found, dict):
        return {}
    return {b: v for b, v in found.items()
            if b in BUTTONS and isinstance(v, str) and (BINDING_RE.match(v) or (empty and v == ""))}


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

    def __init__(self, folder: Path, vt: int, pid: int | None = None, suffix: str = ""):
        self.path, self.vt = Path(folder) / f"vt{vt}{suffix}.json", vt      # suffix ".agent": the console agent's file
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
