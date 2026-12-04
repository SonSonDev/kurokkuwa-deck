"""The smallest real Kurokkuwa app: a counter. Everything it needs comes from the toolbox's shared names (`kurokkuwa_*.shared`).

It gets for free what every app has: the window, skins and variants, interface size, the shortcut editor, the help screen,
the actions menu, the notice line, the log file, a gamepad-ready keymap. What is left to write is what the app is about:
its actions, what they do, and how its screen looks. Copy this folder to start a new app.

    PYTHONPATH=src:examples python3 -m hello
"""
from __future__ import annotations

from pathlib import Path

import pygame

from kurokkuwa_core.shared import (
    Action,
    action as _a,
    app_config_dir,
    COMMON_ACTIONS,
    COMMON_CONTEXTS,
    Context,
    format_chord,
    Keymap,
    load_appearance,
    load_keymap,
    shared_config_dir,
)
from kurokkuwa_ui.shared import AppShell, detect_ppi, FooterView, HeaderView, LayerStack, MenuItem, MenuLayer, Painter, skins

APP_NAME = "kurokkuwa-hello"

# The context says which shortcuts apply; ours sits under "list", so the arrows, Enter and Escape behave as everywhere.
CONTEXTS: dict[str, Context] = {**COMMON_CONTEXTS, "hello": Context("list", "Counter")}
ACTIONS: tuple[Action, ...] = (
    *COMMON_ACTIONS,
    _a("hello.count", "Count one more", "hello", "enter", "space"),
    _a("hello.reset", "Start again", "hello", "backspace"),
)


class App(AppShell):
    def __init__(self, screen: pygame.Surface, *, cfg_dir: Path | None = None, shared_dir: Path | None = None,
                 ppi: float | None = None, use_default_keys: bool = False):
        # What the shell asks of an app (see the docstring of kurokkuwa_ui.shell):
        self.screen = screen
        self.cfg_dir = cfg_dir or app_config_dir(APP_NAME)
        self.shared_dir = shared_dir or shared_config_dir()
        self.ppi = ppi if ppi else detect_ppi()
        self.appearance = load_appearance(self.shared_dir / "appearance.json")
        self.keymap_path = self.cfg_dir / "keymap.json"
        self.use_default_keys = use_default_keys
        self.keymap = Keymap(ACTIONS, CONTEXTS) if use_default_keys else load_keymap(ACTIONS, CONTEXTS, self.keymap_path)
        self.layers = LayerStack()
        # What this app is about:
        self.count = 0
        for problem in (*self.appearance.problems, *self.keymap.problems, *skins.CUSTOM_PROBLEMS):
            self.toast(problem)
        self._apply_appearance()

    @property
    def context(self) -> str:
        return self.layers.context("hello")

    def run_action(self, action: str) -> None:
        self.dirty = True
        if self.run_shell_action(action):          # quit, help, menu, appearance, shortcuts, size…
            return
        if self.layers:                            # a menu or a dialog is open: it gets the action
            self.layers.dispatch(action)
        elif action == "hello.count":
            self.count += 1
            self.toast(f"Counted {self.count}")
        elif action == "hello.reset":
            self.count = 0
            self.toast("Back to zero")

    def _toggle_actions_menu(self) -> None:
        if isinstance(self.layers.top, MenuLayer):
            self.layers.pop()
            return
        items = [MenuItem(a.label, "".join(format_chord(k) for k in self.keymap.keys_for(a.id)[:1]),
                          run=lambda i=a.id: self.run_action(i)) for a in ACTIONS if a.id.startswith("hello.")]
        items += [MenuItem("Appearance…", run=lambda: self.run_action("app.look")),
                  MenuItem("Customize shortcuts…", run=lambda: self.run_action("app.keymap"))]
        self.layers.append(MenuLayer("Actions", items))

    def draw(self) -> None:
        p = Painter(self.screen, self.skin, self.metrics)
        skin, m = self.skin, self.metrics
        lay = skin.layout(m, col_heads=False)
        skin.paint_background(p)
        skin.paint_header(p, pygame.Rect(0, 0, m.width, lay.header_h), HeaderView("Hello", "", ("Counter",), f"{self.count} so far"))
        skin.paint_message(p, lay.body, str(self.count), "Enter counts, Backspace starts again")
        keys = self.keymap.keys_for("app.help")
        skin.paint_footer(p, pygame.Rect(0, m.height - lay.footer_h, m.width, lay.footer_h),
                          FooterView(format_chord(keys[0]) if keys else "–", "shortcuts", "", self.current_toast()))
        for layer in self.layers:
            layer.draw(p)
        skin.paint_foreground(p)
        self.dirty = False

    def run(self) -> None:
        clock = pygame.time.Clock()
        pygame.key.set_repeat(350, 45)
        while self.running:
            for ev in pygame.event.get():
                self.handle_event(ev)
            if self._toast:                        # let the notice expire on screen
                self.dirty = True
            if self.dirty:
                self.draw()
                pygame.display.flip()
            clock.tick(30)
