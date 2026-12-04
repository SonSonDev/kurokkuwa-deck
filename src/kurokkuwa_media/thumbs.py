"""Thumbnails: an on-disk cache of small pictures and a background worker that fills it, wanted-first.

The cache lives in a folder (`~/.cache/kurokkuwa/thumbs`): one small JPEG per (file, modification time, size, bucket), found
again by a hash of those, so an edited file gets a new thumbnail and the old one ages out. When the folder grows beyond
its limit the oldest files go. Pillow and the standard library only; nothing here knows about windows."""
from __future__ import annotations

import hashlib
import io
import os
import threading
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

BUCKETS = (96, 160, 256, 384)          # thumbnail sides in pixels; a tile asks for the smallest one that is big enough
QUALITY = 82


def bucket_for(px: int) -> int:
    return next((b for b in BUCKETS if b >= px), BUCKETS[-1])


@dataclass(frozen=True)
class Thumb:
    size: tuple[int, int]
    rgb: bytes = b""
    error: bool = False


class ThumbCache:
    def __init__(self, folder: str | Path, max_bytes: int = 200 * 1024 * 1024):
        self.folder, self.max_bytes = Path(folder), max_bytes
        self._writes = 0
        self.private = lambda path: False      # sources whose thumbnails are made but never written (the vault)
        self.hits = self.misses = 0

    # --- keys
    def _file(self, path: str, bucket: int) -> Path | None:
        try:
            st = os.stat(path)
        except OSError:
            return None
        key = hashlib.sha1(f"{path}\0{st.st_mtime_ns}\0{st.st_size}\0{bucket}".encode()).hexdigest()
        return self.folder / key[:2] / (key + ".jpg")

    # --- reading and making
    def get(self, path: str, bucket: int) -> Thumb | None:
        """The cached thumbnail, or None (not made yet)."""
        f = self._file(path, bucket)
        if f is None:
            return Thumb((1, 1), error=True)
        try:
            data = f.read_bytes()
        except OSError:
            self.misses += 1
            return None
        try:
            with Image.open(io.BytesIO(data)) as im:
                im = im.convert("RGB")
                self.hits += 1
                return Thumb(im.size, im.tobytes())
        except (OSError, ValueError):
            try:
                f.unlink()                                    # a damaged cache file: forget it
            except OSError as exc:
                log.debug("get: ignored %s", exc)
            self.misses += 1
            return None

    def make(self, path: str, bucket: int) -> Thumb:
        """Decode the picture at a reduced size, store the result, return it. `error=True` if it cannot be read."""
        f = self._file(path, bucket)
        if f is None:
            return Thumb((1, 1), error=True)
        try:
            with Image.open(path) as im:
                if (im.format or "").upper() == "JPEG":
                    im.draft("RGB", (bucket * 2, bucket * 2))     # decode at 1/2, 1/4 or 1/8: the main saving on a Pi
                im = ImageOps.exif_transpose(im.convert("RGBA")).convert("RGB")
                im.thumbnail((bucket, bucket))
        except (OSError, ValueError, Image.DecompressionBombError):
            return Thumb((1, 1), error=True)
        if not self.private(path):
            self._store(f, im)
        return Thumb(im.size, im.tobytes())

    def _store(self, f: Path, im: Image.Image) -> None:
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".part")
            im.save(tmp, "JPEG", quality=QUALITY)
            os.replace(tmp, f)
        except OSError:
            return                                            # a full card or a read-only folder: thumbnails still work, just not cached
        self._writes += 1
        if self._writes % 50 == 1:
            self.prune()

    # --- size
    def size(self) -> int:
        return sum(p.stat().st_size for p in self._files())

    def _files(self):
        if not self.folder.is_dir():
            return []
        out = []
        for d in self.folder.iterdir():
            if d.is_dir():
                out.extend(p for p in d.iterdir() if p.suffix == ".jpg")
        return out

    def prune(self, limit: int | None = None) -> int:
        """Delete the oldest thumbnails until the folder is under 80 % of the limit. Returns how many went."""
        limit = self.max_bytes if limit is None else limit
        files = []
        for p in self._files():
            try:
                st = p.stat()
                files.append((st.st_mtime, st.st_size, p))
            except OSError as exc:
                log.debug("prune: ignored %s", exc)
        total = sum(s for _, s, _ in files)
        if total <= limit:
            return 0
        gone = 0
        for _, size, p in sorted(files, key=lambda t: t[0]):
            if total <= limit * 0.8:
                break
            try:
                p.unlink()
                total -= size
                gone += 1
            except OSError as exc:
                log.debug("prune: ignored %s", exc)
        return gone

    def clear(self) -> int:
        n = 0
        for p in self._files():
            try:
                p.unlink()
                n += 1
            except OSError as exc:
                log.debug("clear: ignored %s", exc)
        return n


class ThumbWorker:
    """Fills thumbnails in the background. `want(paths, bucket)` replaces the wish list (the newest call wins: what scrolled
    out of view is dropped); `get(path)` returns what is ready. Several threads: decoding is the slow part."""

    def __init__(self, cache: ThumbCache, threads: int = 2, keep: int = 600):
        self.cache, self.keep = cache, keep
        self._ready: OrderedDict[str, Thumb] = OrderedDict()
        self._wanted: list[str] = []
        self._bucket = BUCKETS[0]
        self._claimed: set[str] = set()
        self._lock = threading.Lock()
        self._wake = threading.Condition(self._lock)
        self._stop = False
        self.made = 0
        self._threads = [threading.Thread(target=self._work, daemon=True, name=f"thumbs-{i}") for i in range(max(1, threads))]
        for t in self._threads:
            t.start()

    def want(self, paths: list[str], bucket: int) -> None:
        with self._wake:
            if bucket != self._bucket:
                self._ready.clear()                           # another size: what we hold no longer fits
            self._bucket, self._wanted = bucket, list(paths)
            self._wake.notify_all()

    def get(self, path: str) -> Thumb | None:
        with self._lock:
            t = self._ready.get(path)
            if t is not None:
                self._ready.move_to_end(path)
            return t

    def pending(self) -> bool:
        with self._lock:
            return any(p not in self._ready for p in self._wanted)

    def progress(self) -> tuple[int, int]:
        """(thumbnails ready, thumbnails wanted) for the current wish list: what a loading indicator shows."""
        with self._lock:
            return sum(1 for p in self._wanted if p in self._ready), len(self._wanted)

    def _next(self) -> tuple[str, int] | None:
        for p in self._wanted:
            if p not in self._ready and p not in self._claimed:
                self._claimed.add(p)
                return p, self._bucket
        return None

    def _work(self) -> None:
        while True:
            with self._wake:
                job = None
                while not self._stop:
                    job = self._next()
                    if job:
                        break
                    self._wake.wait(0.5)
                if self._stop:
                    return
            path, bucket = job
            thumb = self.cache.get(path, bucket) or self.cache.make(path, bucket)
            with self._wake:
                self._claimed.discard(path)
                if bucket == self._bucket:
                    self._ready[path] = thumb
                    self.made += 1
                    while len(self._ready) > self.keep:
                        victim = next((k for k in self._ready if k not in set(self._wanted)), next(iter(self._ready)))
                        del self._ready[victim]

    def wait_idle(self, timeout: float = 5.0) -> bool:
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.pending():
                return True
            time.sleep(0.005)
        return False

    def stop(self) -> None:
        with self._wake:
            self._stop = True
            self._wake.notify_all()
        for t in self._threads:
            t.join(2)
