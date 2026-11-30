"""The launcher application: window, event loop and the routing chord → action → layer or home screen.

Port of the previous single-file launcher onto the Zettai toolkit: the look comes from the shared skin (zettai_ui), the
keys from the remappable Keymap (zettai_core), the logic from the pure modules of this package (state, home, pad,
running). Apps started from here keep running in the background; the gamepad mapping follows the window in front.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import time

import pygame

from zettai_core.appearance import Appearance, load_appearance
from zettai_core.formatting import format_day
from zettai_core.i18n import N_, tr, trn, tr_var, use_language
from zettai_core.keymap import Keymap, format_chord, load_keymap
from zettai_core.keymap_editor import KeymapEditor
from zettai_core.status import battery_text
from zettai_ui import skins
from zettai_ui.display import detect_ppi, hide_pointer
from zettai_ui.icons import find_icon
from zettai_core.settings_store import SettingsStore
from zettai_ui.input import chord_from_event, held_modifiers, lone_modifier, wheel_chord
from zettai_ui.homeview import draw_home, home_viewport
from zettai_ui.dialogs import choice_layer
from zettai_ui.layers import CLOSE, HelpLayer, KeymapLayer, MenuItem, MenuLayer
from zettai_ui.settings_layer import SettingsLayer
from zettai_ui.trackball_input import TrackballInput, route_ball_steps, trackball_test_layer
from zettai_ui.metrics import Viewport, make_metrics, scroll_to
from zettai_ui.painter import Painter
from zettai_ui.skin import make_skin, next_variant, skin_class, skin_keys
from zettai_ui.views import AppView, FooterView, HomeHeaderView

from .actions import ACTIONS, CONTEXTS
from .desktop import AppEntry, load_apps, load_conf
from .home import HomeState
from .pad import PadStore, write_map
from .pad_editor import PadEditor
from .paths import Paths
from .running import Running
from .screens import hidden_layer, pad_layer, recents_layer
from .state import BG_OPTIONS, SORTS, load_state
from .windows import Windows
from zettai_core.log import get as get_logger, setup as setup_log
_log = get_logger(__name__)

APP_ID = "launcher-ui"  # Wayland app_id of the launcher window: launcher-home and launcher-kill look for it
TOAST_SECONDS = 15
SCALE_STEP = 0.1
SORT_LABELS = {"az": N_("Alphabetical"), "custom": N_("Custom"), "usage": N_("Most used")}


class LauncherApp:
    def __init__(self, screen: pygame.Surface, paths: Paths | None = None, *, windows: Windows | None = None,
                 popen=subprocess.Popen, ppi: float | None = None, use_default_keys: bool = False,
                 on_progress=None):
        self.screen, self.paths = screen, paths or Paths()
        progress = on_progress or (lambda f, label: None)
        self.ppi = ppi if ppi else detect_ppi()
        self.appearance: Appearance = load_appearance(self.paths.shared / "appearance.json")
        use_language("", self.appearance.language)       # until the settings are read
        self._apply_appearance()
        progress(0.3, "Applications…")
        self.conf = load_conf(self.paths.conf)
        all_apps, default_hidden = load_apps(self.conf, self.paths.app_dirs)
        self.state = load_state(self.paths.state)
        self.home = HomeState(all_apps, default_hidden, self.state)
        progress(0.6, "Interface…")
        self.use_default_keys = use_default_keys
        self.keymap = Keymap(ACTIONS, CONTEXTS) if use_default_keys else load_keymap(ACTIONS, CONTEXTS, self.paths.keymap)
        self.settings_store = SettingsStore(self.paths.shared / "settings.json")
        use_language(self.settings_store.get("general.language"), self.appearance.language)
        self._import_background_limit()
        self.settings_store.subscribe(self._on_setting)
        self.ball = TrackballInput(self.settings_store)  # the device is opened by run(), never by tests
        self.windows = windows or Windows()
        self.running = Running(self.windows, self.paths.registry, APP_ID, popen=popen)
        self.pad_ctx: str | None = None
        self.pad_raw = False
        self.pad_store = PadStore(self.paths.pad, on_change=self._pad_apply)
        self.layers: list = []
        self.running_flag, self.dirty, self.focused = True, True, True
        self.asking_quit = False
        self._toast, self._toast_until, self._toast_app = "", 0.0, ""
        self._pending_mod: str | None = None
        self._last_poll, self._last_minute = 0.0, ""
        for problem in (*self.state.problems, *self.appearance.problems, *self.keymap.problems,
                        *self.pad_store.problems, *self.settings_store.problems, *skins.CUSTOM_PROBLEMS):
            self._set_toast(problem)
        progress(0.9, "Icons…")

    # --- appearance
    def _import_background_limit(self) -> None:
        """The limit used to be only in `launcher-state.json` (still written there, the previous launcher reads it)."""
        store = self.settings_store
        if store.is_default("launcher.background") and self.state.bg_max != int(store.get("launcher.background")):
            store.set("launcher.background", str(self.state.bg_max))
        self.state.bg_max = int(store.get("launcher.background"))

    def _on_setting(self, key: str) -> None:
        if key == "general.language":
            use_language(self.settings_store.get(key), self.appearance.language)
            self.dirty = True
        elif key == "launcher.background":
            self.state.bg_max = int(self.settings_store.get(key))
            self._save_state()
            self.dirty = True

    def _apply_appearance(self) -> None:
        a = self.appearance
        self.skin = make_skin(a.skin, a.variant)
        w, h = self.screen.get_size()
        self.metrics = make_metrics(w, h, self.ppi, a.ui_scale)
        self.dirty = True

    def _set_look(self, skin_key: str, variant: str) -> None:
        self.appearance.skin, self.appearance.variant = skin_key, variant
        self._apply_appearance()
        self._save(lambda: self.appearance.save(self.paths.shared / "appearance.json"), tr("appearance"))
        self._set_toast(f"{self.skin.label} · {self.skin.variant_title()}")

    def _save(self, fn, what: str) -> None:
        try:
            fn()
        except OSError as exc:
            self._set_toast(tr("Could not save the {what}: {error}", what=what, error=exc))

    def _save_state(self) -> None:
        self._save(lambda: self.state.save(self.paths.state), tr("launcher state"))

    def _set_toast(self, text: str, app: str = "") -> None:
        self._toast, self._toast_until, self._toast_app, self.dirty = text, time.monotonic() + TOAST_SECONDS, app, True

    # --- gamepad
    def _set_pad_mode(self, mode: str) -> None:
        try:
            self.paths.pad_mode.write_text(mode)
        except OSError as exc:
            _log.debug("_set_pad_mode: ignored %s", exc)

    def _pad_apply(self) -> None:
        write_map(self.paths.pad_map, self.pad_store.profile_for(self.pad_ctx) if self.pad_ctx else None)

    # --- helpers
    @property
    def context(self) -> str:
        return self.layers[-1].context if self.layers else "home"

    def viewport(self) -> Viewport:
        return home_viewport(self.skin, self.metrics)

    # --- events
    def quit(self, reason: str) -> None:
        """Stop the launcher (the session ends with it); the reason goes to launcher.log to diagnose surprise exits."""
        print(f"launcher quit: {reason}", file=sys.stderr, flush=True)
        _log.info("launcher quit: %s", reason)
        self.running_flag = False

    def ask_quit(self, reason: str) -> None:
        """Leaving the home screen ends the session, so ask first (a setting); a repeated request while asking quits at once."""
        if self.asking_quit or not self.settings_store.get("launcher.confirm_quit"):
            self.quit(reason)
            return
        self.asking_quit = True

        def chosen(index: int) -> None:
            self.asking_quit = False
            if index == 1:
                self.quit(reason)

        self.layers.append(choice_layer(tr("Quit"), [tr("Leave the launcher? The session ends with it.")],
                                        [tr("Stay"), tr("Quit")], chosen, cancel_index=0, default=0))
        self.dirty = True

    def handle_event(self, ev: pygame.event.Event) -> None:
        if ev.type == pygame.QUIT:
            self.ask_quit("window closed by the compositor (pygame.QUIT: Alt+F4, or the display went away)")
        elif ev.type == pygame.WINDOWFOCUSLOST:
            self.focused = False
            if self.pad_ctx == "launcher":   # at once, not at the next poll: the launcher's L/R keys must not reach the app in front
                self.pad_ctx = "default"
                self._pad_apply()
        elif ev.type == pygame.WINDOWFOCUSGAINED:
            self.focused, self.dirty = True, True
            if self.pad_ctx != "launcher":
                self.pad_ctx = "launcher"
                self._pad_apply()
        elif ev.type in (pygame.VIDEORESIZE, pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED):
            self._apply_appearance()
        elif ev.type == pygame.TEXTINPUT:
            self.on_text(ev.text)
        elif ev.type == pygame.MOUSEWHEEL:  # a wheel, or the trackball's firmware scroll mode (Fn + ball)
            chord = wheel_chord(ev)
            if chord:
                self.on_chord(chord)
        elif ev.type in (pygame.KEYDOWN, pygame.KEYUP):
            self._key_event(ev)

    def _key_event(self, ev: pygame.event.Event) -> None:
        top = self.layers[-1] if self.layers else None
        capturing = top is not None and top.wants_raw_keys
        mod = lone_modifier(ev)
        if capturing and mod:  # a modifier alone counts only when released without another key (Ctrl+C stays possible)
            if ev.type == pygame.KEYDOWN:
                self._pending_mod = mod
            elif self._pending_mod == mod:
                self._pending_mod = None
                self.on_chord(mod)
            return
        if ev.type == pygame.KEYDOWN:
            self.ball.note_key()
            self._pending_mod = None
            chord = chord_from_event(ev)
            if chord:
                self.on_chord(chord)

    def on_chord(self, chord: str) -> None:
        self.dirty = True
        top = self.layers[-1] if self.layers else None
        if top is not None and top.wants_raw_keys:
            top.raw_chord(chord)
            self._reap_layers()
            return
        action = self.keymap.resolve(self.context, chord)
        if action:
            self.run_action(action)

    def on_text(self, text: str) -> None:
        """Typed characters (Pygame TEXTINPUT) go to the layer that edits text, if any."""
        top = self.layers[-1] if self.layers else None
        if top is not None and getattr(top, "accepts_text", False):
            top.type_text(text)
            self.dirty = True

    def _reap_layers(self) -> None:
        """Remove layers that closed themselves (a dialog confirmed or cancelled by a raw key) and run their follow-up."""
        for layer in [l for l in self.layers if getattr(l, "closed", False)]:
            self.layers.remove(layer)
            self.dirty = True
            if getattr(layer, "after_close", None):
                layer.after_close()

    def run_action(self, action: str) -> None:
        self.dirty = True
        top = self.layers[-1] if self.layers else None
        if action == "app.quit":
            self.ask_quit("app.quit action (Ctrl+Q)")
        elif action == "app.help":
            if isinstance(top, HelpLayer):
                self.layers.pop()
            else:
                self.layers.append(HelpLayer(self.keymap, self.context))
        elif action == "app.menu":
            if isinstance(top, MenuLayer) and top.key == "settings":
                self.layers.pop()
            else:
                self.layers.append(self._settings_menu())
        elif action == "app.look":
            if not (isinstance(top, MenuLayer) and top.key == "look"):
                self.layers.append(self._look_menu())
        elif action == "app.settings":
            if isinstance(top, SettingsLayer):
                self.layers.pop()
            else:
                self.layers.append(SettingsLayer(self.settings_store, self._settings_action))
        elif action == "app.keymap":
            if not isinstance(top, KeymapLayer):
                self.layers.append(KeymapLayer(KeymapEditor(self.keymap, self._save_keymap)))
        elif action in ("app.theme", "home.theme_next"):
            self._set_look(self.skin.key, next_variant(self.skin))
        elif action == "home.theme_prev":
            names = list(self.skin.variants)
            self._set_look(self.skin.key, names[(names.index(self.skin.variant) - 1) % len(names)])
        elif action in ("app.scale_up", "app.scale_down"):
            step = SCALE_STEP if action == "app.scale_up" else -SCALE_STEP
            self.appearance.ui_scale = round(min(2.0, max(0.6, self.appearance.ui_scale + step)), 2)
            self._apply_appearance()
            self._save(lambda: self.appearance.save(self.paths.shared / "appearance.json"), tr("appearance"))
            self._set_toast(tr("Interface size: {percent} %", percent=round(self.appearance.ui_scale * 100)))
        elif top is not None:
            if top.handle(action) == CLOSE or getattr(top, "closed", False):
                self.layers.remove(top)
                if getattr(top, "after_close", None):
                    top.after_close()
        else:
            self._home_action(action)

    def _save_keymap(self, km: Keymap) -> None:
        if not self.use_default_keys:
            km.save(self.paths.keymap)

    # --- the home screen
    def _home_action(self, action: str) -> None:
        h, vp = self.home, self.viewport()
        if h.moving:
            moves = {"nav.up": -vp.columns, "nav.down": vp.columns, "nav.left": -1, "nav.right": 1}
            if action in moves:
                h.move_icon(moves[action])
                self._save_state()
            elif action in ("home.launch", "nav.cancel", "home.move", "app.menu"):
                h.stop_moving()
            return
        cols = vp.columns
        if action == "nav.up":
            h.move_selection(0, -1, cols)
        elif action == "nav.down":
            h.move_selection(0, 1, cols)
        elif action == "nav.left":
            h.move_selection(-1, 0, cols)
        elif action == "nav.right":
            h.move_selection(1, 0, cols)
        elif action == "nav.page_up":
            h.move_selection(0, -vp.rows, cols)
        elif action == "nav.page_down":
            h.move_selection(0, vp.rows, cols)
        elif action in ("nav.scroll_up", "nav.scroll_down"):
            h.scroll(-1 if action.endswith("up") else 1, vp.rows, cols)
        elif action == "nav.first":
            h.select_first()
        elif action == "nav.last":
            h.select_last()
        elif action == "home.launch":
            self.activate(h.current)
        elif action == "home.recents":
            self.layers.append(recents_layer(self.running, self._resume))
        elif action == "home.hide":
            self._hide(self._toast_app if time.monotonic() < self._toast_until and self._toast_app else None)
        elif action == "home.move":
            if h.start_moving():
                self._set_toast(tr("Move the icon with the arrows, Enter when done"))
        elif action == "home.pad":
            self.layers.append(self._pad_screen())
        elif action == "home.settings":
            self.layers.append(self._settings_menu())

    def _settings_action(self, action: str) -> None:
        if action == "trackball.test":
            self.layers.append(trackball_test_layer(self.ball))

    def on_ball(self, steps) -> None:
        """Trackball steps become actions through the keymap (so they are remappable and depend on the context)."""
        if route_ball_steps(steps, self.keymap, self.context, self.layers[-1] if self.layers else None, self.run_action):
            self.dirty = True

    def activate(self, app: AppEntry) -> None:
        if app.special == "quit":
            self.ask_quit("Quit entry activated")
        elif app.special == "hidden":
            self.layers.append(hidden_layer(self.home, self.launch))
        else:
            self.launch(app)

    def launch(self, app: AppEntry) -> None:
        """Resume the app if it is in the background, else start it."""
        e = self.running.find(app.name)
        if e and e.visible:
            self.running.resume(e)
        elif e and e.starting:
            return  # already starting: ignore repeated presses instead of opening duplicates
        else:
            self.running.start(app, self.state.bg_max)
        self.state.record_use(app.name)
        self._save_state()
        if self.state.sort == "usage":
            self.home.refilter(app.name)

    def _resume(self, e) -> None:
        self.running.resume(e)

    def _hide(self, name: str | None) -> None:
        """Hide the app that just failed to open (when its notice is on screen), else the selected one."""
        if name:
            self.home.set_hidden(name, True)
            self._toast_until = 0.0
        else:
            name = self.home.hide_current()
        if name:
            self._save_state()

    # --- layers
    def _settings_menu(self) -> MenuLayer:
        items = [
            MenuItem(tr("Recent apps…"), format_chord(self.keymap.keys_for("home.recents")[0]) if self.keymap.keys_for("home.recents") else "",
                     run=lambda: self.run_action("home.recents")),
            MenuItem(tr("Sort…"), tr_var(SORT_LABELS[self.state.sort]), run=lambda: self.layers.append(self._sort_menu())),
            MenuItem(tr("Settings…"), run=lambda: self.run_action("app.settings")),
            MenuItem(tr("Appearance…"), run=lambda: self.run_action("app.look")),
            MenuItem(tr("Background apps…"), tr("max {n}", n=self.state.bg_max), run=lambda: self.layers.append(self._bg_menu())),
            MenuItem(tr("Gamepad…"), run=lambda: self.run_action("home.pad")),
            MenuItem(tr("Move the selected icon"), run=lambda: self.run_action("home.move")),
            MenuItem(tr("Hide the selected icon"), run=lambda: self.run_action("home.hide")),
            MenuItem(tr("Reset the order"), run=self._reset_order),
            MenuItem(tr("Customize shortcuts…"), run=lambda: self.run_action("app.keymap")),
        ]
        return MenuLayer(tr("Settings"), items, key="settings")

    def _sort_menu(self) -> MenuLayer:
        items = [MenuItem(tr_var(SORT_LABELS[s]), checked=self.state.sort == s, run=lambda s=s: self._set_sort(s)) for s in SORTS]
        return MenuLayer(tr("Sort by"), items, cursor=SORTS.index(self.state.sort))

    def _set_sort(self, sort: str) -> None:
        self.home.set_sort(sort)
        self._save_state()

    def _bg_menu(self) -> MenuLayer:
        items = [MenuItem(trn("{n} app", "{n} apps", n), checked=self.state.bg_max == n, run=lambda n=n: self._set_bg(n)) for n in BG_OPTIONS]
        return MenuLayer(tr("Background apps"), items, cursor=BG_OPTIONS.index(self.state.bg_max))

    def _set_bg(self, n: int) -> None:
        self.settings_store.set("launcher.background", str(n))  # the listener updates and saves the state

    def _reset_order(self) -> None:
        self.home.reset_order()
        self._save_state()

    def _look_menu(self) -> MenuLayer:
        items, current = [], 0
        for key in skin_keys():
            cls = skin_class(key)
            for variant in cls.variants:
                on = key == self.skin.key and variant == self.skin.variant
                current = len(items) if on else current
                items.append(MenuItem(f"{cls.label} · {cls(variant).variant_title()}", checked=on, run=lambda k=key, v=variant: self._set_look(k, v)))
        return MenuLayer(tr("Appearance"), items, cursor=current, key="look")

    def _pad_screen(self):
        scopes = ["launcher", "default"]
        if not self.home.current.special:
            scopes.append("app:" + self.home.current.name)
        return pad_layer(PadEditor(self.pad_store, scopes, "default"))

    # --- background work (every half second)
    def poll(self) -> None:
        self.running.refresh()
        while self.running.failed:
            name = self.running.failed.pop()
            self._set_toast(tr("“{name}” did not open     H  hides it", name=name), app=name)
        active = None  # the background app whose window is in front (if the launcher is not)
        if not self.focused:
            active = next((e for e in self.running.entries if e.visible and self.windows.is_active(self.running.match_args(e))), None)
        raw_now = bool(active and active.name in self.conf.raw)  # emulators: free the gamepad buttons
        if raw_now != self.pad_raw:
            self.pad_raw = raw_now
            self._set_pad_mode("raw" if raw_now else "keys")
        ctx = "launcher" if self.focused else ("app:" + active.name if active else "default")
        if ctx != self.pad_ctx:  # the buttons follow the window in front
            self.pad_ctx = ctx
            self._pad_apply()

    def go_home(self) -> None:
        """Signal from launcher-home: back to the grid."""
        self.layers.clear()
        self.home.stop_moving()
        self.dirty = True

    # --- drawing
    def draw(self) -> None:
        if self._toast and time.monotonic() > self._toast_until:
            self._toast = ""
        p = Painter(self.screen, self.skin, self.metrics)
        vp, h = self.viewport(), self.home
        total_rows = -(-len(h.apps) // vp.columns)
        h.top = scroll_to(h.top, h.selected // vp.columns, vp.rows, total_rows)
        first = h.top * vp.columns
        names = {e.name for e in self.running.entries if e.visible}
        starting = {e.name for e in self.running.entries if e.starting}
        spin = (time.monotonic() * 300) % 360
        views = [AppView(i, a.name, None if a.special else find_icon(a.icon), a.special,
                         a.name in names, a.name in starting, spin, i == h.selected, h.moving and i == h.selected)
                 for i, a in enumerate(h.apps) if first <= i < first + vp.rows * vp.columns]
        keys = self.keymap.keys_for("app.help")
        battery = battery_text()
        parts = ([tr("{n} running", n=len(self.running.entries))] if self.running.entries else [])
        header = HomeHeaderView(tr("Zettai · Home"), tr("Applications"), time.strftime("%H:%M"), format_day(),
                                "  ·  ".join(parts),
                                tuple(e.name for e in self.running.entries if e.visible))
        draw_home(p, header, views, h.top, len(h.apps),
                  FooterView(format_chord(keys[0]) if keys else "–", tr("shortcuts"), battery or trn("{n} app", "{n} apps", len(h.real_apps)), self._toast))
        for layer in self.layers:
            layer.draw(p)
        self.skin.paint_foreground(p)
        self.dirty = False

    # --- loop
    def run(self, signals: dict | None = None) -> None:
        """Main loop. `signals` is shared with the USR1 handler: `{"home": True}` means launcher-home was pressed."""
        signals = signals if signals is not None else {"home": False}
        clock = pygame.time.Clock()
        pygame.key.set_repeat(350, 45)
        self.ball.start()
        try:
            self._loop(clock, signals)
        finally:
            self.ball.stop()

    def _loop(self, clock: pygame.time.Clock, signals: dict) -> None:
        while self.running_flag:
            for ev in pygame.event.get():
                self.handle_event(ev)
            self.on_ball(self.ball.poll(held_modifiers(), active=self.focused))
            if self.layers and getattr(self.layers[-1], "live", False):
                self.dirty = True
            if signals.get("home"):
                signals["home"] = False
                self.go_home()
            if time.monotonic() - self._last_poll > 0.5:
                self._last_poll = time.monotonic()
                self.poll()
                if any(e.starting for e in self.running.entries):
                    self.dirty = True
            minute = time.strftime("%H:%M")
            if minute != self._last_minute or (self._toast and time.monotonic() > self._toast_until):
                self._last_minute, self.dirty = minute, True
            if not self.focused:
                clock.tick(4)
                continue
            if self.dirty or any(e.starting for e in self.running.entries):
                self.draw()
                pygame.display.flip()
            clock.tick(30)


def open_window() -> pygame.Surface:
    os.environ.setdefault("SDL_VIDEODRIVER", "wayland,x11")
    os.environ.setdefault("SDL_VIDEO_WAYLAND_WMCLASS", APP_ID)
    os.environ.setdefault("SDL_VIDEO_X11_WMCLASS", APP_ID)
    pygame.display.init()
    pygame.font.init()
    hide_pointer()
    pygame.display.set_caption("Launcher")
    return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)


def main(argv: list[str] | None = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="launcher", description="Zettai launcher: home screen of the uConsole")
    ap.add_argument("--default-keys", action="store_true", help="ignore the saved shortcuts for this run (recovery)")
    args = ap.parse_args(argv)
    setup_log("launcher")
    screen = open_window()
    paths, ppi = Paths(), detect_ppi()
    signals = {"home": False}
    signal.signal(signal.SIGUSR1, lambda *_: signals.update(home=True))  # sent by launcher-home
    try:
        paths.mainpid.write_text(str(os.getpid()))
    except OSError as exc:
        _log.debug("main: ignored %s", exc)
    look = load_appearance(paths.shared / "appearance.json")

    def splash(fraction: float, label: str) -> None:
        """Loading screen in the saved look, shown while the app is built."""
        skin, m = make_skin(look.skin, look.variant), make_metrics(*screen.get_size(), ppi, look.ui_scale)
        p = Painter(screen, skin, m)
        skin.paint_background(p)
        skin.paint_progress(p, p.rect, fraction, label)
        pygame.display.flip()
        pygame.event.pump()  # keeps the Wayland window answering the compositor

    try:
        splash(0.1, "Starting…")
        LauncherApp(screen, paths, ppi=ppi, use_default_keys=args.default_keys, on_progress=splash).run(signals)
    finally:
        try:
            paths.pad_mode.write_text("keys")
        except OSError as exc:
            _log.debug("main: ignored %s", exc)
        write_map(paths.pad_map, None)  # gamepad-keys falls back to /etc/gamepad-keys.conf
        for f in (paths.mainpid, paths.registry):
            try:
                os.remove(f)
            except OSError as exc:
                _log.debug("main: ignored %s", exc)
        pygame.quit()
    return 0
