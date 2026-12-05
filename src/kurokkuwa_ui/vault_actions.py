"""What every app does with the vault (mixed into `AppShell`): open and lock it, choose the code, keep it open while the
owner is active, and stay silent about it while it is meant to be invisible."""
from __future__ import annotations

import time

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.keymap import format_chord
from kurokkuwa_core.vault import Vault

from .layers import MenuItem
from .painter import Painter
from .vault_layer import CodeLayer, DoorLayer

WATCH_EVERY = 0.25      # seconds between two looks at the shared state


class VaultDoor:
    """The part of an application that can be put in the vault as a whole: set `vault_id` (the class of its window), call
    `guard_vault` when the loop starts and `watch_vault` at each turn. While locked, only the prompt is drawn and only it
    receives keys: nothing behind it can be seen or driven."""

    vault_id = ""
    door: DoorLayer | None = None
    _watched = 0.0

    def guard_vault(self) -> None:
        self.watch_vault(force=True, starting=True)

    def watch_vault(self, force: bool = False, starting: bool = False) -> bool:
        """Raise or remove the prompt as the vault closes or opens (here or in another app). True when that changed."""
        if self.door is not None and self.door.live:
            self.dirty = True                       # the countdown
        if not self.vault_id or (not force and time.monotonic() - self._watched < WATCH_EVERY):
            return False
        self._watched = time.monotonic()
        shut = self.vault_shut()
        if shut == (self.door is not None):
            return False
        keys = self.keymap.keys_for("app.quit")
        self.door = DoorLayer.guard(self.vault, self._vault_idle, starting=starting,
                                    quit_key=format_chord(keys[0]) if keys else "Alt+F4") if shut else None
        self.dirty = True
        return True

    def vault_shut(self) -> bool:
        """Whether only the prompt may show now."""
        return self.vault.concealed(self.vault_id)

    def door_chord(self, chord: str) -> None:
        if chord.startswith(("ball+", "wheel+")):
            return
        if chord in self.keymap.keys_for("app.quit"):
            if self.door.starting:
                self.running = False                # nothing was done yet: nothing to ask about
            else:
                self.on_quit_request("app.quit while locked")
            return
        self.door.raw_chord(chord)
        if self.door.refused:
            self.running = False
        elif self.door.closed:
            self.watch_vault(force=True)

    def draw_door(self) -> None:
        p = Painter(self.screen, self.skin, self.metrics)
        p.fill(self.screen.get_rect(), self.skin.palette.bg)
        self.door.draw(p)
        self.dirty = False


class VaultActions(VaultDoor):
    _vault: Vault | None = None

    @property
    def vault(self) -> Vault:
        if self._vault is None:
            self._vault = Vault.for_shared(self.shared_dir)
        return self._vault

    @vault.setter
    def vault(self, vault: Vault) -> None:      # tests inject one with their own clocks
        self._vault = vault

    def _vault_setting(self, key: str, default):
        return default if self.settings_store is None else self.settings_store.get(key)

    def _vault_idle(self) -> float | None:
        minutes = self._vault_setting("vault.idle", "10")
        return None if minutes == "never" else int(minutes) * 60

    def vault_manageable(self) -> bool:
        """Whether its settings may be seen and changed: there is no code yet, or the vault is open."""
        return not self.vault.has_code or self.vault.unlocked()

    def vault_hidden_actions(self) -> tuple[str, ...]:
        """What the help and the shortcut editor leave out: a locked vault that is meant to be invisible."""
        if self.vault.has_code and not self.vault.unlocked() and self._vault_setting("vault.visibility", "hidden") == "hidden":
            return ("vault.toggle",)
        return ()

    def vault_menu_items(self) -> list[MenuItem]:
        """The entry of the Actions menu: to lock an open vault, and to open a closed one when it may show itself."""
        if not self.vault.has_code or "vault.toggle" in self.vault_hidden_actions():
            return []
        opened = self.vault.unlocked()
        label = tr("Lock the vault") if opened else tr("Open the vault…")
        items = [MenuItem(label, run=lambda: self.run_action("vault.toggle"))]
        if opened and self.vault_id:
            inside = self.vault.protects(self.vault_id)
            label = tr("Take this app out of the vault") if inside else tr("Put this app in the vault")
            items.append(MenuItem(label, run=lambda: self.put_in_vault(self.vault_id, not inside)))
        return items

    def put_in_vault(self, app: str, inside: bool) -> None:
        try:
            self.vault.set_protected(app, inside)
        except (OSError, PermissionError) as exc:
            self.toast(tr("The vault could not be changed: {error}", error=exc))
            return
        self.toast(tr("In the vault: hidden when it is locked") if inside else tr("Out of the vault"))
        self.watch_vault(force=True)

    def vault_setting_actions(self) -> dict:
        return {"vault.code": self.choose_vault_code} if self.vault_manageable() else {}

    def toggle_vault(self) -> None:
        """One gesture: lock an open vault, ask the code of a closed one, choose a code when there is none."""
        if self.vault.unlocked():
            self.vault.lock()
            self.toast(tr("Vault locked"))
            self.watch_vault(force=True)
        elif self.vault.damaged:
            self.toast(tr("The vault file is damaged: delete {path} from a terminal", path=self.vault.config))
        elif self.vault.has_code:
            self.layers.append(CodeLayer.ask(self.vault, self._vault_idle, self._vault_opened, self.keymap.keys_for("vault.toggle")))
        else:
            self.choose_vault_code()

    def _vault_opened(self) -> None:
        self.toast(tr("Vault open"))
        self.watch_vault(force=True)

    def choose_vault_code(self) -> None:
        if not self.vault_manageable():
            return
        self.layers.append(CodeLayer.choose(self.vault, lambda: self.toast(tr("The code is set; the vault is open")),
                                            self.keymap.keys_for("vault.toggle")))

    def vault_activity(self) -> None:
        """A key, a button or the ball: the open vault stays open."""
        self.vault.touch(self._vault_idle())

    def leave_vault(self) -> None:
        """The app is ending."""
        if self._vault_setting("vault.lock_on_close", False):
            self.vault.lock()
