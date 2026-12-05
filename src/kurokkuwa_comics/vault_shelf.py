"""Comics and the vault (mixed into `App`): put comics, folders, tags and collections in or out while it is open, and drop
from the screen what has just been locked."""
from __future__ import annotations

import os
import time

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media.comic_viewer import ComicViewerLayer
from kurokkuwa_media.thumbs import ThumbCache
from kurokkuwa_media.vault_gate import VaultGate
from kurokkuwa_ui.dialogs import choice_layer
from kurokkuwa_ui.vault_actions import WATCH_EVERY
from kurokkuwa_ui.vault_layer import CodeLayer


class VaultShelf:
    _seen_vault: tuple = (False, None)     # (open, rules) as last applied to the screen
    _seen_at = 0.0
    _locked_by_hand = False
    _reading = ""                          # the comic of the reader

    def init_vault_gate(self, gate: VaultGate, explorer_thumbs: ThumbCache) -> None:
        def forget_pictures() -> None:
            self.covers.cache.clear()
            explorer_thumbs.clear()
        gate.grew = forget_pictures
        self.covers.cache.private = gate.covered
        self._seen_vault = (gate.open, gate.rules)

    @property
    def vault_gate(self) -> VaultGate | None:
        gate = self.catalogue.gate
        return gate if isinstance(gate, VaultGate) else None

    def vault_hidden_actions(self) -> tuple[str, ...]:
        extra = () if self.vault.unlocked() else ("shelf.vault",)
        return (*super().vault_hidden_actions(), *extra)

    def toggle_vault(self) -> None:
        self._locked_by_hand = self.vault.unlocked()
        try:
            super().toggle_vault()
            self.watch_vault(force=True)
        finally:
            self._locked_by_hand = False

    def watch_vault(self, force: bool = False, starting: bool = False) -> bool:
        changed = super().watch_vault(force, starting)
        if self.vault_gate is None or (not force and time.monotonic() - self._seen_at < WATCH_EVERY):
            return changed
        self._seen_at = time.monotonic()
        now = (self.vault.unlocked(), self.vault.rules())
        if now == self._seen_vault:
            return changed
        was_open, self._seen_vault = self._seen_vault[0], now
        self.vault_gate.reload()
        if not now[0] and self.vault_gate.holds_something:
            self._drop_held(by_hand=self._locked_by_hand and was_open)
        self.refresh()
        return True

    def _drop_held(self, *, by_hand: bool) -> None:
        """The vault has closed: nothing it holds may stay on screen, except a comic being read, if the setting lets it."""
        gate = self.vault_gate
        at = next((i for i, layer in enumerate(self.layers) if isinstance(layer, ComicViewerLayer)), None)
        keep = at is not None and (gate.visible(self._reading)
                                   or (not by_hand and self.settings_store.get("vault.reading") == "finish"))
        del self.layers[:at if keep else len(self.layers)]
        self.state.tags = [t for t in self.state.tags if gate.visible_tag(t.lstrip("-"))]
        self.state.selected.clear()
        self.state.grab = None
        self._surfaces.clear()
        if not by_hand:
            self._toast = ""                     # it may name something held

    # --- putting in and out
    def ask_vault(self) -> None:
        gate, s = self.vault_gate, self.state
        if gate is None or not self.vault.unlocked() or gate.rules is None:
            return                               # a closed vault answers nothing
        gate.reload()
        choices: list[tuple[str, str, str, bool]] = []          # (label, kind, key, put in)

        def offer(kind: str, key: str, put: str, take: str) -> None:
            inside = gate.rules.has(kind, key)
            choices.append((take if inside else put, kind, key, not inside))

        if s.view == "tags":
            row = s.browser.current
            if row is not None and row.kind == "tag":
                offer("tags", row.name, tr("Put the tag “{name}” in the vault", name=row.name),
                      tr("Take the tag “{name}” out", name=row.name))
        elif s.view == "collections" and s.collection is None:
            row = s.clist.current
            if row is not None and row.kind == "collection":
                offer("collections", row.name, tr("Put the collection “{name}” in the vault", name=row.name),
                      tr("Take the collection “{name}” out", name=row.name))
        paths = self._targets() if not s.is_list and s.view != "tags" else []
        if paths:
            inside = all(gate.rules.has("paths", p) for p in paths)
            label = (trn("Take {n} comic out", "Take {n} comics out", len(paths)) if inside
                     else trn("Put {n} comic in the vault", "Put {n} comics in the vault", len(paths)))
            choices.append((label, "paths", "\n".join(paths), not inside))
        if len(paths) == 1:
            held_by = gate.rules.folder_of(os.path.dirname(paths[0]))
            folder = held_by or os.path.dirname(paths[0])
            name = os.path.basename(folder) or folder
            offer("paths", folder, tr("Put its folder “{name}” in the vault", name=name), tr("Take the folder “{name}” out", name=name))
        if not choices:
            return

        def chosen(i: int) -> None:
            _, kind, key, put = choices[i]
            try:
                for one in key.split("\n") if kind == "paths" else [key]:
                    gate.put(kind, one, put)
            except (OSError, PermissionError) as exc:
                self.toast(tr("The vault could not be changed: {error}", error=exc))
                return
            self._seen_vault = (self.vault.unlocked(), self.vault.rules())
            self.state.selected.clear()
            self.refresh()
            if not put and any(gate.covered(p) for p in paths):
                self.toast(tr("Still in the vault through a folder, a tag or a collection"))
            else:
                self.toast(tr("In the vault: hidden when it is locked") if put else tr("Out of the vault"))

        self.push(choice_layer(tr("Vault"), [], [c[0] for c in choices], chosen, cancel_index=None))

    # --- `comics FILE` for a held comic
    def ask_to_open(self, path: str) -> bool:
        """Ask the code for a comic named on the command line, once; giving up ends the app, which says nothing about it.
        False when no code would help."""
        gate = self.vault_gate
        if gate is None or self.vault.unlocked() or self.vault.damaged or not self.vault.has_code or not gate.covered(path):
            return False

        def opened() -> None:
            self.watch_vault(force=True)
            self.open_path(path)

        layer = CodeLayer.ask(self.vault, self._vault_idle, opened, self.keymap.keys_for("vault.toggle"))
        layer.after_close = lambda: None if self.vault.unlocked() else setattr(self, "running", False)
        self.push(layer)
        return True
