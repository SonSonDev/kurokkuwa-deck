"""Covers of comic books: the thumbnail cache of `thumbs.py`, filled from the first page of the archive instead of from an
image file. The same worker (`ThumbWorker`) and the same on-disk cache are used; only how a thumbnail is made differs."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from .comics import CbzSource
from .thumbs import ThumbCache, Thumb


class CoverCache(ThumbCache):
    def make(self, path: str, bucket: int) -> Thumb:
        """Read the first page of the comic at a reduced size, store it, return it (`error=True` if it cannot be read)."""
        f = self._file(path, bucket)
        if f is None:
            return Thumb((1, 1), error=True)
        book = CbzSource(Path(path))
        if not book.count:
            return Thumb((1, 1), error=True)
        page = book.load(0, bucket * 2)
        if page.error or not page.frames:
            return Thumb((1, 1), error=True)
        im = Image.frombytes("RGB", page.size, page.frames[0])
        im.thumbnail((bucket, bucket))
        if not self.private(path):
            self._store(f, im)
        return Thumb(im.size, im.tobytes())
