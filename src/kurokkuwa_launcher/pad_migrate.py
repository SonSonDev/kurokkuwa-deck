"""Upgrades gamepad profile files saved by earlier versions. Pure: data in, profiles of the current format out.

Before version 2 there was no binding for L, R, Select and Start: each saved profile gets the old default of the buttons it
never had. Before version 3, L and R sent previous / next (Alt+arrows): those old defaults become Enter and Escape. Before
version 4 one profile ("default") ruled every app: kurokkuwa apps take it over, and the others lose the old defaults of L, R,
Select and Start, which acted on top of their own clicks and keys. Version 5 brought new defaults (X and Y free, long
presses, no layer button) and apps keep only their changes. Version 6 only added a default: a long B in kurokkuwa
apps. What the user set stays in every case.
"""
from __future__ import annotations

import copy
from collections.abc import Callable

_HOME = "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H"
_PAD = {"A": "KEY_ENTER", "B": "KEY_ESC", "X": _HOME, "Y": "KEY_TAB"}
_OLD = {"L": "KEY_ENTER", "R": "KEY_ESC", "SELECT": "KEY_F1", "START": "KEY_PAUSE"}
V4 = {"launcher": {**_PAD, **_OLD}, "kurokkuwa": {**_PAD, **_OLD}, "terminal": _PAD, "default": _PAD}   # version 4's base keys
OLD_L, OLD_R = "KEY_LEFTALT+KEY_LEFT", "KEY_LEFTALT+KEY_RIGHT"
NEW_IN_V2 = ("L", "R", "SELECT", "START")
LAYOUT_VERSION = 5                                      # files older than this are in another format: see `upgrade`
NEW_LONG = {6: (("kurokkuwa", "B"),)}                   # long presses given a default by a later version
_CONFIRM, _CLOSE, _SETTINGS = "KEY_LEFTCTRL+KEY_ENTER", "KEY_LEFTALT+KEY_F4", "KEY_LEFTCTRL+KEY_COMMA"
# Version 7 moved the roles of Select and Start in kurokkuwa apps: (profile, kind, button) -> (the old default, the new one; "" none).
MOVED = {7: {("kurokkuwa", "base", "SELECT"): ("KEY_F1", _HOME), ("kurokkuwa", "base", "START"): (_HOME, _CONFIRM),
             ("kurokkuwa", "long", "SELECT"): (_SETTINGS, _CLOSE), ("kurokkuwa", "long", "START"): (_CLOSE, "")}}


def _to_v4(bases: dict[str, dict], version: int, family: Callable[[str], str]) -> dict[str, dict]:
    if version < 2:
        for base in bases.values():
            for button in NEW_IN_V2:
                base.setdefault(button, _OLD[button])
    if version < 3:
        for base in bases.values():
            for button, previous in (("L", OLD_L), ("R", OLD_R)):
                if base.get(button) == previous:
                    base[button] = _OLD[button]
    if version < 4:
        saved = set(bases)
        if "default" in saved:
            bases["kurokkuwa"] = dict(bases["default"])
        for name in saved:
            if name == "default" or (name.startswith("app:") and family(name[4:]) != "kurokkuwa"):
                bases[name] = {b: v for b, v in bases[name].items() if _OLD.get(b) != v}
    return bases


def upgrade(data: dict, version: int, defaults: dict, family: Callable[[str], str]) -> dict[str, dict]:
    """The profiles (current format) that a file of `version` holding `data` turns into: only the saved ones."""
    bases = {}
    for name, prof in data.items():
        if isinstance(prof, dict) and isinstance(prof.get("base", {}), dict):
            bases[name] = {b: v for b, v in prof.get("base", {}).items() if isinstance(v, str) and v.startswith("KEY_")}
    out = {}
    for name, base in _to_v4(bases, version, family).items():
        if name.startswith("app:"):
            before = V4[family(name[4:])]
            changes = {b: base.get(b, "") for b in {*base, *before} if base.get(b) != before.get(b)}
            if changes:
                out[name] = {"base": changes, "long": {}}
        elif name in defaults:
            prof = copy.deepcopy(defaults[name])
            for button in {*base, *V4[name]}:
                if base.get(button) != V4[name].get(button):          # the user's own choice
                    prof["long"].pop(button, None)
                    if button in base:
                        prof["base"][button] = base[button]
                    else:
                        prof["base"].pop(button, None)
            out[name] = prof
    return out


def add_defaults(profiles: dict[str, dict], version: int, defaults: dict) -> None:
    """Give a saved file the long presses newer than it, where the button still does its default and has no long one."""
    for since, presses in NEW_LONG.items():
        for name, button in presses if version < since else ():
            prof, default = profiles[name], defaults[name]
            if prof["base"].get(button) == default["base"].get(button) and button not in prof["long"]:
                prof["long"][button] = default["long"][button]


def move_roles(profiles: dict[str, dict], version: int) -> None:
    """Give a saved file the roles newer than it, where the button still does its old default (what the user set stays)."""
    for since, moves in MOVED.items():
        if version >= since:
            continue
        for (name, kind, button), (old, new) in moves.items():
            prof = profiles.get(name)
            if prof is not None and prof.get(kind, {}).get(button) == old:
                if new:
                    prof[kind][button] = new
                else:
                    prof[kind].pop(button, None)
