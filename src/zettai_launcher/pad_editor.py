"""State machine of the gamepad configuration screen. Pure: the UI draws `rows()` and forwards chords and actions.

Rows: the profile (scope), the layer button, then each button alone and (when a layer button is set) "layer + button".
Enter on a button row opens the list of presets (or captures a key); Delete clears; the last row resets the profile.
Modes: "browse", "pick" (preset list), "capture" (next key press, read raw; Esc cancels).
"""
from __future__ import annotations

from dataclasses import dataclass

from zettai_core.i18n import tr

from .pad import BUTTONS, PRESETS, PadStore, binding_label, chord_to_binding


@dataclass(frozen=True)
class PadRow:
    kind: str            # "scope", "layer", "bind", "reset"
    label: str
    value: str = ""
    button: str = ""
    layer_col: bool = False


class PadEditor:
    def __init__(self, store: PadStore, scopes: list[str], scope: str | None = None):
        self.store, self.scopes = store, scopes
        self.scope = scope if scope in scopes else scopes[0]
        self.cursor = 0
        self.mode = "browse"
        self.pick = 0
        self.message = ""

    # --- reading
    def scope_label(self, scope: str | None = None) -> str:
        scope = scope or self.scope
        if scope == "launcher":
            return tr("Launcher")
        names = {"zettai": tr("Zettai apps"), "terminal": tr("Terminal"), "default": tr("Other apps")}
        if scope in names:
            return names[scope]
        family = names[self.store.family(scope[4:])]
        return scope[4:] + " " + (tr("(own profile)") if scope in self.store.profiles else tr("(as {profile})", profile=family))

    def rows(self) -> list[PadRow]:
        prof, _ = self.store.view(self.scope)
        layer = prof["layer"]
        rows = [PadRow("scope", tr("Profile"), self.scope_label()), PadRow("layer", tr("Layer button"), layer or tr("None"))]
        for b in BUTTONS:
            note = "  " + tr("(in addition to the click)") if b in ("L", "R") else ""
            rows.append(PadRow("bind", b + note, binding_label(prof["base"].get(b, "")), b, False))
            if layer:
                rows.append(PadRow("bind", f"{layer} + {b}", binding_label(prof["layer_map"].get(b, "")), b, True))
        rows.append(PadRow("reset", tr("Delete this app's profile") if self.scope.startswith("app:") else tr("Restore the defaults")))
        return rows

    @property
    def wants_raw_keys(self) -> bool:
        return self.mode == "capture"

    @property
    def current(self) -> PadRow:
        return self.rows()[self.cursor]

    # --- moving
    def move(self, delta: int) -> None:
        if self.mode == "pick":
            self.pick = min(max(self.pick + delta, 0), len(PRESETS) - 1)
        elif self.mode == "browse":
            self.cursor = min(max(self.cursor + delta, 0), len(self.rows()) - 1)
            self.message = ""

    def change(self, delta: int) -> None:
        """Left/right on the profile and layer rows."""
        row = self.current
        if self.mode != "browse":
            return
        if row.kind == "scope":
            i = self.scopes.index(self.scope)
            self.scope = self.scopes[(i + delta) % len(self.scopes)]
            self.cursor = min(self.cursor, len(self.rows()) - 1)
        elif row.kind == "layer":
            opts = [None, *BUTTONS]
            prof, _ = self.store.view(self.scope)
            self.store.set_layer(self.scope, opts[(opts.index(prof["layer"]) + delta) % len(opts)])
            self.cursor = min(self.cursor, len(self.rows()) - 1)

    # --- editing
    def activate(self) -> None:
        """Enter."""
        row = self.current
        if self.mode == "pick":
            binding = PRESETS[self.pick][1]
            if binding == "@capture":
                self.mode = "capture"
            else:
                self.store.set_binding(self.scope, row.button, row.layer_col, binding)
                self.mode = "browse"
        elif row.kind in ("scope", "layer"):
            self.change(1)
        elif row.kind == "bind":
            prof, _ = self.store.view(self.scope)
            cur = (prof["layer_map"] if row.layer_col else prof["base"]).get(row.button, "")
            self.pick = next((i for i, p in enumerate(PRESETS) if p[1] == cur), 0)
            self.mode = "pick"
        elif row.kind == "reset":
            self.store.reset(self.scope)
            self.cursor = 0

    def clear(self) -> None:
        row = self.current
        if self.mode == "browse" and row.kind == "bind":
            self.store.set_binding(self.scope, row.button, row.layer_col, "")

    def cancel(self) -> bool:
        """Esc: leaves capture/pick, else asks the screen to close. Returns True when the screen should close."""
        if self.mode != "browse":
            self.mode = "browse"
            return False
        return True

    def raw_chord(self, chord: str) -> None:
        """A key press while capturing: a chord ('ctrl+c') or a lone modifier ('ctrl')."""
        if chord == "escape":
            self.mode = "browse"
            return
        binding = chord_to_binding(chord)
        if binding is None:
            self.message = tr("That key cannot be used for a button")
            return
        row = self.current
        self.store.set_binding(self.scope, row.button, row.layer_col, binding)
        self.mode, self.message = "browse", ""
