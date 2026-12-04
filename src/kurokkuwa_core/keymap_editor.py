"""State machine of the shortcut editor screen. Pure: the UI draws it and forwards chords and actions.

Modes: "browse" (move over the actions), "capture" (the next key press is the new shortcut, read raw so that any key
can be chosen except Esc, which cancels), "confirm" (the chosen shortcut belongs to another action: Enter takes it,
Esc cancels; both read raw so that a broken keymap can never lock the user inside this screen).
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .actions import Action
from .i18n import tr
from .keymap import ConflictError, Keymap, ReservedChordError, format_chord


@dataclass
class _Pending:
    action_id: str
    chords: tuple[str, ...]
    conflicts: tuple


class KeymapEditor:
    def __init__(self, keymap: Keymap, save: Callable[[Keymap], None], hidden: tuple[str, ...] = ()):
        """`hidden`: actions that are not listed (their shortcuts still count in conflicts)."""
        self.keymap = keymap
        self._save = save
        order = {c: i for i, c in enumerate(keymap.contexts)}
        index = {a: i for i, a in enumerate(keymap.actions)}
        self.actions: list[Action] = sorted((a for a in keymap.actions.values() if a.id not in hidden), key=lambda a: (order[a.context], index[a.id]))
        self.cursor = 0
        self.mode = "browse"
        self.message = ""
        self._adding = False
        self._pending: _Pending | None = None

    def group_label(self, context: str) -> str:
        return self.keymap.contexts[context].title

    @property
    def current(self) -> Action:
        return self.actions[self.cursor]

    @property
    def wants_raw_keys(self) -> bool:
        return self.mode in ("capture", "confirm")

    def move(self, delta: int) -> None:
        self.cursor = min(max(self.cursor + delta, 0), len(self.actions) - 1)
        self.message = ""

    def first(self) -> None:
        self.move(-len(self.actions))

    def last(self) -> None:
        self.move(len(self.actions))

    # --- editing
    def begin_capture(self, *, add: bool = False) -> None:
        self.mode, self._adding, self.message = "capture", add, ""

    def raw_chord(self, chord: str) -> None:
        """A key press while `wants_raw_keys` is true."""
        if self.mode == "capture":
            if chord == "escape":
                self.cancel()
            else:
                self._bind(chord)
        elif self.mode == "confirm":
            self.confirm() if chord == "enter" else self.cancel() if chord == "escape" else None

    def _bind(self, chord: str) -> None:
        a = self.current
        chords = (*self.keymap.keys_for(a.id), chord) if self._adding else (chord,)
        try:
            self.keymap.set_keys(a.id, chords)
        except ReservedChordError as exc:
            self.mode, self.message = "browse", str(exc)
            return
        except ConflictError as exc:
            self._pending = _Pending(a.id, chords, exc.conflicts)
            names = ", ".join(f"“{self.keymap.actions[c.action_id].title}”" for c in exc.conflicts)
            self.mode = "confirm"
            self.message = tr("{key} already does {names}. Enter takes it, Esc cancels.",
                              key=format_chord(exc.conflicts[0].chord), names=names)
            return
        self._done()

    def confirm(self) -> None:
        p = self._pending
        if self.mode == "confirm" and p:
            self.keymap.set_keys(p.action_id, p.chords, steal=True)
            self._done()

    def cancel(self) -> None:
        self.mode, self._pending, self.message = "browse", None, ""

    def clear(self) -> None:
        self.keymap.set_keys(self.current.id, ())
        self._done()

    def reset(self) -> None:
        self.keymap.reset(self.current.id)
        self._done()

    def reset_all(self) -> None:
        self.keymap.reset_all()
        self._done(tr("All shortcuts restored"))

    def _done(self, message: str = "") -> None:
        self.mode, self._pending = "browse", None
        try:
            self._save(self.keymap)
            self.message = message
        except OSError as exc:
            self.message = tr("Could not save the shortcuts: {error}", error=exc)
