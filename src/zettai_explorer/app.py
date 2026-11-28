"""The application: window, event loop, and the routing chord → action → screen.

No screen reads keys: this module turns a key press into a chord, asks the Keymap which action the active context maps
it to, and hands the action to the open layer or to the browser.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import pygame

from .actions import ACTIONS
from .browser import HANDLED_ACTIONS, BrowserState, OpenFile, Viewport
from .keymap import Keymap, format_chord, load_keymap
from .keymap_editor import KeymapEditor
from .listing import SortKey, SortSpec
from .settings import Settings, config_dir, load_settings
from .ui.browser_view import draw_browser, viewport_for
from .ui.display import detect_ppi
from .ui.draw import Painter
from .ui.input import chord_from_event
from .ui.metrics import make_metrics
from .ui.overlays import CLOSE, HelpOverlay, KeymapOverlay, MenuItem, MenuOverlay
from .ui.theme import get_theme, next_theme

APP_ID = "zettai-explorer-pi"
TOAST_SECONDS = 3.5
SCALE_STEP = 0.1


class App:
    def __init__(self, screen: pygame.Surface, *, start_dir: str, cfg_dir: Path | None = None, ppi: float | None = None,
                 use_default_keys: bool = False):
        self.screen = screen
        self.cfg_dir = cfg_dir or config_dir()
        self.ppi = ppi if ppi else detect_ppi()
        self.settings = load_settings(self.cfg_dir / "settings.json")
        self.keymap_path = self.cfg_dir / "keymap.json"
        self.keymap = Keymap(ACTIONS) if use_default_keys else load_keymap(ACTIONS, self.keymap_path)
        self.use_default_keys = use_default_keys
        s = self.settings
        self.browser = BrowserState(start_dir, view=s.view, show_hidden=s.show_hidden,
                                    sort=SortSpec(SortKey(s.sort_key), s.sort_reverse, s.dirs_first))
        self.overlays: list = []
        self.running = True
        self.dirty = True
        self._toast, self._toast_until = "", 0.0
        for problem in (*self.settings.problems, *self.keymap.problems):
            self.toast(problem)
        self._rebuild_metrics()

    # --- state helpers
    def _rebuild_metrics(self) -> None:
        w, h = self.screen.get_size()
        self.metrics = make_metrics(w, h, self.ppi, self.settings.ui_scale)
        self.theme = get_theme(self.settings.theme)
        self.dirty = True

    def toast(self, text: str) -> None:
        self._toast, self._toast_until, self.dirty = text, time.monotonic() + TOAST_SECONDS, True

    def _save_settings(self) -> None:
        try:
            self.settings.save(self.cfg_dir / "settings.json")
        except OSError as exc:
            self.toast(f"Could not save the settings: {exc}")

    def _sync_browser_settings(self) -> None:
        b, s = self.browser, self.settings
        now = (b.view, b.show_hidden, b.sort.key.value, b.sort.reverse, b.sort.dirs_first)
        if now != (s.view, s.show_hidden, s.sort_key, s.sort_reverse, s.dirs_first):
            s.view, s.show_hidden, s.sort_key, s.sort_reverse, s.dirs_first = now
            self._save_settings()

    def _save_keymap(self, km: Keymap) -> None:
        if not self.use_default_keys:
            km.save(self.keymap_path)

    @property
    def context(self) -> str:
        return self.overlays[-1].context if self.overlays else "browser"

    def viewport(self) -> Viewport:
        return viewport_for(self.metrics, self.theme, self.browser.view)

    # --- events
    def handle_event(self, ev: pygame.event.Event) -> None:
        if ev.type == pygame.QUIT:
            self.running = False
        elif ev.type in (pygame.VIDEORESIZE, pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED):
            self._rebuild_metrics()
        elif ev.type == pygame.MOUSEWHEEL and ev.y:  # trackball wheel moves the focus
            self.run_action("nav.up" if ev.y > 0 else "nav.down")
        elif ev.type == pygame.KEYDOWN:
            chord = chord_from_event(ev)
            if chord:
                self.on_chord(chord)

    def on_chord(self, chord: str) -> None:
        self.dirty = True
        top = self.overlays[-1] if self.overlays else None
        if top is not None and top.wants_raw_keys:
            top.raw_chord(chord)
            return
        action = self.keymap.resolve(self.context, chord)
        if action:
            self.run_action(action)

    def run_action(self, action: str) -> None:
        self.dirty = True
        top = self.overlays[-1] if self.overlays else None
        if action == "app.quit":
            self.running = False
        elif action == "app.help":
            if isinstance(top, HelpOverlay):
                self.overlays.pop()
            else:
                self.overlays.append(HelpOverlay(self.keymap, self.context))
        elif action == "app.menu":
            self._toggle_actions_menu()
        elif action == "app.keymap":
            if not isinstance(top, KeymapOverlay):
                self.overlays.append(KeymapOverlay(KeymapEditor(self.keymap, self._save_keymap)))
        elif action == "app.theme":
            self.settings.theme = next_theme(self.settings.theme)
            self._rebuild_metrics()
            self._save_settings()
            self.toast(f"Theme: {self.theme.label}")
        elif action in ("app.scale_up", "app.scale_down"):
            step = SCALE_STEP if action == "app.scale_up" else -SCALE_STEP
            self.settings.ui_scale = round(min(2.0, max(0.6, self.settings.ui_scale + step)), 2)
            self._rebuild_metrics()
            self._save_settings()
            self.toast(f"Interface size: {round(self.settings.ui_scale * 100)} %")
        elif top is not None:
            if top.handle(action) == CLOSE:
                self.overlays.remove(top)
                after = getattr(top, "after_close", None)
                if after:
                    after()
        elif action == "browser.sort":
            self.overlays.append(self._sort_menu())
        elif action in HANDLED_ACTIONS:
            effect = self.browser.handle(action, self.viewport())
            if isinstance(effect, OpenFile):
                self.toast(f"Opening “{effect.entry.name}” is not available yet")
            self._sync_browser_settings()
            if self.browser.notice:
                self.toast(self.browser.notice)
                self.browser.notice = ""
        else:
            label = next((a.label for a in ACTIONS if a.id == action), action)
            self.toast(f"{label}: not available yet")

    # --- layers
    def _toggle_actions_menu(self) -> None:
        if self.overlays and isinstance(self.overlays[-1], MenuOverlay):
            self.overlays.pop()
            return
        items = []
        for action in self.keymap.actions.values():
            if action.context == "browser" and (action.id in HANDLED_ACTIONS or action.id == "browser.sort"):
                keys = self.keymap.keys_for(action.id)
                items.append(MenuItem(action.label, format_chord(keys[0]) if keys else "",
                                      run=lambda a=action.id: self.run_action(a)))
        items.append(MenuItem("Customize shortcuts…", run=lambda: self.run_action("app.keymap")))
        items.append(MenuItem("Next theme", run=lambda: self.run_action("app.theme")))
        self.overlays.append(MenuOverlay("Actions", items))

    def _sort_menu(self) -> MenuOverlay:
        b = self.browser
        items = [MenuItem(k.value.capitalize(), checked=b.sort.key is k, run=lambda k=k: self._set_sort(key=k))
                 for k in SortKey]
        items.append(MenuItem("Reverse order", checked=b.sort.reverse, run=lambda: self._set_sort(reverse=not b.sort.reverse)))
        items.append(MenuItem("Folders first", checked=b.sort.dirs_first,
                              run=lambda: self._set_sort(dirs_first=not b.sort.dirs_first)))
        return MenuOverlay("Sort by", items)

    def _set_sort(self, **kw) -> None:
        self.browser.set_sort(**kw)
        self._sync_browser_settings()

    # --- drawing
    def draw(self) -> None:
        if self._toast and time.monotonic() > self._toast_until:
            self._toast = ""
        p = Painter(self.screen, self.theme, self.metrics)
        self.screen.fill(self.theme.bg)
        vp = self.viewport()
        self.browser.follow(vp)
        keys = self.keymap.keys_for("app.help")
        hint = f"{format_chord(keys[0])}  shortcuts" if keys else "no key for the shortcut list: see Actions"
        draw_browser(p, self.browser, vp, shortcut_hint=hint, toast=self._toast)
        for layer in self.overlays:
            layer.draw(p)
        self.dirty = False

    # --- loop
    def run(self) -> None:
        clock = pygame.time.Clock()
        pygame.key.set_repeat(350, 45)
        while self.running:
            for ev in pygame.event.get():
                self.handle_event(ev)
            if self._toast and time.monotonic() > self._toast_until:
                self.dirty = True
            if self.dirty:
                self.draw()
                pygame.display.flip()
            clock.tick(30)


def open_window(size: tuple[int, int] | None) -> pygame.Surface:
    os.environ.setdefault("SDL_VIDEODRIVER", "wayland,x11")
    os.environ.setdefault("SDL_VIDEO_WAYLAND_WMCLASS", APP_ID)
    os.environ.setdefault("SDL_VIDEO_X11_WMCLASS", APP_ID)
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption("Zettai Explorer")
    return pygame.display.set_mode(size or (1280, 720), pygame.RESIZABLE)
