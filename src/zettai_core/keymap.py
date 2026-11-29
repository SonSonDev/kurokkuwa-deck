"""Chords, contexts and the user-remappable keymap. Pure logic: no Pygame import.

A *chord* is a normalised string: modifiers in the order ctrl, alt, shift, super, then one key name,
all lower case and joined by "+": "ctrl+shift+c", "f5", "shift+/", "ctrl++".
The UI layer turns Pygame events into chords; this module only knows strings, so it is fully testable.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .actions import Action, Context
from .i18n import tr
from .jsonstore import read_json, write_json

MODIFIERS = ("ctrl", "alt", "shift", "super")
_MOD_ALIASES = {"control": "ctrl", "option": "alt", "cmd": "super", "win": "super", "meta": "super"}
_KEY_ALIASES = {"return": "enter", "kp_enter": "enter", "esc": "escape", "del": "delete", "ins": "insert",
                "pgup": "pageup", "pgdn": "pagedown", "spacebar": "space", "plus": "+", "minus": "-",
                "comma": ",", "slash": "/",
                "break": "pause"}  # pygame names the Pause key "break" (the pad's Start button sends it)

# Chords already taken by the launcher's labwc config (~/.config/labwc-launcher/rc.xml): an app never sees them.
RESERVED_CHORDS = frozenset({"ctrl+alt+h", "alt+f4", "ctrl+alt+q"} | {f"ctrl+alt+f{n}" for n in range(1, 7)})

FILE_VERSION = 1

# Chords produced by pointing devices rather than keys: "ball+down" (trackball steps), "wheel+up" (mouse wheel).
# They combine with modifiers like any key: "ctrl+wheel+up".
DEVICE_KEYS = {"ball": ("up", "down", "left", "right", "scrollup", "scrolldown", "pageup", "pagedown"),
               "wheel": ("up", "down", "left", "right")}
_DEVICE_NAMES = {"up": "↑", "down": "↓", "left": "←", "right": "→", "scrollup": "scroll ↑", "scrolldown": "scroll ↓",
                 "pageup": "page ↑", "pagedown": "page ↓"}


class ReservedChordError(ValueError):
    """The chord is handled by the system and cannot be bound."""


@dataclass(frozen=True)
class Conflict:
    action_id: str
    chord: str
    kind: str  # "same": same context, the two actions would fight; "shadow": parent/child context, the child wins


class ConflictError(Exception):
    def __init__(self, conflicts: Sequence[Conflict]):
        super().__init__("; ".join(f"{c.chord} used by {c.action_id}" for c in conflicts))
        self.conflicts = tuple(conflicts)


def normalize_chord(text: str) -> str:
    """Return the canonical form of a chord, or raise ValueError."""
    s = text.strip().lower().replace(" ", "")
    if not s:
        raise ValueError("empty chord")
    if s == "+":
        mods, key = [], "+"
    elif s.endswith("++"):  # the key is "+" itself: "ctrl++"
        mods, key = [m for m in s[:-2].split("+") if m], "+"
    else:
        *mods, key = s.split("+")
    mods = [_MOD_ALIASES.get(m, m) for m in mods]
    if mods and mods[-1] in DEVICE_KEYS:  # "ball+down": the last "modifier" names the device
        device = mods.pop()
        if key not in DEVICE_KEYS[device]:
            raise ValueError(f"{device} has no {key!r} in {text!r}")
        key = f"{device}+{key}"
    bad = [m for m in mods if m not in MODIFIERS]
    if bad:
        raise ValueError(f"unknown modifier {bad[0]!r} in {text!r}")
    key = _MOD_ALIASES.get(key, key)
    key = _KEY_ALIASES.get(key, key)
    if not key or key in MODIFIERS or key in DEVICE_KEYS:
        raise ValueError(f"a chord needs a key, not only modifiers or a device name: {text!r}")
    return "+".join([m for m in MODIFIERS if m in mods] + [key])


def format_chord(chord: str) -> str:
    """Human-readable chord for menus and the help overlay: 'ctrl+shift+c' -> 'Ctrl+Shift+C'."""
    if chord == "shift+/":
        return "?"  # on the US layout the help key is read as the character it types
    for device, keys in DEVICE_KEYS.items():
        for k in keys:
            tail = f"{device}+{k}"
            if chord == tail or chord.endswith("+" + tail):
                mods = [m.capitalize() for m in chord[:len(chord) - len(tail)].split("+") if m]
                return "+".join([*mods, f"{device.capitalize()} {_DEVICE_NAMES[k]}"])
    names = {"escape": "Esc", "enter": "Enter", "pageup": "PgUp", "pagedown": "PgDn", "backspace": "Backspace",
             "delete": "Del", "insert": "Ins", "space": "Space", "tab": "Tab"}
    out = []
    for part in chord.split("+") if not chord.endswith("++") else chord[:-2].split("+") + ["+"]:
        out.append(names.get(part, part.capitalize() if len(part) > 1 else part.upper()))
    return "+".join(p for p in out if p)


Contexts = Mapping[str, Context]


def context_chain(contexts: Contexts, context: str) -> list[str]:
    """The context then its parents: ['browser', 'list', 'global']."""
    chain = []
    cur: str | None = context
    while cur is not None:
        if cur not in contexts:
            raise KeyError(f"unknown context {cur!r}")
        if cur in chain:
            raise ValueError(f"context cycle at {cur!r}")
        chain.append(cur)
        cur = contexts[cur].parent
    return chain


class Keymap:
    """Defaults from the action registry plus the user's overrides (an override replaces all keys of its action)."""

    def __init__(self, actions: Iterable[Action], contexts: Contexts,
                 overrides: Mapping[str, Sequence[str]] | None = None):
        self.actions: dict[str, Action] = {a.id: a for a in actions}
        self.contexts = contexts
        for a in self.actions.values():
            if a.context not in contexts:
                raise KeyError(f"{a.id}: unknown context {a.context!r}")
        self._overrides: dict[str, tuple[str, ...]] = {}
        self._unknown: dict[str, list] = {}  # ids of actions this version does not know: written back untouched
        self.problems: list[str] = []
        for action_id, chords in (overrides or {}).items():
            self._load_override(action_id, chords)
        self._index: dict[tuple[str, str], str] | None = None

    def _load_override(self, action_id: str, chords) -> None:
        if action_id not in self.actions:
            self._unknown[action_id] = list(chords) if isinstance(chords, (list, tuple)) else []
            return
        try:
            self._overrides[action_id] = tuple(dict.fromkeys(self._checked(c) for c in chords))
        except (ValueError, TypeError) as exc:
            self.problems.append(tr("{action}: {error}; default keys kept", action=action_id, error=exc))

    @staticmethod
    def _checked(chord: str) -> str:
        norm = normalize_chord(chord)
        if norm in RESERVED_CHORDS:
            raise ReservedChordError(tr("{chord} is reserved by the system", chord=norm))
        return norm

    # --- reading
    def keys_for(self, action_id: str) -> tuple[str, ...]:
        if action_id in self._overrides:
            return self._overrides[action_id]
        return tuple(normalize_chord(k) for k in self.actions[action_id].keys)

    def is_customized(self, action_id: str) -> bool:
        return action_id in self._overrides

    def _build_index(self) -> dict[tuple[str, str], str]:
        index: dict[tuple[str, str], str] = {}
        for action in self.actions.values():
            for chord in self.keys_for(action.id):
                index.setdefault((action.context, chord), action.id)
        return index

    def resolve(self, context: str, chord: str) -> str | None:
        """The action triggered by `chord` in `context` (the context first, then its parents), or None."""
        if self._index is None:
            self._index = self._build_index()
        for ctx in context_chain(self.contexts, context):
            hit = self._index.get((ctx, chord))
            if hit:
                return hit
        return None

    def help_entries(self, context: str) -> list[tuple[Action, tuple[str, ...]]]:
        """Every action usable in `context` with its keys, the context's own actions first (for the help overlay)."""
        chain = context_chain(self.contexts, context)
        found = [a for a in self.actions.values() if a.context in chain]
        found.sort(key=lambda a: (chain.index(a.context), list(self.actions).index(a.id)))
        return [(a, self.keys_for(a.id)) for a in found]

    # --- changing
    def conflicts_for(self, action_id: str, chord: str) -> list[Conflict]:
        chord = normalize_chord(chord)
        ctx = self.actions[action_id].context
        found = []
        for other in self.actions.values():
            if other.id == action_id or chord not in self.keys_for(other.id):
                continue
            kind = self._relation(ctx, other.context)
            if kind:
                found.append(Conflict(other.id, chord, kind))
        return found

    def _relation(self, a: str, b: str) -> str | None:
        if a == b:
            return "same"
        if a in context_chain(self.contexts, b) or b in context_chain(self.contexts, a):
            return "shadow"
        return None

    def set_keys(self, action_id: str, chords: Iterable[str], *, steal: bool = False) -> None:
        """Bind `chords` to the action. A chord already used in the same context raises ConflictError, unless
        `steal` is true: the other action then loses it. Shadowing a parent context's key is allowed."""
        if action_id not in self.actions:
            raise KeyError(action_id)
        new = tuple(dict.fromkeys(self._checked(c) for c in chords))
        hard = [c for chord in new for c in self.conflicts_for(action_id, chord) if c.kind == "same"]
        if hard and not steal:
            raise ConflictError(hard)
        for c in hard:
            self._overrides[c.action_id] = tuple(k for k in self.keys_for(c.action_id) if k != c.chord)
        self._overrides[action_id] = new
        self._index = None

    def reset(self, action_id: str) -> None:
        self._overrides.pop(action_id, None)
        self._index = None

    def reset_all(self) -> None:
        self._overrides.clear()
        self._index = None

    # --- persistence
    def to_dict(self) -> dict:
        bindings = {k: list(v) for k, v in self._overrides.items()}
        bindings.update(self._unknown)
        return {"version": FILE_VERSION, "bindings": dict(sorted(bindings.items()))}

    @classmethod
    def from_dict(cls, actions: Iterable[Action], contexts: Contexts, data: Mapping) -> "Keymap":
        bindings = data.get("bindings") if isinstance(data, Mapping) else None
        return cls(actions, contexts, bindings if isinstance(bindings, Mapping) else {})

    def save(self, path: Path) -> None:
        """Write atomically (temp file then rename): a crash never leaves a half-written keymap."""
        write_json(path, self.to_dict())


def load_keymap(actions: Iterable[Action], contexts: Contexts, path: Path) -> Keymap:
    """Defaults when the file is missing; a damaged file is left in place and reported in `Keymap.problems`."""
    actions = tuple(actions)
    try:
        data = read_json(path)
    except (OSError, ValueError) as exc:
        km = Keymap(actions, contexts)
        km.problems.append(tr("{path}: unreadable ({error}); defaults used, the file is kept as it is", path=path, error=exc))
        return km
    return Keymap(actions, contexts) if data is None else Keymap.from_dict(actions, contexts, data)
