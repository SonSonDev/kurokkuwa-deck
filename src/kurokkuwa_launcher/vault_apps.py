"""The launcher and the vault: applications put in it are in no list while it is closed (mixed into `LauncherApp`)."""
from __future__ import annotations

import time

from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.layers import MenuItem
from kurokkuwa_ui.vault_actions import WATCH_EVERY

from .desktop import AppEntry


class VaultApps:
    _concealed: frozenset[str] = frozenset()       # what the vault leaves out of every list now

    @staticmethod
    def _vault_key(app: AppEntry) -> str:
        return app.wm_class or app.name

    def _is_concealed(self, app: AppEntry) -> bool:
        return self._vault_key(app) in self._concealed

    def watch_vault(self, force: bool = False, starting: bool = False) -> bool:
        if not force and time.monotonic() - self._watched < WATCH_EVERY:
            return False
        self._watched = time.monotonic()
        concealed = self.vault.concealed_apps()
        if concealed == self._concealed:
            return False
        if concealed - self._concealed:
            self.layers.clear()                      # a list on screen may name what has just gone
            self.home.stop_moving()
            self._toast = self._toast_app = ""
        self._concealed = concealed
        self.home.refilter()
        self.dirty = True
        return True

    def _running_shown(self) -> list:
        gone = {a.name for a in self.home.all_apps if self._is_concealed(a)}
        return [e for e in self.running.entries if e.name not in gone]

    def _vault_item(self) -> list[MenuItem]:
        """For the selected app, while the vault is open."""
        app = self.home.current
        if app.special or not self.vault.unlocked():
            return []
        key = self._vault_key(app)
        inside = self.vault.protects(key)
        label = tr("Take the selected app out of the vault") if inside else tr("Put the selected app in the vault")
        return [MenuItem(label, run=lambda: self.put_in_vault(key, not inside))]
