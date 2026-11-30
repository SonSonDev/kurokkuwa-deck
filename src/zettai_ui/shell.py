"""What every Zettai app does the same way: the look, the interface size, the notice line and the saved shortcuts.

An app subclasses `AppShell` and provides:
  screen, ppi, appearance, use_default_keys   set in its own `__init__`
  shared_dir                                  the folder holding `appearance.json` (shared by every app)
  keymap_path                                 where this app saves its shortcuts
and gets `_apply_appearance`, `_set_look`, `_look_menu`, `scale_ui`, `toast` and `_save_keymap`. It keeps `skin`, `metrics`
and `dirty` up to date; the draw loop reads `skin`/`metrics` and calls `current_toast()`.
"""
from __future__ import annotations

import time

from zettai_core.i18n import tr
from zettai_core.keymap import Keymap

from .layers import MenuItem, MenuLayer
from .metrics import make_metrics
from .skin import make_skin, skin_class, skin_keys

SCALE_STEP = 0.1
SCALE_MIN, SCALE_MAX = 0.6, 2.0


class AppShell:
    TOAST_SECONDS = 3.5
    _toast = ""
    _toast_until = 0.0
    dirty = True

    # --- look
    def _apply_appearance(self) -> None:
        """Rebuild the skin and the metrics from the saved choice and the window size (also on every resize)."""
        a = self.appearance
        self.skin = make_skin(a.skin, a.variant)
        w, h = self.screen.get_size()
        self.metrics = make_metrics(w, h, self.ppi, a.ui_scale)
        self.dirty = True

    def _save_appearance(self) -> None:
        try:
            self.appearance.save(self.shared_dir / "appearance.json")
        except OSError as exc:
            self.toast(tr("Could not save the appearance: {error}", error=exc))

    def _set_look(self, skin_key: str, variant: str) -> None:
        self.appearance.skin, self.appearance.variant = skin_key, variant
        self._apply_appearance()
        self._save_appearance()
        self.toast(f"{self.skin.label} · {self.skin.variant_title()}")

    def _look_menu(self) -> MenuLayer:
        """One entry per skin and variant, the current one checked and under the cursor."""
        items, current = [], 0
        for key in skin_keys():
            cls = skin_class(key)
            for variant in cls.variants:
                on = key == self.skin.key and variant == self.skin.variant
                current = len(items) if on else current
                items.append(MenuItem(f"{cls.label} · {cls(variant).variant_title()}", checked=on,
                                      run=lambda k=key, v=variant: self._set_look(k, v)))
        return MenuLayer(tr("Appearance"), items, cursor=current, key="look")

    def scale_ui(self, action: str) -> None:
        """`app.scale_up` / `app.scale_down`: a step of the interface size, kept between 60 % and 200 % and saved."""
        step = SCALE_STEP if action == "app.scale_up" else -SCALE_STEP
        self.appearance.ui_scale = round(min(SCALE_MAX, max(SCALE_MIN, self.appearance.ui_scale + step)), 2)
        self._apply_appearance()
        self._save_appearance()
        self.toast(tr("Interface size: {percent} %", percent=round(self.appearance.ui_scale * 100)))

    # --- notice line
    def toast(self, text: str) -> None:
        self._toast, self._toast_until, self.dirty = text, time.monotonic() + self.TOAST_SECONDS, True

    def current_toast(self) -> str:
        """The notice to show now; an expired one is dropped."""
        if self._toast and time.monotonic() > self._toast_until:
            self._toast = ""
        return self._toast

    # --- shortcuts
    def _save_keymap(self, km: Keymap) -> None:
        if not self.use_default_keys:           # `--default-keys` is a recovery run: do not overwrite the saved shortcuts
            km.save(self.keymap_path)
