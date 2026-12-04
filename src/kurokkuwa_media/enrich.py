"""Reading facts from the media files themselves, trickled in the background after the scanner found them.

Comics: the number of pages (the archive's directory, cheap). Sounds and videos: duration, size of the picture and the tags
(title, artist, album, track) through `ffprobe` (about a tenth of a second a file on the Raspberry Pi, so a big library takes a
while the first time: the newest items come first, and the screen never waits). An item is marked `probed` once read, or when
the file cannot be read, so nothing is tried over and over. A file that changes is found again by the scanner, which resets
its guesses and so its mark. Pure: no Pygame."""
from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path

from .comics import CbzSource
from .index import KINDS, Item, MediaIndex
from .media_preview import probe_streams
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

BATCH = 20


def _number(value) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _tags(data: dict) -> dict[str, str]:
    tags: dict[str, str] = {}
    for source in (data.get("format", {}), *data.get("streams", [])):
        for key, value in (source.get("tags") or {}).items():
            tags.setdefault(key.lower(), str(value).strip())
    return tags


def facts_for(kind: str, path: str, probe: Callable[[Path], dict | None] = probe_streams,
              pages: Callable[[Path], int] = lambda p: CbzSource(p).count) -> dict | None:
    """What the file says about itself, or None when it cannot be read."""
    if kind == "comics":
        try:
            count = pages(Path(path))
        except Exception as exc:                                # noqa: BLE001 - a damaged archive is not an error here
            log.debug("facts_for: %s: %r", path, exc)
            return None
        return {"meta": {"pages": count}} if count else None
    if kind in ("music", "videos"):
        data = probe(Path(path))
        if not data:
            return None
        streams = data.get("streams", [])
        video = next((s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
        tags = _tags(data)
        facts: dict = {"duration": _number(data.get("format", {}).get("duration") or (video or {}).get("duration")),
                       "title": tags.get("title", ""), "meta": {}}
        if video:
            facts["width"], facts["height"] = int(video.get("width") or 0) or None, int(video.get("height") or 0) or None
        if kind == "music":
            facts["series"] = tags.get("album", "")
            m = re.match(r"\d+", tags.get("track", ""))
            facts["number"] = float(m.group()) if m else None
            for tag in ("artist", "album_artist", "genre", "date"):
                if tags.get(tag):
                    facts["meta"][tag] = tags[tag]
        return facts
    return {}                                                   # pictures: nothing more to read for now


class Enricher:
    def __init__(self, index_path: str | Path, kind: str, *, probe: Callable[[Path], dict | None] = probe_streams,
                 pages: Callable[[Path], int] = lambda p: CbzSource(p).count, pause: float = 0.0,
                 first: Callable[[], Iterable[str]] = lambda: ()):
        if kind not in KINDS:
            raise ValueError(f"unknown kind {kind!r}")
        self.index_path, self.kind, self._probe, self._pages, self._pause = str(index_path), kind, probe, pages, pause
        self._first = first                                     # what the screen shows right now: read first
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self.done = self.failed = 0
        self.error = ""

    def start(self) -> "Enricher":
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"enrich-{self.kind}")
        self._thread.start()
        return self

    def cancel(self) -> None:
        self._cancel.set()

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def wait(self, timeout: float = 30.0) -> bool:
        if self._thread:
            self._thread.join(timeout)
        return not self.running

    def _run(self) -> None:
        try:
            index = MediaIndex(self.index_path)
        except Exception as exc:                               # noqa: BLE001 - reported, never raised in a thread
            log.warning("enrichment could not open the index", exc_info=True)
            self.error = str(exc)
            return
        try:
            while not self._cancel.is_set():
                batch = index.unprobed(self.kind, BATCH, list(self._first()))
                if not batch:
                    return
                for item in batch:
                    if self._cancel.is_set():
                        return
                    self._one(index, item)
                    if self._pause:
                        time.sleep(self._pause)
        except Exception as exc:                               # noqa: BLE001 - reported, never raised in a thread
            log.warning("enrichment stopped", exc_info=True)
            self.error = str(exc)
        finally:
            index.close()

    def _one(self, index: MediaIndex, item: Item) -> None:
        try:
            facts = facts_for(item.kind, item.path, self._probe, self._pages)
        except Exception as exc:                                # noqa: BLE001 - one bad file never stops the others
            log.debug("enrichment: %s: %r", item.path, exc)
            facts = None
        if facts is None:
            self.failed += 1
            facts = {"meta": {"probed": 0}}
        else:
            self.done += 1
            facts.setdefault("meta", {})["probed"] = 1
        index.set_facts(item.path, facts)
