"""A line to type in, a strip of chips and a list that follows the typing: the way to add or find a tag among many.

The layer only handles keys and drawing; what the rows are, what the chips mean and what Enter does belong to a *model* (see
`TypeAheadModel`), so a screen decides, and the layer stays the same for every use. Keys arrive raw (a text field edits):
Up and Down move in the list, Left and Right change the chip, Tab completes, Enter picks the row under the cursor, Esc closes."""
from __future__ import annotations

from typing import Protocol

import pygame

from kurokkuwa_core.textfield import TextField

from .layers import _layer_frame
from .painter import Painter
from .metrics import scroll_to
from .views import ChipsView, MenuRow

PAGE = 8


class TypeAheadModel(Protocol):
    def rows(self, text: str) -> list[MenuRow]:
        """The rows to show for the text typed (and the chip in view)."""

    def chips(self) -> ChipsView | None: ...

    def step(self, delta: int) -> None:
        """Left (-1) or Right (+1): another chip."""

    def edited(self, text: str) -> None:
        """The text changed (a namespace written before a colon may set the chip)."""

    def pick(self, index: int, text: str) -> str | None:
        """Enter on row `index`. None: done, the layer closes. "": done, the layer stays open (a list with boxes). Any other
        text is an error shown under the list; the layer stays."""

    def complete(self, text: str) -> str: ...

    # Optional: `chord(chord, index, text) -> bool`, a key of the model's own (True: taken, the rows are read again).
    # Optional: `validate(text)`, what Ctrl+Enter (Start) does from any row; same answer as `pick`.

    def note(self, text: str) -> str:
        """The line under the list (a count, how to go on)."""


class TypeAheadLayer:
    context = "dialog"
    wants_raw_keys = True
    accepts_text = True
    live = False

    def __init__(self, title: str, prompt: str, model: TypeAheadModel, value: str = "", max_len: int = 60):
        self.title, self.prompt, self.model = title, prompt, model
        self.field = TextField(max_len=max_len)
        self.field.set(value, select="end")
        self.cursor = self.top = self.visible = 0
        self.error = ""
        self.closed = False
        self.after_close = None
        self._rows: list[MenuRow] = []
        self._refresh()

    def _refresh(self) -> None:
        self._rows = self.model.rows(self.field.value)
        self.cursor = min(self.cursor, max(0, len(self._rows) - 1))

    def set_text(self, value: str) -> None:
        """Replace what is typed (the model cleared the line after taking it)."""
        self.field.set(value, select="end")
        self._edited()

    def refresh(self) -> None:
        """The model's rows changed by themselves (an answer came in): read them again, the cursor stays."""
        self._refresh()

    # --- input
    def _edited(self) -> None:
        self.error, self.cursor = "", 0
        self.model.edited(self.field.value)
        self._refresh()

    def type_text(self, text: str) -> None:
        self.field.insert(text)
        self._edited()

    def raw_chord(self, chord: str) -> None:
        last = max(0, len(self._rows) - 1)
        if chord == "escape":
            self.closed = True
        elif chord in ("up", "down", "pageup", "pagedown"):
            step = {"up": -1, "down": 1, "pageup": -PAGE, "pagedown": PAGE}[chord]
            self.cursor = min(max(self.cursor + step, 0), last)
        elif chord in ("left", "right"):
            self.model.step(1 if chord == "right" else -1)
            self.cursor = 0
            self._refresh()
        elif chord == "tab":
            self.field.set(self.model.complete(self.field.value), select="end")
            self._edited()
        elif chord in ("ctrl+enter", "pause"):
            check = getattr(self.model, "validate", None)      # a model with a multiple choice: the key that finishes it from any row
            if check is not None:
                problem = check(self.field.value)
                self.error = problem or ""
                self.closed = problem is None
                self._refresh()
        elif getattr(self.model, "chord", None) is not None and self.model.chord(chord, self.cursor, self.field.value):
            self._refresh()                                    # a key of the model's own (it changed what the rows show)
        elif chord == "enter":
            if self._rows:
                problem = self.model.pick(self.cursor, self.field.value)
                self.error = problem or ""
                self.closed = problem is None
                self._refresh()
        elif self.field.handle_chord(chord):
            self._edited()

    def handle(self, action: str) -> str | None:       # raw layer: actions never reach it
        return None

    # --- drawing
    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        content, row_h, _ = _layer_frame(p, self.title)
        skin.paint_banner(p, pygame.Rect(content.x, content.y, content.w, row_h), self.prompt, False)
        box = pygame.Rect(content.x, content.y + row_h, content.w, round(row_h * 1.25))
        skin.paint_text_field(p, box, self.field.value, self.field.cursor, self.field.selection, bool(self.error))
        y = box.bottom
        chips = self.model.chips()
        if chips is not None:
            skin.paint_chips(p, pygame.Rect(content.x, y, content.w, row_h), chips)
            y += row_h
        note = self.error or self.model.note(self.field.value)
        area = pygame.Rect(content.x, y, content.w, max(row_h, content.bottom - y - row_h))
        self.visible = max(1, area.h // row_h)
        self.top = scroll_to(self.top, self.cursor, self.visible, len(self._rows))
        for i in range(self.visible):
            idx = self.top + i
            if idx >= len(self._rows):
                break
            row = self._rows[idx]
            skin.paint_menu_row(p, pygame.Rect(area.x, area.y + i * row_h, area.w, row_h),
                                MenuRow(row.label, row.hint, row.checked, idx == self.cursor, row.mark, row.excluded, row.dim))
        skin.paint_scrollbar(p, area, self.top, self.visible, len(self._rows))
        if self.error:
            p.text(note, "small", skin.palette.danger, (content.x + m.px(skin.margin_u), content.bottom - row_h // 2),
                   anchor="midleft", max_w=content.w)
        else:
            skin.paint_banner(p, pygame.Rect(content.x, content.bottom - row_h, content.w, row_h), note, False)
