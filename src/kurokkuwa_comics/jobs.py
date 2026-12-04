"""The work that keeps the library up to date in the background: look for comics in the chosen folders, then read what the
archives say about themselves (page counts). The enrichment starts when the scan ends, because it reads what the scan found.
Pure: no Pygame; the app asks `poll()` each frame and re-reads the shelf when it says so."""
from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_media.enrich import Enricher
from kurokkuwa_media.scanner import Scanner

REFRESH_SECONDS = 0.7             # how often the shelf is re-read while things are still coming in


class LibraryJobs:
    def __init__(self, index_path: str | Path, roots: Callable[[], list[str]], wanted: Callable[[], list[str]], *,
                 enabled: bool = True, clock: Callable[[], float] = time.monotonic, archives: Callable[[], bool] = lambda: False):
        self.index_path, self._roots, self._wanted, self.enabled, self._clock = str(index_path), roots, wanted, enabled, clock
        self._archives = archives                            # whether .zip, .rar and .7z are listed too (a setting, read at each start)
        self.scanner: Scanner | None = None
        self.enricher: Enricher | None = None
        self.busy = False
        self._last = 0.0

    def start(self) -> None:
        """(Re)start from the chosen folders; what runs now is stopped first."""
        if not self.enabled:
            return
        self.stop()
        self.scanner = Scanner(self.index_path, "comics", self._roots(), archives=self._archives()).start()
        self.enricher = None
        self.busy = True

    def stop(self) -> None:
        for job in (self.scanner, self.enricher):
            if job is not None:
                job.cancel()
                job.wait(2)

    def take_moves(self) -> list[tuple[str, str]]:
        """The files the scan found again under another path, once (the app carries their tags and collections to the new path)."""
        if self.scanner is None or self.scanner.running:
            return []
        moves, self.scanner.moves = self.scanner.moves, []
        return moves

    def poll(self) -> bool:
        """True when the shelf should be read again: now and then while busy, and once more when everything is done."""
        if not self.busy:
            return False
        if self.enricher is None and self.scanner is not None and not self.scanner.running:
            self.enricher = Enricher(self.index_path, "comics", first=self._wanted).start()
        running = self.enricher is None or self.enricher.running or bool(self.scanner and self.scanner.running)
        due = self._clock() - self._last >= REFRESH_SECONDS or not running
        if due:
            self._last = self._clock()
        if not running:
            self.busy = False
        return due
