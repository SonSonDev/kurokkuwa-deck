"""The text being edited: lines, a cursor, undo. No window, no files. Positions are (row, column) in characters."""
from __future__ import annotations


class TextBuffer:
    UNDO_DEPTH = 200

    def __init__(self, text: str = ""):
        self.lines: list[str] = text.split("\n")
        self.row = self.col = 0
        self._want = 0                    # the column to return to when moving through shorter lines
        self._undo: list[tuple[list[str], int, int]] = []
        self.modified = False

    # --- reading
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def line(self) -> str:
        return self.lines[self.row]

    # --- undo
    def _snapshot(self) -> None:
        self._undo.append((list(self.lines), self.row, self.col))
        del self._undo[:-self.UNDO_DEPTH]

    def undo(self) -> bool:
        if not self._undo:
            return False
        self.lines, self.row, self.col = self._undo.pop()
        self._want = self.col
        self.modified = True
        return True

    # --- editing
    def insert(self, text: str) -> None:
        if not text:
            return
        self._snapshot()
        head, tail = self.line[:self.col], self.line[self.col:]
        parts = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if len(parts) == 1:
            self.lines[self.row] = head + parts[0] + tail
            self.col += len(parts[0])
        else:
            self.lines[self.row:self.row + 1] = [head + parts[0], *parts[1:-1], parts[-1] + tail]
            self.row += len(parts) - 1
            self.col = len(parts[-1])
        self._want = self.col
        self.modified = True

    def newline(self, auto_indent: bool = True) -> None:
        indent = self.line[:len(self.line) - len(self.line.lstrip(" \t"))] if auto_indent else ""
        indent = indent[:self.col]
        self.insert("\n" + indent)

    def backspace(self) -> None:
        if self.col > 0:
            self._snapshot()
            self.lines[self.row] = self.line[:self.col - 1] + self.line[self.col:]
            self.col -= 1
        elif self.row > 0:
            self._snapshot()
            prev = self.lines[self.row - 1]
            self.lines[self.row - 1:self.row + 1] = [prev + self.line]
            self.row -= 1
            self.col = len(prev)
        else:
            return
        self._want = self.col
        self.modified = True

    def delete(self) -> None:
        if self.col < len(self.line):
            self._snapshot()
            self.lines[self.row] = self.line[:self.col] + self.line[self.col + 1:]
        elif self.row < len(self.lines) - 1:
            self._snapshot()
            self.lines[self.row:self.row + 2] = [self.line + self.lines[self.row + 1]]
        else:
            return
        self.modified = True

    def delete_line(self) -> None:
        self._snapshot()
        if len(self.lines) == 1:
            self.lines[0] = ""
        else:
            del self.lines[self.row]
            self.row = min(self.row, len(self.lines) - 1)
        self.col = min(self._want, len(self.line))
        self.modified = True

    # --- moving
    def move(self, what: str, page: int = 10) -> None:
        if what == "left":
            if self.col > 0:
                self.col -= 1
            elif self.row > 0:
                self.row -= 1
                self.col = len(self.line)
            self._want = self.col
        elif what == "right":
            if self.col < len(self.line):
                self.col += 1
            elif self.row < len(self.lines) - 1:
                self.row += 1
                self.col = 0
            self._want = self.col
        elif what in ("up", "down", "page_up", "page_down"):
            step = {"up": -1, "down": 1, "page_up": -page, "page_down": page}[what]
            self.row = min(max(self.row + step, 0), len(self.lines) - 1)
            self.col = min(self._want, len(self.line))
        elif what == "home":
            first = len(self.line) - len(self.line.lstrip(" \t"))
            self.col = first if self.col != first else 0          # first press: start of the text; again: start of the line
            self._want = self.col
        elif what == "end":
            self.col = self._want = len(self.line)
        elif what == "top":
            self.row = self.col = self._want = 0
        elif what == "bottom":
            self.row = len(self.lines) - 1
            self.col = self._want = len(self.line)
