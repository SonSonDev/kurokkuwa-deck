"""Where each sound or video was left, so playing it again starts there.

Rule (the same as the Android app): only a file of 2 minutes or more is remembered; a place under 10 seconds or past 95 %
of the length counts as "not started" or "finished" and is forgotten; playing again starts 3 seconds before the place.
The places of the last 50 files are kept in one small JSON file; the file is matched by path and length, so a renamed,
moved or replaced file starts over. Pure: no sound, no window."""
from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from zettai_core.jsonstore import read_json, write_json
from zettai_core.paths import shared_config_dir

MIN_LENGTH = 120.0       # seconds: a shorter file is never remembered
MIN_PLAYED = 10.0        # a place before this is "barely started"
FINISHED = 0.95          # a place past this share of the length is "seen to the end"
REWIND = 3.0             # starts this many seconds before the place
KEEP = 50                # files remembered
FLUSH_SECONDS = 10.0     # at most one write of the file per this time while playing
LENGTH_TOLERANCE = 1.0   # seconds: the saved length must match the file's, or the file changed


class PlaybackProgress:
    """{path: {"at", "duration", "seen"}} in one JSON file; unreadable or odd content is ignored."""

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time):
        self.path = path or shared_config_dir() / "playback-progress.json"
        self._clock = clock
        self._data: dict = {}
        self._dirty, self._last_flush = False, float("-inf")
        try:
            raw = read_json(self.path)
            if isinstance(raw, dict):
                self._data = {k: v for k, v in raw.items() if isinstance(v, dict)
                              and isinstance(v.get("at"), (int, float)) and isinstance(v.get("duration"), (int, float))}
        except (OSError, ValueError):
            pass

    def resume_at(self, media: str, duration: float) -> float:
        """Seconds to start at: the saved place less a few seconds, or 0 for a new, short, finished or changed file."""
        e = self._data.get(media)
        if not e or duration < MIN_LENGTH or abs(e["duration"] - duration) > LENGTH_TOLERANCE:
            return 0.0
        if not MIN_PLAYED <= e["at"] < FINISHED * duration:
            return 0.0
        return max(0.0, e["at"] - REWIND)

    def record(self, media: str, position: float, duration: float) -> None:
        """Remember the place, or forget the file when it is short, barely started or finished."""
        if duration < MIN_LENGTH or not MIN_PLAYED <= position < FINISHED * duration:
            if self._data.pop(media, None) is not None:
                self._dirty = True
        else:
            self._data[media] = {"at": round(position, 1), "duration": round(duration, 1), "seen": self._clock()}
            self._dirty = True
        if self._dirty and self._clock() - self._last_flush >= FLUSH_SECONDS:
            self.flush()

    def flush(self) -> None:
        if not self._dirty:
            return
        if len(self._data) > KEEP:
            newest = sorted(self._data.items(), key=lambda kv: kv[1].get("seen", 0), reverse=True)[:KEEP]
            self._data = dict(newest)
        try:
            write_json(self.path, self._data)
            self._dirty, self._last_flush = False, self._clock()
        except OSError:
            pass                                        # playing goes on; the place is simply not remembered this time
