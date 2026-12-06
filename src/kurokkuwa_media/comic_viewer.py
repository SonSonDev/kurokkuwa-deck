"""The comic reader: the picture viewer over a book, in four layouts (one page, two pages, a vertical strip, a horizontal
strip), with the reading direction and the place where the book was left remembered.

One page and two pages use the viewer's own zoom, pan and drawing (two pages are a `SpreadSource`: the pair is glued into one
picture by the loader). The strips are drawn by `comic_strip_view` from `comic_strip.Strip`, which knows where every page is."""
from __future__ import annotations

from collections.abc import Callable

import time

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.painter import Painter

from .comic_strip import Strip
from .comic_strip_view import STRIP_CAPACITY, StripView
from .comics import CbzSource, ReadingProgress, SpreadSource
from .glide import Glide
from .image_viewer import ImageViewerLayer
from .viewer_menu import ComicMenu
from .viewing import Loaded, PageLoader

LAYOUTS = ("single", "double", "scroll", "strip")
TURNED_LAYOUTS = ("single", "scroll")      # a double page or a horizontal strip does not fit a narrow screen
NOTICE_SECONDS = 2.5
STRIP_MAX_SIDE = 2048           # a strip page is never shown larger than the window
BALL_EASE = 0.1                  # seconds: the longest a scroll driven by the ball takes to settle
SPEEDS = {"quick": 0.18, "normal": 0.3, "slow": 0.5}      # seconds a smooth scroll or page turn takes to settle


class ComicViewerLayer(ComicMenu, StripView, ImageViewerLayer):
    context = "comic"
    turned = False                # the reading view turned for a device held sideways: its own preferences, never remembered
    _notice, _notice_until = "", 0.0
    loader_workers = 1            # a book read over a network (EH) sets 2 or more: pages are fetched in parallel

    def __init__(self, book: CbzSource, settings: Callable[[str], object], progress: ReadingProgress | None,
                 put: Callable[[str, object], object] | None = None, on_pages: Callable[["ComicViewerLayer"], None] | None = None):
        """`on_pages(viewer)` opens the grid of pages (the app provides it, it needs the layer stack); None: no such action."""
        self.book, self.progress, self.put, self.key = book, progress, put, str(book.path)
        self.on_pages = on_pages
        self.layout = settings("comics.layout")
        self.rtl = settings("comics.direction") == "rtl"
        self.cover = bool(settings("comics.cover"))
        self.strip: Strip | None = None
        self._lag = Glide(0.0, epsilon=0.3)                  # strip: how far (pixels) the picture trails the reading place
        self._fitted: dict[int, tuple[pygame.Surface, tuple[int, int], pygame.Surface]] = {}   # strip: page -> (its surface, size on screen, scaled to it)
        self._pages: dict[int, pygame.Surface] = {}          # strip: decoded pages as Surfaces
        self._noted = 0
        start = progress.page_for(self.key, book.count) if progress and settings("comics.resume") else 0
        source, index, loader = self._make(start, settings)
        super().__init__(source, index, settings, loader=loader)
        self.bars = not settings("comics.fullscreen")             # the page fills the screen unless the reader wants the bars

    # --- layouts
    def _make(self, page: int, settings=None):
        """The source, the index in it and the loader for the current layout, showing `page`."""
        get = settings or self.get
        if self.layout == "double":
            source = SpreadSource(self.book, self.cover, self.rtl)
            n = 2 * int(get("comics.preload")) + 1
            return source, source.index_of_page(page), PageLoader(source, capacity=n, workers=self.loader_workers)
        if self.layout in ("scroll", "strip"):
            self.strip = Strip(self.book.count, vertical=self.layout == "scroll", reverse=self.rtl and self.layout == "strip")
            self.strip.go_to(page)
            return self.book, page, PageLoader(self.book, max_side=STRIP_MAX_SIDE, capacity=STRIP_CAPACITY, workers=self.loader_workers)
        self.strip = None
        return self.book, page, PageLoader(self.book, capacity=2 * int(get("comics.preload")) + 1, workers=self.loader_workers)

    # --- the turned view
    @property
    def turn(self) -> str:
        """Where the top of the page lies on the device while the view is turned (read by the application's shell)."""
        return (self.get("general.turn_side") or "left") if self.turned else ""

    def _toggle_turn(self) -> None:
        page = self._current_page()                       # before the layout changes: it depends on it
        self.turned = not self.turned
        if self.turned:
            self._upright = (self.layout, self.rtl)
            layout = self.get("general.turn_layout")
            if layout == "same":
                layout = self.layout if self.layout in TURNED_LAYOUTS else "single"
            self.layout = layout
            direction = self.get("general.turn_direction")
            self.rtl = self.rtl if direction == "same" else direction == "rtl"
        else:
            self.layout, self.rtl = self._upright
        self._rebuild(page)

    def _apply_default_mode(self) -> None:
        super()._apply_default_mode()
        fit = self.get("general.turn_fit") if self.turned else "same"
        if fit != "same":
            self.state.set_mode(fit)

    def _say(self, text: str) -> None:
        self._notice, self._notice_until = text, time.monotonic() + NOTICE_SECONDS

    def draw(self, p: Painter) -> None:
        super().draw(p)
        if self._notice and time.monotonic() < self._notice_until:
            h = p.skin.viewer_bar_h(p.m)
            p.skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - 2 * h, p.rect.w, h), self._notice, "", top=False)
        else:
            self._notice = ""

    @property
    def in_strip(self) -> bool:
        return self.strip is not None

    # --- smooth motion
    def _seconds(self, setting: str) -> float:
        """How long a motion takes (0: none), from the speed setting, if the setting for this kind of motion is on."""
        return SPEEDS.get(self.get("comics.smooth_speed"), SPEEDS["normal"]) if self.get(setting) else 0.0

    def _turn_seconds(self) -> float:
        return self._seconds("general.turn_smooth" if self.turned else "comics.smooth_turn")

    @property
    def animating(self) -> bool:
        return super().animating or self._lag.active

    def _slide_strip(self, moved: float, follow: bool = False) -> None:
        """The reading place moved by `moved` pixels: the picture follows, easing, from where it is now. `follow`: the ball drives it
        a little at a time, so the easing is short and the picture stays under the hand."""
        self._lag.duration = self._seconds("comics.smooth_scroll")
        if follow:
            self._lag.duration = min(self._lag.duration, BALL_EASE)
        self._lag.push(moved, self._now())

    def current_page(self) -> int:
        return self._current_page()

    def book_changed(self, page: int) -> None:
        """The file was rewritten (pages removed): read it again and carry on from `page`."""
        fresh = CbzSource(self.book.path)
        if not fresh.count:
            return
        fresh.default_mode = self.book.default_mode
        self.book = fresh
        self._note(page)
        self._rebuild(page)

    def _current_page(self) -> int:
        if self.strip is not None:
            return self.strip.current(self.viewport.w, self.viewport.h)
        if isinstance(self.source, SpreadSource):
            return self.source.pages_of(self.index)[0]
        return self.index

    def go_to_page(self, page: int) -> bool:
        """Show the book's page `page` (zero-based) in whatever layout is on: its spread, or the strip at its start."""
        page = max(0, min(page, self.book.count - 1))
        if self.strip is not None:
            self.strip.go_to(page)
            self._lag.snap()                                   # a jump to another place is not a scroll: no animation across the book
            self._want()
            return True
        index = self.source.index_of_page(page) if isinstance(self.source, SpreadSource) else page
        return self.go(index - self.index) if index != self.index else False

    def retry_page(self) -> None:
        if self.strip is not None:
            for i, *_ in self._visible():
                self.loader.forget(i)
            self._want()
            return
        super().retry_page()

    def _rebuild(self, page: int | None = None) -> None:
        """Start again in the chosen layout, on `page` or the page being read."""
        if page is None:
            page = self.strip.page if self.strip is not None else self._current_page()   # a strip: the page at its start, so layouts do not drift
        self.loader.stop()
        self.source, self.index, self.loader = self._make(page)
        self._pages, self._surfaces, self._pieces, self._left, self._fitted = {}, {}, {}, {}, {}
        self._scaler.forget_except(set())
        self._glide.snap()
        self._lag.snap()
        self.state.rotation = 0
        self._apply_default_mode()
        self._want()

    def _remember(self, key: str, value) -> None:
        if self.put is not None:
            self.put(key, value)

    def _flip_x(self) -> bool:
        return self.rtl

    # --- remembering the place
    def _want(self) -> None:                       # called at opening and at every page change
        if self.strip is not None:
            self._want_strip()
            return
        super()._want()
        self._note(self._current_page())

    def _note(self, page: int) -> None:
        self._noted = page
        if self.progress:
            self.progress.record(self.key, page, self.book.count)

    def close(self) -> None:
        super().close()
        if self.progress:
            if self.strip is not None:
                self.progress.record(self.key, self._current_page(), self.book.count)
            self.progress.flush()

    # --- showing
    def _count_text(self) -> str:
        n = self.book.count
        if self.strip is not None:
            return f"{self._current_page() + 1} / {n}"
        if isinstance(self.source, SpreadSource):
            return f"{'–'.join(str(x + 1) for x in self.source.pages_of(self.index))} / {n}"
        return super()._count_text()

    def _info_page(self) -> Loaded | None:
        return self.loader.get(self._current_page()) if self.strip is not None else super()._info_page()

    @property
    def live(self) -> bool:
        if self._notice:                                   # drawn again until it is gone
            return True
        if self.strip is not None:
            return self._lag.active or self._rough or self.loader.busy() or any(self.loader.get(i) is None for i, *_ in self._visible())
        return super().live

    def _visible(self):
        return self.strip.visible(self.viewport.w, self.viewport.h, self._lag.offset)

    def _want_strip(self) -> None:
        shown = [i for i, *_ in self._visible()][: STRIP_CAPACITY - 2]
        if not shown:
            return
        ahead, behind = shown[-1] + 1, shown[0] - 1
        self.loader.want(shown + [ahead, behind])

    # --- actions
    def handle(self, action: str) -> str | None:
        if action == "comic.pages":
            if self.on_pages is not None:
                self.on_pages(self)
        elif action == "comic.turn":
            self._toggle_turn()
        elif action == "comic.pairing" and self.turned:
            self._say(tr("The turned view shows one page at a time"))
        elif action == "comic.layout":
            choices = TURNED_LAYOUTS if self.turned else LAYOUTS     # turned: for this reading only, never remembered
            self.layout = choices[(choices.index(self.layout) + 1) % len(choices)] if self.layout in choices else choices[0]
            if not self.turned:
                self._remember("comics.layout", self.layout)
            self._rebuild()
        elif action == "comic.direction":
            self.rtl = not self.rtl
            if not self.turned:
                self._remember("comics.direction", "rtl" if self.rtl else "ltr")
            if self.layout != "single":
                self._rebuild()
        elif action == "comic.pairing":
            if self.layout == "double":
                self.cover = not self.cover
                self._remember("comics.cover", self.cover)
                self._rebuild()
        elif self.strip is not None and self._strip_action(action):
            pass
        else:
            return super().handle(action)
        return None
