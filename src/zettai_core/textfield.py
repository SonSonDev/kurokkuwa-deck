"""Single-line text editing state: cursor, selection, word moves. Pure; the UI feeds it keys (chords) and typed text."""
from __future__ import annotations

_WORD = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


class TextField:
    def __init__(self, value: str = "", max_len: int = 255):
        self.max_len = max_len
        self.value = value[:max_len]
        self.cursor = len(self.value)
        self.anchor: int | None = None  # the other end of the selection, None when nothing is selected

    # --- reading
    @property
    def selection(self) -> tuple[int, int] | None:
        if self.anchor is None or self.anchor == self.cursor:
            return None
        return (min(self.anchor, self.cursor), max(self.anchor, self.cursor))

    # --- setting
    def set(self, value: str, *, select: str = "end") -> None:
        """Replace the content. `select`: "end" (cursor at the end), "all", or "stem" (everything before the last
        extension, like a file manager's rename: "photo|.jpg" is the part that is selected)."""
        self.value = value[:self.max_len]
        self.cursor, self.anchor = len(self.value), None
        if select == "all" and self.value:
            self.anchor, self.cursor = 0, len(self.value)
        elif select == "stem":
            dot = self.value.rfind(".")
            if dot > 0:
                self.anchor, self.cursor = 0, dot
            elif self.value:
                self.anchor, self.cursor = 0, len(self.value)

    # --- editing
    def insert(self, text: str) -> None:
        text = "".join(c for c in text if c.isprintable())
        if not text:
            return
        self._delete_selection()
        room = self.max_len - len(self.value)
        text = text[:max(0, room)]
        self.value = self.value[:self.cursor] + text + self.value[self.cursor:]
        self.cursor += len(text)

    def _delete_selection(self) -> bool:
        sel = self.selection
        if sel:
            self.value = self.value[:sel[0]] + self.value[sel[1]:]
            self.cursor, self.anchor = sel[0], None
            return True
        self.anchor = None
        return False

    def backspace(self, word: bool = False) -> None:
        if self._delete_selection():
            return
        start = self._word_left(self.cursor) if word else max(0, self.cursor - 1)
        self.value = self.value[:start] + self.value[self.cursor:]
        self.cursor = start

    def delete(self, word: bool = False) -> None:
        if self._delete_selection():
            return
        end = self._word_right(self.cursor) if word else min(len(self.value), self.cursor + 1)
        self.value = self.value[:self.cursor] + self.value[end:]

    # --- moving
    def _word_left(self, i: int) -> int:
        while i > 0 and self.value[i - 1] not in _WORD:
            i -= 1
        while i > 0 and self.value[i - 1] in _WORD:
            i -= 1
        return i

    def _word_right(self, i: int) -> int:
        n = len(self.value)
        while i < n and self.value[i] not in _WORD:
            i += 1
        while i < n and self.value[i] in _WORD:
            i += 1
        return i

    def _go(self, pos: int, extend: bool) -> None:
        if extend:
            if self.anchor is None:
                self.anchor = self.cursor
        else:
            sel = self.selection
            if sel and pos in (self.cursor - 1, self.cursor + 1) and pos != self.cursor:  # arrows collapse a selection to its edge
                pos = sel[0] if pos < self.cursor else sel[1]
            self.anchor = None
        self.cursor = max(0, min(len(self.value), pos))

    def select_all(self) -> None:
        self.anchor, self.cursor = (0, len(self.value)) if self.value else (None, 0)

    def handle_chord(self, chord: str) -> bool:
        """Editing keys. True if the chord was an editing key (printable text arrives through `insert`)."""
        extend = chord.startswith("shift+")
        base = chord[6:] if extend else chord
        ctrl = base.startswith("ctrl+")
        key = base[5:] if ctrl else base
        if key == "left":
            self._go(self._word_left(self.cursor) if ctrl else self.cursor - 1, extend)
        elif key == "right":
            self._go(self._word_right(self.cursor) if ctrl else self.cursor + 1, extend)
        elif key == "home":
            self._go(0, extend)
        elif key == "end":
            self._go(len(self.value), extend)
        elif key == "backspace":
            self.backspace(word=ctrl)
        elif key == "delete":
            self.delete(word=ctrl)
        elif ctrl and key == "a" and not extend:
            self.select_all()
        else:
            return False
        return True
