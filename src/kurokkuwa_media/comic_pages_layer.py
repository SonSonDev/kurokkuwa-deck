"""The pages of a comic as a grid of thumbnails: jump to one, or select several and remove them from the file.

Removal rewrites the archive (`comic_edit.remove_pages`) in a worker thread; the grid shows that it is busy, then closes and
tells the reader what is left. Drawing goes through the skin's gallery hooks, as the picture wall does."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pygame

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_core.worker import Worker
from kurokkuwa_ui.dialogs import choice_layer
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.painter import Painter

from . import comic_edit as edit
from .comics import CbzSource
from .thumbs import bucket_for
from .viewer_menu import PageGridMenu
from .viewing import PageLoader

_AHEAD_ROWS = 2
_SIZES = ("small", "medium", "large")
MEDIUM_SCALE = 1.25         # the skins have no size between the wall's medium and large: medium is a little above its medium


@dataclass
class PageGridServices:
    """What the grid asks of the application."""
    settings: Callable[[str], object]
    set_setting: Callable[[str, object], None]
    notify: Callable[[str], None]
    host: object                                        # push()
    goto: Callable[[int], None]                         # show this page (zero-based) in the reader
    removed: Callable[[edit.RemovalResult, int], None]  # the file changed; the page to read on from
    data_dir: Path | None = None                        # where the shared data lives (the copies go in `comic-backups` there)


class PageGridLayer(PageGridMenu):
    context = "pages"
    wants_raw_keys = False
    numbered = False                  # each thumbnail carries its page number
    loader_workers = 1
    unavailable_actions: tuple[str, ...] = ()

    def __init__(self, book: CbzSource, current: int, services: PageGridServices):
        self.book, self.sv = book, services
        self.pages = self._page_list()
        self.cursor = min(max(current, 0), max(0, len(self.pages) - 1))
        self.reading = self.cursor                     # the page the reader was on: where to read on from after a removal
        self.selected: set[int] = set()
        self.closed = False
        self.after_close = None
        self.top = 0
        self._columns = 1
        self._rows = 1
        self._side = 0
        self._loader: PageLoader | None = None
        self._surfaces: dict[int, pygame.Surface] = {}
        self._worker = Worker("comic-page-removal")
        self._busy = False

    def _page_list(self) -> list:
        return list(self.book.pages)                   # the member names, frozen: removal names them, never numbers them

    def _title(self) -> str:
        return self.book.path.stem

    def failed_pages(self) -> list[int]:
        loader = self._loader
        return [i for i in range(len(self.pages)) if loader and (got := loader.get(i)) and got.error]

    def retry(self) -> None:
        """Load again the thumbnails that failed."""
        for i in self.failed_pages():
            self._loader.forget(i)

    @property
    def live(self) -> bool:
        return self._busy or bool(self._loader and self._loader.busy())

    # --- what is possible now (for the Actions menu)
    @property
    def busy(self) -> bool:
        return self._busy

    def can_remove(self) -> bool:
        return not edit.can_edit(self.book.path) and len(self._targets()) < len(self.pages)

    def sizes_left(self) -> tuple[bool, bool]:
        i = _SIZES.index(self._size_name())
        return i + 1 < len(_SIZES), i > 0

    # --- input
    def handle(self, action: str) -> str | None:
        if self._busy:
            return None
        n = len(self.pages)
        step = {"nav.left": -1, "nav.right": 1, "nav.up": -self._columns, "nav.down": self._columns,
                "nav.page_up": -self._columns * self._rows, "nav.page_down": self._columns * self._rows}.get(action)
        if step is not None:
            self.cursor = min(max(self.cursor + step, 0), n - 1)
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = n - 1
        elif action == "nav.cancel":
            if self.selected:
                self.selected.clear()
                return None
            return self._leave()
        elif action == "pages.open":
            self.sv.goto(self.cursor)
            return self._leave()
        elif action == "pages.select":
            self.selected.symmetric_difference_update({self.cursor})
            self.cursor = min(self.cursor + 1, n - 1)
        elif action == "pages.select_all":
            self.selected = set(range(n))
        elif action == "pages.invert":
            self.selected = set(range(n)) - self.selected
        elif action == "pages.to_end":
            self.selected |= set(range(self.cursor, n))
        elif action in ("pages.bigger", "pages.smaller"):
            i = _SIZES.index(self._size_name()) + (1 if action == "pages.bigger" else -1)
            self.sv.set_setting("comics.grid_size", _SIZES[min(max(i, 0), len(_SIZES) - 1)])
        elif action == "pages.retry":
            self.retry()
        elif action == "pages.remove":
            self._ask_removal()
        return None

    def _size_name(self) -> str:
        value = self.sv.settings("comics.grid_size")
        return value if value in _SIZES else "medium"

    def _tile_px(self, p: Painter) -> int:
        units = p.skin.gallery_tile_u
        u = {"small": units["medium"], "medium": round(units["medium"] * MEDIUM_SCALE), "large": units["large"]}[self._size_name()]
        return p.m.px(u)

    def _leave(self) -> str:
        self._release()
        return CLOSE

    def _stop_loader(self) -> None:
        if self._loader:
            self._loader.stop()

    def _release(self) -> None:
        self._stop_loader()
        self._loader = None
        self._worker.stop()

    def _targets(self) -> list[int]:
        return sorted(self.selected) if self.selected else [self.cursor]

    def _ask_removal(self) -> None:
        why = edit.can_edit(self.book.path)
        if why:
            self.sv.notify(edit.reason_text(why))
            return
        targets = self._targets()
        if len(targets) >= len(self.pages):
            self.sv.notify(edit.reason_text(edit.NO_PAGE_LEFT))
            return
        keep_copy = bool(self.sv.settings("comics_library.backup"))
        if not self.sv.settings("comics_library.confirm"):
            self._remove(targets, keep_copy)
            return
        lines = [trn("Remove {n} page from “{name}”?", "Remove {n} pages from “{name}”?", len(targets), name=self.book.path.stem),
                 tr("A copy of the comic is kept first.") if keep_copy else tr("No copy is kept: this cannot be undone.")]
        self.sv.host.push(choice_layer(tr("Remove pages"), lines, [tr("Cancel"), tr("Remove")],
                                       lambda i: self._remove(targets, keep_copy) if i == 1 else None, cancel_index=0, default=0))

    def _remove(self, targets: list[int], keep_copy: bool) -> None:
        names = [self.pages[i] for i in targets]
        folder = edit.backup_folder(self.sv.data_dir) if keep_copy else None
        path, old, here = Path(self.book.path), list(self.pages), self.reading
        self._busy = True
        self._worker.submit(lambda: edit.remove_pages(path, names, folder), lambda res, exc: self._done(res, exc, old, here))

    def _done(self, result, exc, old: list[str], here: int) -> None:
        self._busy = False
        if exc is not None or result is None or not result.ok:
            self.sv.notify(edit.reason_text(result.reason if result is not None else edit.FAILED))
            return
        self.sv.notify(trn("{n} page removed", "{n} pages removed", len(result.removed)))
        self.sv.removed(result, edit.page_after_removal(old, result.removed, here))
        self._release()
        self.closed = True

    # --- drawing
    def draw(self, p: Painter) -> None:
        self._worker.poll()
        skin, m = p.skin, p.m
        p.fill(p.rect, skin.palette.bg)
        bar_h = skin.viewer_bar_h(m)
        area = pygame.Rect(0, bar_h, p.rect.w, p.rect.h - 2 * bar_h)
        tile = self._tile_px(p)
        self._columns = max(1, area.w // tile)
        side = area.w // self._columns
        self._rows = max(1, area.h // side)
        total_rows = -(-len(self.pages) // self._columns)
        row = self.cursor // self._columns
        self.top = min(max(self.top, row - self._rows + 1), row)                # keep the cursor's row in view
        self.top = min(max(self.top, 0), max(0, total_rows - self._rows))
        self._want(side, self.top * self._columns)
        clip = p.surface.get_clip()
        p.surface.set_clip(area)
        for r in range(self.top, min(total_rows, self.top + self._rows + 1)):
            for c in range(self._columns):
                i = r * self._columns + c
                if i >= len(self.pages):
                    break
                loaded = self._loader.get(i) if self._loader else None
                tile_rect = pygame.Rect(area.x + c * side, area.y + (r - self.top) * side, side, side)
                skin.paint_gallery_tile(p, tile_rect, self._surface(i, loaded), whole=True, focused=i == self.cursor,
                                        selected=i in self.selected, favourite=False, failed=bool(loaded and loaded.error))
                if self.numbered:
                    skin.paint_gallery_number(p, tile_rect, str(i + 1), current=i == self.reading)
        p.surface.set_clip(clip)
        skin.paint_scrollbar(p, area, self.top, self._rows, max(1, total_rows))
        if self._busy:
            skin.paint_message(p, area, tr("Removing the pages…"), "")
        self._bars(p, bar_h)

    def _want(self, side: int, first: int) -> None:
        bucket = bucket_for(side)
        if self._loader is None or self._side != bucket:
            self._stop_loader()
            self._surfaces.clear()
            self._side = bucket
            self._loader = PageLoader(self.book, max_side=bucket, capacity=self._columns * (self._rows + 2 * _AHEAD_ROWS + 1),
                                      workers=self.loader_workers)
        visible = list(range(first, first + self._columns * self._rows))
        ahead = list(range(first + len(visible), first + len(visible) + self._columns * _AHEAD_ROWS))
        before = list(range(max(0, first - self._columns * _AHEAD_ROWS), first))
        self._loader.want([*visible, *ahead, *before])

    def _surface(self, i: int, loaded) -> pygame.Surface | None:
        if loaded is None or loaded.error or not loaded.frames:
            return None
        s = self._surfaces.get(i)
        if s is None:
            if len(self._surfaces) > 400:
                self._surfaces.clear()
            s = self._surfaces[i] = pygame.image.frombuffer(loaded.frames[0], loaded.size, "RGB").convert()
        return s

    def _count_text(self) -> str:
        return trn("{n} page", "{n} pages", len(self.pages)) + (("   ·   " + tr("{n} selected", n=len(self.selected))) if self.selected else "")

    def _footer(self) -> str:
        return tr("Enter reads · Space selects · Del removes · +/- size · Esc closes")

    def _bars(self, p: Painter, bar_h: int) -> None:
        skin = p.skin
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), self._title(), self._count_text())
        skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h), self._footer(), "", top=False)


def open_page_grid(viewer, settings: Callable[[str], object], set_setting: Callable[[str, object], None], host,
                   notify: Callable[[str], None], data_dir: Path | None = None) -> None:
    """The reader's “All the pages…” action: push the grid, and rebuild the reader when pages were removed."""
    def removed(result: edit.RemovalResult, page: int) -> None:
        viewer.book_changed(page)

    host.push(PageGridLayer(viewer.book, viewer.current_page(), PageGridServices(settings, set_setting, notify, host, viewer.go_to_page, removed, data_dir)))
