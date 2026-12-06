"""The explorer and the vault (mixed into `App`): what its rules hold is not listed while it is closed, and files, folders
are put in or out from the explorer while it is open."""
from __future__ import annotations

import os
import time

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_core.log import get as get_logger
from kurokkuwa_media.thumbs import ThumbCache
from kurokkuwa_media.vault_gate import VaultGate
from kurokkuwa_ui.dialogs import choice_layer
from kurokkuwa_ui.vault_actions import WATCH_EVERY
from kurokkuwa_ui.vault_layer import CodeLayer

from .clipboard import Clipboard
from .image_editor import ImageEditorLayer
from .job_layers import JobLayer
from .text_editor import TextEditorLayer
from .video_editor import VideoEditorLayer

log = get_logger(__name__)

# Layers that hold work: they are never closed by a lock, the whole window waits behind the prompt instead.
WORK_LAYERS = (JobLayer, TextEditorLayer, ImageEditorLayer, VideoEditorLayer)


class VaultFiles:
    vault_gate: VaultGate
    _seen_vault: tuple = (False, None)     # (open, rules) as last applied to the screen
    _seen_at = 0.0
    _veiled = False                        # closed while work was open: only the prompt shows until it opens again

    def init_vault_files(self) -> None:
        gate = self.vault_gate = VaultGate(self.vault, self.library, lambda: bool(self.settings_store.get("vault.mark")))

        def forget_pictures() -> None:
            self.thumbs_cache().clear()
            ThumbCache(self.cache_dir / "covers").clear()
            self.preview.clear()

        gate.grew = forget_pictures
        self.thumbs_cache().private = gate.covered              # held pictures are never written
        self.preview.shown = gate.shown
        for browser in self.browsers:
            browser.shown = gate.shown
        self.files.on_moved = self._vault_follow
        self.files.on_deleted = self._vault_forget
        self.org.gate = gate
        self.trash.shown = lambda original: gate.shown(str(original), True)
        scan_excluder = self.nav.excluder
        self.nav.excluder = self.org.excluder = lambda: self._scan_filter(scan_excluder())
        self.trash.on_purged = lambda originals: self._vault_forget([str(o) for o in originals])
        self._seen_vault = (gate.open, gate.rules)
        if not gate.open and gate.holds_something:
            self._hide_held()

    # --- following the state
    def vault_shut(self) -> bool:
        if self._veiled and self.vault.unlocked():
            self._veiled = False
        return self._veiled or super().vault_shut()

    def watch_vault(self, force: bool = False, starting: bool = False) -> bool:
        due = force or time.monotonic() - self._seen_at >= WATCH_EVERY
        now = (self.vault.unlocked(), self.vault.rules()) if due else self._seen_vault
        changed = now != self._seen_vault
        if due:
            self._seen_at = time.monotonic()
        if changed:
            self._seen_vault = now
            self.vault_gate.reload()
            self.preview.clear()
            if not now[0] and self.vault_gate.holds_something:
                self._hide_held()
            else:
                for browser in self.browsers:
                    browser.apply_gate()
            self.dirty = True
        return super().watch_vault(force or changed, starting) or changed

    def _hide_held(self) -> None:
        """The vault is closed: nothing it holds may stay on screen."""
        gate = self.vault_gate
        if any(isinstance(layer, WORK_LAYERS) for layer in self.layers):
            self._veiled = True
        else:
            for layer in list(reversed(self.layers)):
                close = getattr(layer, "close", None)
                if close:
                    close()
            self.layers.clear()
            self.arch.prune_temp(-1)         # what was unpacked to be opened may come from a held archive: all of it goes
        playing = self.background
        if playing is not None and not all(gate.shown(p, True) for p in playing.playlist):
            self._stop_background()
        if not all(gate.shown(p, True) for p in self.files.clipboard.paths):
            self.files.clipboard = Clipboard()
        for browser in self.browsers:
            browser.apply_gate()
        self.preview.clear()
        self._pv_target = None
        self._toast = ""                    # it may name something held

    def _vault_follow(self, pairs) -> None:
        try:
            self.vault_gate.moved(pairs)
        except OSError as exc:
            log.warning("the vault could not follow a move: %s", exc)
            self.toast(tr("The vault could not be changed: {error}", error=exc))

    def row_notes(self, paths: list[str]) -> dict[str, str]:
        """The notes beside the rows (tags, star), and the discreet mark of what the open vault holds (a setting)."""
        notes = dict(self._notes(paths))
        for path in paths:
            if self.vault_gate.marked(path):
                notes[path] = (notes[path] + " " if path in notes else "") + tr("vault")
        return notes

    def leave_vault(self) -> None:
        """A window that only chooses for another app is not an app being closed: it must not lock the vault under it (the
        app waiting for the choice would drop what it was doing, the choice with it)."""
        if self.picker is None:
            super().leave_vault()

    def _scan_filter(self, excluded):
        """The test every folder scan (search, picture wall, kinds of files) asks: what is held is not found."""
        shown = self.vault_gate.shown
        return lambda path: excluded(path) or not shown(path, True)

    def _vault_forget(self, paths) -> None:
        """Deleted for good: the rules of those paths go, unless a copy is still in the trash (it may come back)."""
        waiting = [str(e.original) for e in self.trash.entries()]
        try:
            self.vault_gate.forgotten(paths, lambda rule: any(o == rule or o.startswith(rule + "/") for o in waiting))
        except OSError as exc:
            log.warning("the vault could not forget deleted paths: %s", exc)

    def vault_hidden_actions(self) -> tuple[str, ...]:
        closed = self.vault.has_code and not self.vault.unlocked()
        return (*super().vault_hidden_actions(), *(("browser.vault",) if closed else ()))

    # --- putting in and out
    def ask_vault(self) -> None:
        if not self.vault.has_code:
            self.choose_vault_code()
            return
        gate, browser = self.vault_gate, self.browser
        gate.reload()
        if not self.vault.unlocked() or gate.rules is None:
            return                               # a closed vault answers nothing
        if browser.site is not None:
            self.toast(tr("Not available inside an archive"))
            return
        choices: list[tuple[str, list[str], bool]] = []          # (label, paths, put in)
        targets = browser.targets()
        if targets:
            inside = all(gate.rules.has("paths", p) for p in targets)
            if len(targets) == 1:
                name = os.path.basename(targets[0])
                label = (tr("Take “{name}” out of the vault", name=name) if inside
                         else tr("Put “{name}” in the vault", name=name))
            else:
                label = (trn("Take {n} item out of the vault", "Take {n} items out of the vault", len(targets)) if inside
                         else trn("Put {n} item in the vault", "Put {n} items in the vault", len(targets)))
            choices.append((label, targets, not inside))
        if browser.results is None:
            held_by = gate.rules.folder_of(browser.path)
            folder = held_by or browser.path
            if folder != os.path.sep:
                name = os.path.basename(folder)
                label = (tr("Take the folder “{name}” out", name=name) if held_by
                         else tr("Put this folder “{name}” in the vault", name=name))
                choices.append((label, [folder], not held_by))
        if not choices:
            return

        def chosen(i: int) -> None:
            _, paths, put = choices[i]
            try:
                for path in paths:
                    gate.put("paths", path, put)
            except (OSError, PermissionError) as exc:
                self.toast(tr("The vault could not be changed: {error}", error=exc))
                return
            self.watch_vault(force=True)
            browser.selected.clear()
            if not put and any(gate.covered(p) for p in paths):
                self.toast(tr("Still in the vault through a folder, a tag or a collection"))
            else:
                self.toast(tr("In the vault: hidden when it is locked") if put else tr("Out of the vault"))

        self.layers.append(choice_layer(tr("Vault"), [], [c[0] for c in choices], chosen, cancel_index=None))

    # --- `kurokkuwa FILE` for a held file
    def ask_to_open(self, path: str) -> bool:
        """For a held file named on the command line: ask the code once, giving up ends the app. True when handled."""
        gate = self.vault_gate
        if gate.shown(path, True):
            return False
        if self.vault.damaged or not self.vault.has_code:
            self.running = False
            return True

        def opened() -> None:
            self.watch_vault(force=True)
            self.open_path(path)

        layer = CodeLayer.ask(self.vault, self._vault_idle, opened, self.keymap.keys_for("vault.toggle"))
        layer.after_close = lambda: None if self.vault.unlocked() else setattr(self, "running", False)
        self.layers.append(layer)
        return True
