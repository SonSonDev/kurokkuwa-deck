"""The prompt of the vault: a code is a sequence of chords, so gamepad arrows and a typed phrase are the same thing.
Keys are read raw (like the shortcut editor while capturing): Enter validates, Backspace erases, Esc gives up. What is
typed never shows and is never logged."""
from __future__ import annotations

import math
from collections.abc import Callable

import pygame

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_core.keymap import MODIFIERS
from kurokkuwa_core.log import get as get_logger
from kurokkuwa_core.vault import MAX_LENGTH, MIN_LENGTH, Vault

from .layers import _dialog_frame
from .painter import Painter

log = get_logger(__name__)


class CodeLayer:
    context = "dialog"
    wants_raw_keys = True

    def __init__(self, title: str, vault: Vault, close_keys: tuple[str, ...]):
        self.title, self.vault, self.close_keys = title, vault, tuple(close_keys)
        self.chords: list[str] = []
        self.message = ""
        self.closed = False
        self.after_close: Callable[[], None] | None = None
        self.prompt = ""
        self._enter: Callable[[list[str]], None] = lambda chords: None

    @classmethod
    def ask(cls, vault: Vault, idle: Callable[[], float | None], opened: Callable[[], None], close_keys: tuple[str, ...]) -> "CodeLayer":
        layer = cls(tr("Vault"), vault, close_keys)
        layer.prompt = tr("Enter the code")

        def enter(chords: list[str]) -> None:
            if vault.unlock(chords, idle()):
                layer.closed = True
                opened()
            else:
                layer.message = tr("Wrong code")
        layer._enter = enter
        return layer

    @classmethod
    def choose(cls, vault: Vault, done: Callable[[], None], close_keys: tuple[str, ...]) -> "CodeLayer":
        """Ask for a new code twice."""
        layer = cls(tr("New code"), vault, close_keys)
        first: list[str] = []

        def start(message: str = "") -> None:
            first.clear()
            layer.prompt, layer.message = tr("Arrows, buttons or letters: {n} at least", n=MIN_LENGTH), message

        def enter(chords: list[str]) -> None:
            if not first:
                if len(chords) < MIN_LENGTH:
                    layer.message = tr("Too short")
                    return
                first.extend(chords)
                layer.prompt, layer.message = tr("Enter it again"), ""
            elif chords != first:
                start(tr("The two codes differ"))
            else:
                try:
                    vault.set_code(chords)
                except (OSError, PermissionError) as exc:
                    log.warning("could not set the code: %s", exc)
                    start(tr("The code could not be saved"))
                    return
                layer.closed = True
                done()
        start()
        layer._enter = enter
        return layer

    @property
    def live(self) -> bool:
        return self.vault.wait_left() > 0          # the countdown is redrawn

    def raw_chord(self, chord: str) -> None:
        if chord == "escape" or chord in self.close_keys:
            self.closed = True
        elif chord == "backspace":
            del self.chords[-1:]
        elif chord == "enter":
            if self.chords and not self.vault.wait_left():
                typed, self.chords = self.chords, []
                self._enter(typed)
        elif chord not in MODIFIERS and len(self.chords) < MAX_LENGTH:
            self.chords.append(chord)
            self.message = ""

    def handle(self, action: str) -> str | None:  # raw layer: actions (the trackball) change nothing
        return None

    def status(self) -> str:
        """The line under the dots: the wait, else the last problem, else the keys."""
        wait = math.ceil(self.vault.wait_left())
        if wait:
            return trn("Wrong code: wait {n} second", "Wrong code: wait {n} seconds", wait)
        return self.message or tr("Enter confirms, Backspace erases, Esc cancels")

    def draw(self, p: Painter) -> None:
        content, row_h = _dialog_frame(p, self.title, 3)
        p.skin.paint_banner(p, pygame.Rect(content.x, content.y, content.w, row_h), self.prompt, False)
        p.skin.paint_secret(p, pygame.Rect(content.x, content.y + row_h, content.w, row_h), len(self.chords))
        p.skin.paint_banner(p, pygame.Rect(content.x, content.y + 2 * row_h, content.w, row_h), self.status(),
                            bool(self.message or self.vault.wait_left()))


class DoorLayer(CodeLayer):
    """What a locked application shows instead of itself. At the start, Esc gives up and the app ends; when the vault closes
    under a running app, the way out is the app's quit key, so that Esc pressed once too often loses nothing."""

    starting = False
    refused = False
    quit_key = ""

    @classmethod
    def guard(cls, vault: Vault, idle: Callable[[], float | None], *, starting: bool, quit_key: str) -> "DoorLayer":
        door = cls.ask(vault, idle, lambda: None, ())
        door.title, door.starting, door.quit_key = tr("Locked"), starting, quit_key
        return door

    def raw_chord(self, chord: str) -> None:
        if chord != "escape":
            super().raw_chord(chord)
        elif self.chords:
            self.chords.clear()
        elif self.starting:
            self.refused = self.closed = True

    def status(self) -> str:
        if self.vault.damaged:
            return tr("The vault file is damaged: delete {path} from a terminal", path=self.vault.config)
        if self.vault.wait_left() or self.message:
            return super().status()
        if self.starting:
            return tr("Enter confirms, Backspace erases, Esc cancels")
        return tr("Enter confirms, Backspace erases, {key} quits", key=self.quit_key)
