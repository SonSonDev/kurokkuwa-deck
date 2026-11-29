"""Where each sound or video was left, so playing it again starts there.

Rule (the same as the Android app): only a file of 2 minutes or more is remembered; a place under 10 seconds or past 95 %
of the length counts as "not started" or "finished" and is forgotten; playing again starts 3 seconds before the place.
The file is matched by path and length, so a renamed, moved or replaced file starts over. The places live in the shared
progress store (the media index). Pure: no sound, no window."""
from __future__ import annotations

from .progress import FLUSH_SECONDS, ProgressStore, default_store

MIN_LENGTH = 120.0       # seconds: a shorter file is never remembered
MIN_PLAYED = 10.0        # a place before this is "barely started"
FINISHED = 0.95          # a place past this share of the length is "seen to the end"
REWIND = 3.0             # starts this many seconds before the place
LENGTH_TOLERANCE = 1.0   # seconds: the saved length must match the file's, or the file changed

__all__ = ["PlaybackProgress", "FLUSH_SECONDS", "MIN_LENGTH", "MIN_PLAYED", "FINISHED", "REWIND"]


class PlaybackProgress:
    def __init__(self, store: ProgressStore | None = None):
        self.store = store or default_store()

    def resume_at(self, media: str, duration: float) -> float:
        """Seconds to start at: the saved place less a few seconds, or 0 for a new, short, finished or changed file."""
        e = self.store.get(media)
        if not e or duration < MIN_LENGTH or abs(e.total - duration) > LENGTH_TOLERANCE:
            return 0.0
        if not MIN_PLAYED <= e.position < FINISHED * duration:
            return 0.0
        return max(0.0, e.position - REWIND)

    def record(self, media: str, position: float, duration: float) -> None:
        """Remember the place, or forget the file when it is short, barely started or finished."""
        if duration < MIN_LENGTH or not MIN_PLAYED <= position < FINISHED * duration:
            if self.store.get(media) is not None:
                self.store.forget(media)
        else:
            self.store.put(media, round(position, 1), round(duration, 1))

    def flush(self) -> None:
        self.store.flush()
