"""The part of `BrowserState` that applies what may be listed (the vault). Pure: no Pygame."""
from __future__ import annotations

import os


class GatedBrowsing:
    shown = staticmethod(lambda path, link=False: True)     # what may be listed now (the application sets it)

    def apply_gate(self) -> None:
        """What may be listed has changed: leave a place that may not be shown any more and forget the way back to it."""
        self._pending = None
        keep = self.current.name if self.current else None
        if self.site is not None and not self.shown(self.site.file, True):
            self.leave_archive()
        if self.results is not None:
            self.cancel_results()
            self.results, self.filter = None, ""       # its title may name something held
        path = self.path
        while not self.shown(path, True) and os.path.dirname(path) != path:
            path = os.path.dirname(path)
        if path != self.path:
            self.path, self.cursor, self.top = path, 0, 0
            self.selected.clear()
        self._back = [p for p in self._back if self.shown(p, True)]
        self._forward = [p for p in self._forward if self.shown(p, True)]
        self._invalidate()
        self.cursor = min(self.cursor, max(0, len(self.entries) - 1))      # fewer rows now: stay on the list
        self.reload()
        self._place_cursor(keep)
