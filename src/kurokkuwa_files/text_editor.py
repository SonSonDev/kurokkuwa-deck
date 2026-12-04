"""A small text editor for small files: keys arrive raw (so typing never triggers shortcuts), characters arrive as text.
Ctrl+S saves atomically, Ctrl+Z undoes, Esc closes (asking when there are unsaved changes)."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.textbuffer import TextBuffer
from kurokkuwa_ui.dialogs import choice_layer
from kurokkuwa_ui.painter import Painter

from .reading import TextFile, load_text, save_text

MAX_EDIT_BYTES = 512 * 1024
_MOVES = {"left": "left", "right": "right", "up": "up", "down": "down", "pageup": "page_up", "pagedown": "page_down",
          "home": "home", "end": "end", "ctrl+home": "top", "ctrl+end": "bottom"}


def can_edit(path: str | Path) -> str:
    """"" if the file can be edited here, else why not."""
    try:
        size = Path(path).stat().st_size
    except OSError as exc:
        return exc.strerror or str(exc)
    if size > MAX_EDIT_BYTES:
        return tr("This file is too big to edit here")
    f = load_text(path)
    return tr("This is not a text file") if f.binary else f.error


class TextEditorLayer:
    context = "dialog"
    wants_raw_keys = True
    accepts_text = True
    live = False

    def __init__(self, path: str, host, notify: Callable[[str], None], on_saved: Callable[[], None] = lambda: None):
        self.path, self.host, self.notify, self.on_saved = Path(path), host, notify, on_saved
        self.file: TextFile = load_text(path, MAX_EDIT_BYTES)
        self.buffer = TextBuffer("\n".join(self.file.lines))
        self.closed = False
        self.after_close = None
        self.top = 0
        self.left = 0
        self.message = ""
        self._visible = 10
        self._columns = 80

    # --- input
    def type_text(self, text: str) -> None:
        self.buffer.insert(text.replace("\t", "    "))
        self.message = ""

    def raw_chord(self, chord: str) -> None:
        b = self.buffer
        if chord in _MOVES:
            b.move(_MOVES[chord], page=max(1, self._visible - 1))
        elif chord == "enter":
            b.newline()
        elif chord == "backspace":
            b.backspace()
        elif chord == "delete":
            b.delete()
        elif chord == "tab":
            b.insert("    ")
        elif chord == "ctrl+s":
            self.save()
        elif chord == "ctrl+z":
            if not b.undo():
                self.message = tr("Nothing to undo")
        elif chord == "ctrl+k":
            b.delete_line()
        elif chord == "escape":
            self._ask_close()
        self.message = "" if chord not in ("ctrl+s", "ctrl+z") else self.message

    def handle(self, action: str) -> str | None:
        return None

    def save(self) -> bool:
        try:
            save_text(self.path, self.buffer.text(), encoding=self.file.encoding, newline=self.file.newline)
        except UnicodeEncodeError:
            self.message = tr("Some characters cannot be saved in this file's encoding ({enc})", enc=self.file.encoding)
            return False
        except OSError as exc:
            self.message = tr("Could not save: {reason}", reason=exc.strerror or str(exc))
            return False
        self.buffer.modified = False
        self.message = tr("Saved")
        self.on_saved()
        return True

    def _ask_close(self) -> None:
        if not self.buffer.modified:
            self.closed = True
            return

        def choose(i: int) -> None:
            if i == 0 and not self.save():
                return
            if i in (0, 1):
                self.closed = True

        self.host.push(choice_layer(tr("Save the changes?"), [self.path.name], [tr("Save"), tr("Discard"), tr("Keep editing")], choose,
                                    cancel_index=2, default=0))

    # --- drawing
    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        pal = skin.palette
        p.fill(p.rect, pal.bg)
        bar_h = skin.viewer_bar_h(m)
        pad = m.px(skin.margin_u)
        gutter = p.text_w(str(len(self.buffer.lines)) + " ", "cell") + pad
        area = pygame.Rect(pad + gutter, bar_h + m.px(4), p.rect.w - 2 * pad - gutter, p.rect.h - 2 * bar_h - m.px(8))
        line_h = p.line_h("cell") + m.px(2)
        char_w = max(1, p.text_w("M", "cell"))
        self._visible = max(1, area.h // line_h)
        self._columns = max(1, area.w // char_w)
        b = self.buffer
        if b.row < self.top:
            self.top = b.row
        elif b.row >= self.top + self._visible:
            self.top = b.row - self._visible + 1
        if b.col < self.left:
            self.left = b.col
        elif b.col >= self.left + self._columns - 1:
            self.left = b.col - self._columns + 2
        clip = p.surface.get_clip()
        p.surface.set_clip(pygame.Rect(0, area.y, p.rect.w, area.h))
        for i in range(self._visible):
            n = self.top + i
            if n >= len(b.lines):
                break
            y = area.y + i * line_h
            p.text(str(n + 1), "cell", pal.dim, (area.x - pad // 2, y), anchor="topright")
            p.text(b.lines[n][self.left:self.left + self._columns], "cell", pal.text, (area.x, y))
        cx = area.x + (b.col - self.left) * char_w
        cy = area.y + (b.row - self.top) * line_h
        p.fill(pygame.Rect(cx, cy, max(2, char_w // 6), line_h), pal.accent)
        p.surface.set_clip(clip)
        title = self.path.name + ("  •" if b.modified else "")
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), title, tr("line {row}, column {col}", row=b.row + 1, col=b.col + 1))
        skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h), self.message or tr("Ctrl+S saves · Ctrl+Z undoes · Ctrl+K deletes the line · Esc closes"),
                              "", top=False)
