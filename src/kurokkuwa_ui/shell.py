"""What every Kurokkuwa app does the same way: the look, the interface size, the notice line, the saved shortcuts and how
window events become actions.

An app subclasses `AppShell` and provides:
  screen, ppi, appearance, use_default_keys   set in its own `__init__`
  keymap, layers (a `LayerStack`)             the shortcuts and the modal layers
  shared_dir                                  the folder holding `appearance.json` (shared by every app)
  keymap_path                                 where this app saves its shortcuts
  context                                     property: the shortcut context of the screen below the layers
  run_action(action)                          what an action does in this app: start with `run_shell_action`
  settings_store                              optional: the Settings screen (`app.settings`), with
  settings_groups, settings_title             the app's own groups, listed first under its name
  settings_actions()                          what its action rows run (extend the shell's)
  _toggle_actions_menu()                      what the menu button opens
and gets the vault (`vault`; its loop calls `leave_vault` when it ends; an app that can be locked sets `vault_id` and
calls `guard_vault` and `watch_vault`, see `vault_actions.VaultDoor`),
`_apply_appearance`, `_set_look`, `_look_menu`, `scale_ui`, `toast`, `_save_keymap`, and `handle_event` with
`on_chord`, `on_text`, `on_ball`, `on_wheel`, `on_quit_request`. It keeps `skin`, `metrics` and `dirty` up to date; the draw
loop reads `skin`/`metrics` and calls `current_toast()`. An app that needs more overrides the hook and calls `super()`.
"""
from __future__ import annotations

import time
from collections.abc import Callable

import pygame

from kurokkuwa_core.i18n import tr, tr_var
from kurokkuwa_core.keymap import Keymap
from kurokkuwa_core.keymap_editor import KeymapEditor

from .actionmenu import actions_menu
from .input import chord_from_event, lone_modifier, wheel_chord
from .layers import HelpLayer, KeymapLayer, MenuItem, MenuLayer
from .metrics import make_metrics
from .settings_layer import SettingsLayer
from .skin import make_skin, next_variant, skin_class, skin_keys
from .trackball_input import route_ball_steps, trackball_test_layer
from .turn import ANGLES, turned_chord
from .vault_actions import VaultActions

SCALE_STEP = 0.1
SCALE_MIN, SCALE_MAX = 0.6, 2.0


class AppShell(VaultActions):
    TOAST_SECONDS = 3.5
    _toast = ""
    _toast_until = 0.0
    dirty = True
    running = True
    _ball = None
    settings_store = None        # the app's settings, when it has a Settings screen
    settings_groups: tuple[str, ...] = ()    # the setting groups that are this app's own
    settings_title = ""                      # its name, the heading above them
    _pending_mod = None          # a modifier pressed alone while a layer captures keys
    _own_text = ""               # the character of the key that opened a text layer: its TEXTINPUT is not for that layer
    _turned = ""                 # the side the view is composed for (see `turn`); "" is the normal view
    _canvas = None               # what a turned view is drawn on before it is turned onto the screen

    # --- look
    def _apply_appearance(self) -> None:
        """Rebuild the skin and the metrics from the saved choice and the window size (also on every resize)."""
        a = self.appearance
        self.skin = make_skin(a.skin, a.variant)
        w, h = self.screen.get_size()
        if self._turned:
            w, h = h, w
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
        self._set_scale(self.appearance.ui_scale + (SCALE_STEP if action == "app.scale_up" else -SCALE_STEP))

    def _size_menu(self) -> MenuLayer:
        """The interface sizes, the current one checked and under the cursor."""
        sizes = [round(SCALE_MIN + i * SCALE_STEP, 2) for i in range(round((SCALE_MAX - SCALE_MIN) / SCALE_STEP) + 1)]
        now = min(sizes, key=lambda s: abs(s - self.appearance.ui_scale))
        items = [MenuItem(f"{round(s * 100)} %", checked=s == now, run=lambda s=s: self._set_scale(s)) for s in sizes]
        return MenuLayer(tr("Interface size"), items, cursor=sizes.index(now), key="size")

    def _set_scale(self, value: float) -> None:
        self.appearance.ui_scale = round(min(SCALE_MAX, max(SCALE_MIN, value)), 2)
        self._apply_appearance()
        self._save_appearance()
        self.toast(tr("Interface size: {percent} %", percent=round(self.appearance.ui_scale * 100)))

    # --- the settings screen
    def settings_actions(self) -> dict[str, Callable[[], None]]:
        """What the action rows of the settings run, those possible now; an app adds its own. They run with the settings on
        screen, so they call methods and not `run_action`, which would hand the id to that layer."""
        return {"app.look": lambda: self.layers.append(self._look_menu()),
                "app.size": lambda: self.layers.append(self._size_menu()),
                "app.keymap": lambda: self.run_shell_action("app.keymap"),
                "trackball.test": lambda: self.layers.append(trackball_test_layer(self.ball)),
                **self.vault_setting_actions()}

    def _settings_action(self, action: str) -> None:
        run = self.settings_actions().get(action)
        if run:
            run()

    def _settings_layer(self) -> SettingsLayer:
        return SettingsLayer(self.settings_store, self._settings_action, can_run=lambda a: a in self.settings_actions(),
                             own=self.settings_groups, own_title=tr_var(self.settings_title) if self.settings_title else "",
                             hidden=lambda group: group == "vault" and not self.vault_manageable())

    def menu_tail(self) -> list[MenuItem]:
        """The entry every Actions menu ends with: the settings, which hold the look and the shortcuts too."""
        if self.settings_store is None:
            return [MenuItem(tr("Appearance…"), run=lambda: self.run_action("app.look")),
                    MenuItem(tr("Customize shortcuts…"), run=lambda: self.run_action("app.keymap"))]
        return [*self.vault_menu_items(), MenuItem(tr("Settings…"), run=lambda: self.run_action("app.settings"))]

    # --- the turned view
    def view_turn(self) -> str:
        """The side a layer asks the whole window to be turned to (its `turn`), menus above it included."""
        return next((side for layer in reversed(self.layers) if (side := getattr(layer, "turn", ""))), "")

    def render(self) -> None:
        """Draw a frame, turned if a layer asks for it. What the loop calls; `draw` composes on whatever `screen` is."""
        if self.settings_store is not None:
            self.skin.menu_side = self.settings_store.get("general.menu_side")
        side = "" if self.door else self.view_turn()
        if side != self._turned:
            self._turned = side
            self._apply_appearance()
        if self.ball is not None:
            self.ball.turn = side
        if not side:
            self._canvas = None
            if self.door:
                self.draw_door()
                return
            self.draw()
            return
        screen = self.screen
        size = screen.get_size()[::-1]
        if self._canvas is None or self._canvas.get_size() != size:
            self._canvas = pygame.Surface(size, 0, screen)
        self.screen = self._canvas
        try:
            self.draw()
        finally:
            self.screen = screen
        screen.blit(pygame.transform.rotate(self._canvas, ANGLES[side]), (0, 0))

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

    # --- window events -> actions
    def handle_event(self, ev: pygame.event.Event) -> None:
        if ev.type == pygame.QUIT:
            self.on_quit_request("window closed (pygame.QUIT: Alt+F4, or the display went away)")
        elif ev.type in (pygame.VIDEORESIZE, pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED):
            self._apply_appearance()
        elif ev.type == pygame.TEXTINPUT:
            self.on_text(ev.text)
        elif ev.type == pygame.WINDOWFOCUSGAINED:
            self.on_focus_gained()
        elif ev.type == pygame.MOUSEWHEEL:
            self.on_wheel(ev)
        elif ev.type in (pygame.KEYDOWN, pygame.KEYUP):
            self._key_event(ev)

    def on_focus_gained(self) -> None:
        """The window came back to the front (another program was in front): an app may look at what changed meanwhile."""

    def on_quit_request(self, reason: str = "") -> None:
        """The app was asked to end: the window closed (Alt+F4, or the display went away) or `app.quit`. `reason` is for the log."""
        self.running = False

    def on_wheel(self, ev: pygame.event.Event) -> None:
        """A wheel, or the trackball's firmware scroll mode (Fn + ball), is a chord like any other."""
        chord = wheel_chord(ev)
        if chord:
            self.on_chord(chord)

    def _key_event(self, ev: pygame.event.Event) -> None:
        mod = lone_modifier(ev)
        if mod and self.layers.wants_raw_keys():   # a modifier alone counts only when released without another key (Ctrl+C stays possible)
            if ev.type == pygame.KEYDOWN:
                self._pending_mod = mod
            elif self._pending_mod == mod:
                self._pending_mod = None
                self.on_chord(mod)
            return
        if ev.type == pygame.KEYDOWN:
            if self.ball is not None:
                self.ball.note_key()
            self._pending_mod = None
            chord = chord_from_event(ev)
            if chord:
                self._own_text = ""
                had_text = self.layers.accepts_text()
                self.on_chord(chord)
                if not had_text and self.layers.accepts_text():
                    self._own_text = getattr(ev, "unicode", "")

    def on_chord(self, chord: str) -> None:
        self.dirty = True
        self.vault_activity()
        if self.door:
            self.door_chord(chord)
            return
        chord = turned_chord(chord, self.view_turn())
        if self.layers.wants_raw_keys():
            self.layers.raw_chord(chord)
            self._reap_layers()
            return
        action = self.keymap.resolve(self.context, chord)
        if action:
            self.run_action(action)

    def _reap_layers(self) -> None:
        """Remove the layers that ended themselves; an app that must adopt what they leave behind overrides this."""
        self.layers.reap()

    def on_text(self, text: str) -> None:
        """Typed characters (Pygame TEXTINPUT) go to the layer that edits text, if any."""
        own, self._own_text = self._own_text, ""
        if own and text == own:
            return                                   # SDL sends the key's character after the key: it opened the layer, it is not typed in it
        if self.door is None and self.layers.accepts_text():
            self.vault_activity()
            self.layers.type_text(text)
            self.dirty = True

    @property
    def ball(self):
        """The trackball reader, when the app has one."""
        return self._ball

    @ball.setter
    def ball(self, ball) -> None:
        self._ball = ball
        if ball is not None:
            ball.sink = self._layer_follows_ball

    def _layer_follows_ball(self, moves, held) -> bool:
        """A layer with `ball_motion(dx, dy, t)` (a strip, a zoomed page) takes the movements instead of the steps: it follows the
        ball continuously. True when it did."""
        top = self.layers.top if self.layers else None
        follow = getattr(top, "ball_motion", None)
        if self.door is not None or follow is None or getattr(top, "wants_raw_keys", False):
            return False
        for t, dx, dy in moves:
            got = self.ball.motion(dx, dy, t, held)
            if got is not None:
                self.vault_activity()
                follow(got[0], got[1], t)
                self.dirty = True
        return True

    def on_ball(self, steps) -> None:
        """Trackball steps become actions through the keymap (so they are remappable and depend on the context)."""
        if steps:
            self.vault_activity()
        if self.door is None and route_ball_steps(steps, self.keymap, self.context, self.layers.top, self.run_action):
            self.dirty = True

    def _menu_button(self) -> None:
        """The app's own menu only on its main screen. A screen above it offers the actions it declares (`menu_sections`,
        those possible now) and nothing otherwise; over a menu the button closes it (the Actions menu whole, others like Esc)."""
        top = self.layers.top
        if top is None:
            self._toggle_actions_menu()
        elif isinstance(top, MenuLayer):
            if top.key.split(".")[0] == "actions":
                self.layers.pop()
            else:
                self.run_action("nav.cancel")
        else:
            declared = getattr(top, "menu_sections", None)
            sections = [(title, have) for title, ids in (declared() if declared else ())
                        if (have := [a for a in ids if a in self.keymap.actions])]
            if sections:
                self.layers.append(self._layer_menu(sections))

    def _layer_menu(self, sections: list[tuple[str, list[str]]]) -> MenuLayer:
        """The Actions menu of a layer that lists its own (title, action ids), with the entries every menu ends with."""
        return actions_menu(sections, self.keymap, self.run_action, self.layers.append, self.menu_tail())

    # --- the actions every app has
    def run_shell_action(self, action: str) -> bool:
        """Run an `app.*` action (quit, help, menu, look, settings, shortcuts, theme, size). True when `action` was one of them."""
        top = self.layers.top
        if action == "app.quit":
            self.on_quit_request("app.quit action (Ctrl+Q)")
        elif action == "app.help":
            if isinstance(top, HelpLayer):
                self.layers.pop()
            else:
                self.layers.append(HelpLayer(self.keymap, self.context,
                                             (*getattr(top, "unavailable_actions", ()), *self.vault_hidden_actions())))
        elif action == "app.menu":
            self._menu_button()
        elif action == "app.look":
            if not (isinstance(top, MenuLayer) and top.key == "look"):
                self.layers.append(self._look_menu())
        elif action == "app.settings" and self.settings_store is not None:
            if isinstance(top, SettingsLayer):
                self.layers.pop()
            else:
                self.layers.append(self._settings_layer())
        elif action == "app.keymap":
            if not isinstance(top, KeymapLayer):
                self.layers.append(KeymapLayer(KeymapEditor(self.keymap, self._save_keymap, self.vault_hidden_actions())))
        elif action == "vault.toggle":
            self.toggle_vault()
        elif action == "app.theme":
            self._set_look(self.skin.key, next_variant(self.skin))
        elif action in ("app.scale_up", "app.scale_down"):
            self.scale_ui(action)
        else:
            return False
        return True
