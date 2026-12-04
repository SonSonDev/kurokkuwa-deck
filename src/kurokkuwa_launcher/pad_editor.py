"""State machine of the gamepad configuration screen. Pure: the UI draws `rows()` and forwards chords and actions.

Rows: the view (launcher, a family of windows, one app), the long press duration, then a short and a long press per button;
the last row resets the view. Enter on a row opens a list: the views, or the keys a press can send (or captures a key);
Delete clears. In an app's view a press follows its family until changed there.
A console program's view also offers typed commands and key sequences.
Modes: "browse", "pick" (a list), "capture" (next key press, read raw), "type" (a command, until Enter); Esc cancels.
"""
from __future__ import annotations

from dataclasses import dataclass

from kurokkuwa_core.i18n import N_, tr, tr_var

from .pad import BUTTONS, LONG_STEP, PRESETS, PROGRAM_PRESETS, SPARSE, PadStore, binding_label, chord_to_binding

INHERIT = "@inherit"


@dataclass(frozen=True)
class PadRow:
    kind: str            # "scope", "duration", "clear", "bind", "reset"
    label: str
    value: str = ""
    button: str = ""
    press: str = ""      # "base" (short) or "long"


class PadEditor:
    def __init__(self, store: PadStore, scopes: list[str], scope: str | None = None):
        self.store, self.scopes = store, scopes
        self.scope = scope if scope in scopes else scopes[0]
        self.cursor = 0
        self.mode = "browse"
        self.pick = 0
        self.message = ""
        self.typed = ""

    # --- reading
    def scope_label(self, scope: str | None = None) -> str:
        scope = scope or self.scope
        if scope == "launcher":
            return tr("Launcher")
        names = {"kurokkuwa": tr("Kurokkuwa apps"), "terminal": tr("Terminal"), "default": tr("Other apps")}
        if scope in names:
            return names[scope]
        if scope.startswith("program:"):
            program = tr("Shell") if scope == "program:shell" else scope[8:]
            return tr("{program} (console)", program=program)
        family = names[self.store.family(scope[4:])]
        return scope[4:] + " " + (tr("(own buttons)") if self.store.has_own(scope) else tr("(as {profile})", profile=family))

    def value_of(self, button: str, press: str) -> str:
        label = binding_label(self.store.effective(self.scope)[press].get(button, ""))
        if self.scope.startswith(SPARSE) and self.store.changed(self.scope, button, press):
            return label + "  •"
        return label

    def rows(self) -> list[PadRow]:
        rows = [PadRow("scope", tr("Buttons of"), self.scope_label()),
                PadRow("duration", tr("Long press"), tr("{ms} ms", ms=self.store.long_ms))]
        if self.scope == "program:shell":
            rows.append(PadRow("clear", tr("Erase a begun line"), tr("Yes") if self.store.clear_line else tr("No")))
        for b in BUTTONS:
            note = "  " + tr("(in addition to the click)") if b in ("L", "R") else ""
            rows.append(PadRow("bind", b + note, self.value_of(b, "base"), b, "base"))
            rows.append(PadRow("bind", tr("{button}, long press", button=b), self.value_of(b, "long"), b, "long"))
        rows.append(PadRow("reset", tr("Forget this app's changes") if self.scope.startswith("app:") else tr("Restore the defaults")))
        return rows

    def choices(self) -> list[tuple[str, str, bool]]:
        """(text, value, current) of the list being picked from."""
        row = self.current
        if row.kind == "scope":
            return [(self.scope_label(s), s, s == self.scope) for s in self.scopes]
        presets = [(tr_var(name), value) for name, value in PRESETS]
        if self.scope.startswith("program:"):
            commands = [(binding_label(v), v) for v in PROGRAM_PRESETS if v.startswith("TYPE:")]
            sequences = [(binding_label(v), v) for v in PROGRAM_PRESETS if not v.startswith("TYPE:")]
            presets[2:2] = [(tr("Type a command…"), "@type"), *commands, *sequences]
            presets.insert(0, (tr("As the console"), INHERIT))
        elif self.scope.startswith("app:"):
            presets.insert(0, (tr_var(N_("As its family")), INHERIT))
        if self.scope.startswith(SPARSE) and not self.store.changed(self.scope, row.button, row.press):
            current = INHERIT
        else:
            current = self.store.effective(self.scope)[row.press].get(row.button, "")
        return [(text, value, value == current) for text, value in presets]

    @property
    def wants_raw_keys(self) -> bool:
        return self.mode in ("capture", "type")

    @property
    def current(self) -> PadRow:
        return self.rows()[self.cursor]

    # --- moving
    def move(self, delta: int) -> None:
        if self.mode == "pick":
            self.pick = min(max(self.pick + delta, 0), len(self.choices()) - 1)
        elif self.mode == "browse":
            self.cursor = min(max(self.cursor + delta, 0), len(self.rows()) - 1)
            self.message = ""

    def change(self, delta: int) -> None:
        """Left/right on the view, duration and yes/no rows."""
        if self.mode != "browse":
            return
        if self.current.kind == "scope":
            self.scope = self.scopes[(self.scopes.index(self.scope) + delta) % len(self.scopes)]
        elif self.current.kind == "duration":
            self.store.set_long_ms(self.store.long_ms + delta * LONG_STEP)
        elif self.current.kind == "clear":
            self.store.set_clear_line(not self.store.clear_line)

    # --- editing
    def activate(self) -> None:
        """Enter."""
        row = self.current
        if self.mode == "pick":
            value = self.choices()[self.pick][1]
            if row.kind == "scope":
                self.scope, self.mode = value, "browse"
            elif value == "@capture":
                self.mode = "capture"
            elif value == "@type":
                self.mode, self.typed = "type", ""
            else:
                self.store.set_binding(self.scope, row.button, row.press, None if value == INHERIT else value)
                self.mode = "browse"
        elif row.kind in ("scope", "bind"):
            self.pick = next((i for i, c in enumerate(self.choices()) if c[2]), 0)
            self.mode = "pick"
        elif row.kind in ("duration", "clear"):
            self.change(1)
        elif row.kind == "reset":
            self.store.reset(self.scope)
            self.cursor = 0

    def clear(self) -> None:
        row = self.current
        if self.mode == "browse" and row.kind == "bind":
            self.store.set_binding(self.scope, row.button, row.press, "")

    def cancel(self) -> bool:
        """Esc: leaves capture/pick, else asks the screen to close. Returns True when the screen should close."""
        if self.mode != "browse":
            self.mode = "browse"
            return False
        return True

    def raw_chord(self, chord: str) -> None:
        """A key press while capturing: a chord ('ctrl+c') or a lone modifier ('ctrl')."""
        if chord == "escape":
            self.mode, self.message = "browse", ""
            return
        if self.mode == "type":
            self._type(chord)
            return
        binding = chord_to_binding(chord)
        if binding is None:
            self.message = tr("That key cannot be used for a button")
            return
        row = self.current
        self.store.set_binding(self.scope, row.button, row.press, binding)
        self.mode, self.message = "browse", ""

    def _type(self, chord: str) -> None:
        """Writing a command: characters, space, Backspace; Enter keeps it."""
        if chord == "enter":
            if self.typed.strip():
                row = self.current
                self.store.set_binding(self.scope, row.button, row.press, "TYPE:" + self.typed.strip())
            self.mode, self.message = "browse", ""
            return
        if chord == "backspace":
            self.typed = self.typed[:-1]
        elif chord == "space":
            self.typed += " "
        elif len(chord) == 1:
            self.typed += chord
        elif chord.startswith("shift+") and len(chord) == 7:
            self.typed += chord[-1].upper()
        self.message = tr("Command: {text}", text=self.typed)
