"""What every app does with the vault (mixed into `AppShell`): open and lock it, choose the code, keep it open while the
owner is active, and stay silent about it while it is meant to be invisible."""
from __future__ import annotations

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.vault import Vault

from .layers import MenuItem
from .vault_layer import CodeLayer


class VaultActions:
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
        if not self.vault.has_code or self.vault_hidden_actions():
            return []
        label = tr("Lock the vault") if self.vault.unlocked() else tr("Open the vault…")
        return [MenuItem(label, run=lambda: self.run_action("vault.toggle"))]

    def vault_setting_actions(self) -> dict:
        return {"vault.code": self.choose_vault_code} if self.vault_manageable() else {}

    def toggle_vault(self) -> None:
        """One gesture: lock an open vault, ask the code of a closed one, choose a code when there is none."""
        if self.vault.unlocked():
            self.vault.lock()
            self.toast(tr("Vault locked"))
        elif self.vault.damaged:
            self.toast(tr("The vault file is damaged: delete {path} from a terminal", path=self.vault.config))
        elif self.vault.has_code:
            self.layers.append(CodeLayer.ask(self.vault, self._vault_idle, lambda: self.toast(tr("Vault open")),
                                             self.keymap.keys_for("vault.toggle")))
        else:
            self.choose_vault_code()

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
