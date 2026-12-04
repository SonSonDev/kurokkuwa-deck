"""Small modal dialogs built on the toolkit: a text input, a choice (confirmation) dialog."""
from __future__ import annotations

from collections.abc import Callable

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.textfield import TextField

from .layers import CLOSE, ActionListLayer, _dialog_frame
from .painter import Painter
from .views import MenuRow


class TextInputLayer:
    """Ask for one line of text. Keys arrive raw (a text field edits, it does not trigger shortcuts); typed characters
    arrive through `type_text` (Pygame's TEXTINPUT event, so dead keys and accents work like in any other program).

    `submit(value)` returns an error text to keep the dialog open (the name is taken…) or None when it worked.
    `validate(value)` is called while typing: an error text disables Enter and is shown under the field."""

    context = "dialog"
    wants_raw_keys = True
    accepts_text = True
    live = False

    def __init__(self, title: str, prompt: str, value: str, submit: Callable[[str], str | None],
                 validate: Callable[[str], str] = lambda v: "", select: str = "stem", max_len: int = 255,
                 paste: Callable[[], str] | None = None, complete: Callable[[str], str] | None = None,
                 on_change: Callable[[str], None] | None = None, on_cancel: Callable[[], None] | None = None,
                 hint: str = "", option_label: str = "", options: tuple[str, ...] = (), option: int = 0):
        """`options` adds a row under the field, one choice among them (`self.option`), changed with Up/Down or Tab.
        `complete(value)` returns the value with Tab pressed; `on_change` sees every edit (live filtering); `on_cancel` runs on Esc."""
        self.title, self.prompt, self.submit, self.validate, self.paste = title, prompt, submit, validate, paste
        self.complete, self.on_change, self.on_cancel, self.hint = complete, on_change, on_cancel, hint
        self.option_label, self.options = option_label, tuple(options)
        self.option = option if 0 <= option < len(self.options) else 0
        self.field = TextField(max_len=max_len)
        self.field.set(value, select=select)
        self.error = validate(self.field.value)
        self.closed = False
        self.after_close: Callable[[], None] | None = None

    # --- input
    def _edited(self) -> None:
        self.error = self.validate(self.field.value)
        if self.on_change:
            self.on_change(self.field.value)

    def type_text(self, text: str) -> None:
        self.field.insert(text)
        self._edited()

    def raw_chord(self, chord: str) -> None:
        if chord == "escape":
            self.closed = True
            if self.on_cancel:
                self.on_cancel()
        elif self.options and chord in ("up", "down", "tab", "shift+tab"):
            self.option = (self.option + (-1 if chord in ("up", "shift+tab") else 1)) % len(self.options)
        elif chord == "tab" and self.complete:
            self.field.set(self.complete(self.field.value), select="end")
            self._edited()
        elif chord == "enter":
            self.error = self.validate(self.field.value)
            if not self.error:
                problem = self.submit(self.field.value)
                if problem:
                    self.error = problem
                else:
                    self.closed = True
        elif chord == "ctrl+v" and self.paste:
            self.field.insert(self.paste())
            self._edited()
        elif self.field.handle_chord(chord):
            self._edited()

    def handle(self, action: str) -> str | None:  # raw layer: actions never reach it
        return None

    # --- drawing
    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        content, row_h = _dialog_frame(p, self.title, 4 if self.options else 3)
        skin.paint_banner(p, pygame.Rect(content.x, content.y, content.w, row_h), self.prompt, False)
        box = pygame.Rect(content.x, content.y + row_h, content.w, round(row_h * 1.25))
        sel = self.field.selection
        skin.paint_text_field(p, box, self.field.value, self.field.cursor, sel, bool(self.error))
        below = box.bottom
        if self.options:
            choice = f"↑↓  {self.option_label}  ·  {self.options[self.option]}"
            skin.paint_banner(p, pygame.Rect(content.x, below, content.w, row_h), choice, True)
            below += row_h
        if self.error:
            p.text(self.error, "small", skin.palette.danger, (content.x + m.px(skin.margin_u), below + m.px(5)), max_w=content.w)
        else:
            skin.paint_banner(p, pygame.Rect(content.x, below, content.w, row_h),
                              self.hint or tr("Enter confirms, Esc cancels"), False)


def choice_layer(title: str, lines: list[str], options: list[str], on_choice: Callable[[int], None], *, cancel_index: int | None = None,
                 default: int = 0) -> ActionListLayer:
    """A dialog with a few lines of text and a list of options; Enter picks the focused option, Esc picks `cancel_index`
    (or just closes). The focus starts on `default`: put the safe option there."""
    box: dict = {}

    def on_action(action: str, cursor: int) -> str | None:
        if action in ("ui.confirm_dialog", "ui.confirm"):
            on_choice(cursor)
            return CLOSE
        if action == "nav.cancel":
            if cancel_index is not None:
                on_choice(cancel_index)
            return CLOSE
        return None

    layer = ActionListLayer(title, "dialog", lambda: [MenuRow(o) for o in options], on_action, lambda: list(lines), compact=True)
    layer.cursor = default
    return layer
