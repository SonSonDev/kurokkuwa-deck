"""The geometry of continuous reading: all the pages of a book in one long strip, vertical (webtoon) or horizontal.

Pure: no Pygame, no files. Every page is fitted to the width of the window (vertical) or to its height (horizontal), then
multiplied by `zoom`. Pages that are not loaded yet have unknown proportions: they get the median of the known ones, and the
reading place is kept as (page, fraction of that page) so the picture does not jump when a real size replaces a guess."""
from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field

MIN_ZOOM, MAX_ZOOM = 0.3, 4.0
DEFAULT_RATIO = 1.5            # height / width of a page nothing is known about


@dataclass
class Strip:
    count: int
    vertical: bool = True
    reverse: bool = False      # horizontal, right to left: the strip runs towards the left of the screen
    zoom: float = 1.0
    page: int = 0              # the reading place: this page …
    frac: float = 0.0          # … and how far into it (0..1)
    cross: float = 0.0         # sideways pan (pixels) when zoomed past the window
    ratios: dict[int, float] = field(default_factory=dict)   # known height / width per page

    # --- sizes
    def set_size(self, i: int, w: int, h: int) -> None:
        if w > 0 and h > 0:
            self.ratios[i] = h / w

    def _guess(self) -> float:
        known = sorted(self.ratios.values())
        return known[len(known) // 2] if known else DEFAULT_RATIO

    def ratio(self, i: int) -> float:
        return self.ratios.get(i) or self._guess()

    def lengths(self, vw: int, vh: int) -> list[float]:
        """Length of every page along the strip, in pixels."""
        guess = self._guess()
        base = vw if self.vertical else vh
        if self.vertical:
            return [base * self.zoom * self.ratios.get(i, guess) for i in range(self.count)]
        return [base * self.zoom / self.ratios.get(i, guess) for i in range(self.count)]

    def cross_size(self, vw: int, vh: int) -> float:
        return (vw if self.vertical else vh) * self.zoom

    def main(self, vw: int, vh: int) -> int:
        """The window's size along the strip."""
        return vh if self.vertical else vw

    # --- position
    @staticmethod
    def offsets(lens: list[float]) -> list[float]:
        out, at = [], 0.0
        for n in lens:
            out.append(at)
            at += n
        return out

    def position(self, vw: int, vh: int) -> float:
        lens = self.lengths(vw, vh)
        return self.offsets(lens)[self.page] + self.frac * lens[self.page] if lens else 0.0

    def _set_position(self, pos: float, lens: list[float]) -> None:
        offs = self.offsets(lens)
        i = max(0, min(self.count - 1, bisect_right(offs, pos) - 1))
        self.page = i
        self.frac = min(1.0, max(0.0, (pos - offs[i]) / lens[i])) if lens[i] else 0.0

    def scroll(self, delta: float, vw: int, vh: int) -> float:
        """Move the reading place by `delta` pixels, stopping at the ends; returns how far it really moved (what a smooth
        scroll has to show, not what was asked)."""
        if not self.count:
            return 0.0
        lens = self.lengths(vw, vh)
        top = max(0.0, sum(lens) - self.main(vw, vh))
        before = self.offsets(lens)[self.page] + self.frac * lens[self.page]
        after = min(max(before + delta, 0.0), top)
        self._set_position(after, lens)
        return after - before

    def jump(self, pages: int, vw: int = 0, vh: int = 0) -> float:
        """To the start of the page `pages` further (or back). With the window's size, returns how far that moved (pixels)."""
        before = self.position(vw, vh) if vw and vh else 0.0
        self.page, self.frac = max(0, min(self.count - 1, self.page + pages)), 0.0
        return self.position(vw, vh) - before if vw and vh else 0.0

    def go_to(self, page: int) -> None:
        self.page, self.frac = max(0, min(self.count - 1, page)), 0.0

    def current(self, vw: int, vh: int) -> int:
        """The page in the middle of the window."""
        if not self.count:
            return 0
        lens = self.lengths(vw, vh)
        mid = self.offsets(lens)[self.page] + self.frac * lens[self.page] + self.main(vw, vh) / 2
        return max(0, min(self.count - 1, bisect_right(self.offsets(lens), mid) - 1))

    # --- zoom and sideways pan
    def zoom_by(self, factor: float, vw: int, vh: int) -> None:
        self.zoom = min(MAX_ZOOM, max(MIN_ZOOM, self.zoom * factor))
        self.pan_cross(0, vw, vh)

    def reset_zoom(self) -> None:
        self.zoom, self.cross = 1.0, 0.0

    def pan_cross(self, delta: float, vw: int, vh: int) -> None:
        room = max(0.0, (self.cross_size(vw, vh) - (vw if self.vertical else vh)) / 2)
        self.cross = min(room, max(-room, self.cross + delta))

    # --- what is on screen
    def visible(self, vw: int, vh: int, lag: float = 0.0) -> list[tuple[int, float, float]]:
        """(page, start, length) of the pages that touch the window; `start` is along the strip, relative to the window's start
        (the top; or the left, or the right when `reverse`). `lag`: how far the picture still trails behind the reading place
        (pixels, signed), while a smooth scroll catches up."""
        if not self.count:
            return []
        lens = self.lengths(vw, vh)
        offs = self.offsets(lens)
        pos = offs[self.page] + self.frac * lens[self.page] - lag
        pos = min(max(pos, 0.0), max(0.0, offs[-1] + lens[-1] - self.main(vw, vh)))
        end = pos + self.main(vw, vh)
        first = max(0, bisect_right(offs, pos) - 1)
        out = []
        for i in range(first, self.count):
            if offs[i] >= end:
                break
            out.append((i, offs[i] - pos, lens[i]))
        return out
