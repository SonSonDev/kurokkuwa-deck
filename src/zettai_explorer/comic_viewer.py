"""The comic reader: the picture viewer over a `CbzSource`, plus remembering the page where the book was left."""
from __future__ import annotations

from collections.abc import Callable

from .comics import CbzSource, ReadingProgress
from .image_viewer import ImageViewerLayer


class ComicViewerLayer(ImageViewerLayer):
    def __init__(self, source: CbzSource, settings: Callable[[str], object], progress: ReadingProgress | None):
        self.progress, self.book = progress, str(source.path)
        start = progress.page_for(self.book, source.count) if progress and settings("viewer.comic_resume") else 0
        super().__init__(source, start, settings)

    def _want(self) -> None:                       # called at opening and at every page change
        super()._want()
        if self.progress:
            self.progress.record(self.book, self.index, self.source.count)

    def close(self) -> None:
        super().close()
        if self.progress:
            self.progress.flush()
