"""The grid of all the pages for a book that is only read: any `PageSource` that gives small pictures, no selection and no
removal. Every thumbnail carries its number and the page being read is marked.

The source may wait on a network: only the thumbnails around what shows are asked for, two at a time, and closing never waits
for them."""
from __future__ import annotations

from collections.abc import Callable

from kurokkuwa_core.i18n import tr

from .comic_pages_layer import PageGridLayer, PageGridServices
from .viewing import PageSource

_EDITING = ("pages.select", "pages.select_all", "pages.invert", "pages.to_end", "pages.remove")


class PageBrowserLayer(PageGridLayer):
    numbered = True
    loader_workers = 2
    unavailable_actions = _EDITING

    def __init__(self, source: PageSource, title: str, current: int, goto: Callable[[int], None],
                 settings: Callable[[str], object], set_setting: Callable[[str, object], None]):
        """`source.load(i, max_side)` gives the thumbnail of page `i`; `goto(i)` shows that page (zero-based) in the reader.
        A source with a `retry()` method is told when the failed thumbnails are asked for again."""
        self.title = title
        super().__init__(source, current, PageGridServices(settings, set_setting, lambda text: None, None, goto, lambda *a: None))

    def _page_list(self) -> list:
        return list(range(self.book.count))

    def _title(self) -> str:
        return self.title

    def can_remove(self) -> bool:
        return False

    def handle(self, action: str) -> str | None:
        return None if action in _EDITING else super().handle(action)

    def retry(self) -> None:
        if hasattr(self.book, "retry"):
            self.book.retry()
        super().retry()

    def _stop_loader(self) -> None:
        if self._loader:
            self._loader.stop(wait=False)

    def menu_sections(self) -> list[tuple[str, list[str]]]:
        smaller_bigger = [a for a, possible in zip(("pages.bigger", "pages.smaller"), self.sizes_left()) if possible]
        retry = ["pages.retry"] if self.failed_pages() else []
        return [(tr("Pages"), ["pages.open"] + retry), (tr("View"), smaller_bigger)]

    def _count_text(self) -> str:
        return tr("page {n} of {total}", n=self.cursor + 1, total=len(self.pages))

    def _footer(self) -> str:
        return tr("Enter reads · +/- size · Esc closes")
