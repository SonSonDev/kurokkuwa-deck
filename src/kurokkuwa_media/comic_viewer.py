"""The comic reader: the picture viewer over a book, in four layouts (one page, two pages, a vertical strip, a horizontal
strip), with the reading direction and the place where the book was left remembered.

One page and two pages use the viewer's own zoom, pan and drawing (two pages are a `SpreadSource`: the pair is glued into one
picture by the loader). The strips are drawn here from `comic_strip.Strip`, which knows where every page is."""
from __future__ import annotations

from collections.abc import Callable

import math
import time

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.painter import Painter

from .comic_strip import Strip
from .comics import CbzSource, ReadingProgress, SpreadSource
from .glide import Glide
from .image_viewer import ZOOM_STEP, ImageViewerLayer
from .viewing import Loaded, PageLoader

LAYOUTS = ("single", "double", "scroll", "strip")
NOTICE_SECONDS = 2.5
STRIP_CAPACITY = 8              # pages kept decoded in a strip
SLIVER = 3                      # pixels: less of a page than this on screen is rounding, not a page
STRIP_MAX_SIDE = 2048           # a strip page is never shown larger than the window
FIT_CACHE_PIXELS = 4_000_000    # a strip page up to this size on screen is scaled once and kept; bigger ones (zoomed) per frame
SPEEDS = {"quick": 0.18, "normal": 0.3, "slow": 0.5}      # seconds a smooth scroll or page turn takes to settle


class ComicViewerLayer(ImageViewerLayer):
    context = "comic"
    turned = False                # the reading view turned for a device held sideways: one page at a time, never remembered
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
            self._upright_layout, self.layout = self.layout, "single"
        else:
            self.layout = self._upright_layout
        self._rebuild(page)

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
        return self._seconds("comics.smooth_turn")

    @property
    def animating(self) -> bool:
        return super().animating or self._lag.active

    def _slide_strip(self, moved: float) -> None:
        """The reading place moved by `moved` pixels: the picture follows, easing, from where it is now."""
        self._lag.duration = self._seconds("comics.smooth_scroll")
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

    def _surface_of(self, i: int, page: Loaded) -> pygame.Surface:
        """The decoded page as a Surface, made without `convert()` (13 ms for a page, and a blit of what shows costs under two more)."""
        if i not in self._pages:
            self._pages[i] = pygame.image.frombuffer(page.frames[0], page.size, "RGB")
        return self._pages[i]

    def _paint(self, p: Painter, view: pygame.Rect) -> str:
        if self.strip is None:
            return super()._paint(p, view)
        g, pal = self.strip, p.skin.palette
        self.viewport = view
        for i in range(max(0, g.page - STRIP_CAPACITY), min(g.count, g.page + STRIP_CAPACITY + 1)):
            page = self.loader.get(i)                                     # real proportions replace the guesses
            if page is not None and page.frames and i not in g.ratios:
                g.set_size(i, *page.size)
        self._rough = False
        if self._lag.active:
            self._lag.step(self._now())
        shown = self._visible()
        self._want_strip()
        self._pages = {i: s for i, s in self._pages.items() if self.loader.get(i) is not None}
        self._fitted = {i: v for i, v in self._fitted.items() if any(i == s[0] for s in shown)}
        cross = g.cross_size(view.w, view.h)
        for i, start, length in shown:
            # A page is a whole number of pixels, whatever fraction of a pixel the strip is at: it is scaled once for that size and
            # only moved afterwards. One pixel more than its length, so two pages never leave a thin dark line between them
            # (the next one is drawn over that pixel).
            size = self._along(length)
            if g.vertical:
                rect = pygame.Rect(round(view.centerx - cross / 2 + g.cross), round(start), round(cross), size)
            else:
                x = view.w - start - length if g.reverse else start
                rect = pygame.Rect(round(x), round(view.centery - cross / 2 + g.cross), size, round(cross))
            page = self.loader.get(i)
            if page is None or not page.frames:
                p.fill(rect.clip(view), pal.surface)
                if page is not None:                                      # decoded with an error
                    p.skin.paint_message(p, rect.clip(view), tr("This file cannot be shown"), page.error)
                continue
            self._blit_page(p, i, self._surface_of(i, page), rect, view)
        self._prepare_beyond(g, view, shown, cross)
        return f"{round(g.zoom * 100)} %"

    @staticmethod
    def _along(length: float) -> int:
        """A page's size along the strip, in whole pixels: its length and one more, so two pages never leave a thin dark line
        between them (the next one is drawn over that pixel)."""
        return math.ceil(length) + 1

    def _prepare_beyond(self, g: Strip, view: pygame.Rect, shown, cross: float) -> None:
        """Have the page after the last one shown (and the one before the first) scaled in the background, so that it is ready
        when it comes into view; only for pages whose proportions are known (the size would be a guess otherwise)."""
        if not shown:
            return
        lens = g.lengths(view.w, view.h)
        for j in (shown[-1][0] + 1, shown[0][0] - 1):
            page = self.loader.get(j) if 0 <= j < g.count and j in g.ratios else None
            if page is None or not page.frames:
                continue
            size = (round(cross), self._along(lens[j])) if g.vertical else (self._along(lens[j]), round(cross))
            if size[0] * size[1] <= FIT_CACHE_PIXELS and size != page.size:
                self._scaler.request((self.book.key(j), size), page.size, page.frames[0], size, bool(self.get("pictures.smooth")))

    def _adopt(self, i: int, surf: pygame.Surface, size: tuple[int, int]):
        """The page scaled to `size`, as a Surface, if the background has finished it (else asks for it and returns None)."""
        page = self.loader.get(i)
        if page is None or not page.frames:
            return None
        if size == page.size:
            scaled = surf
        else:
            key = (self.book.key(i), size)
            data = self._scaler.get(key)
            if data is None:
                self._scaler.request(key, page.size, page.frames[0], size, bool(self.get("pictures.smooth")))
                return None
            scaled = pygame.image.frombuffer(data, size, "RGB")
        self._fitted[i] = (surf, size, scaled)
        return self._fitted[i]

    def _blit_page(self, p: Painter, i: int, surf: pygame.Surface, rect: pygame.Rect, view: pygame.Rect) -> None:
        visible = rect.clip(view)
        if visible.w <= 0 or visible.h <= 0:
            return
        if rect.w * rect.h <= FIT_CACHE_PIXELS:
            # scaled once for this size: a frame of a scroll is then one copy of the part that shows, nothing is scaled
            held = self._fitted.get(i)
            if held is None or held[0] is not surf or held[1] != rect.size:      # (the surface itself, not its id: ids are reused)
                held = self._adopt(i, surf, rect.size)                           # the background scales the whole page; until it is done …
            if held is not None:
                p.surface.blit(held[2], visible.topleft, pygame.Rect(visible.x - rect.x, visible.y - rect.y, visible.w, visible.h))
                return
            # … only the part that shows is scaled here, which is little when the page is just coming into view
        sx, sy = surf.get_width() / rect.w, surf.get_height() / rect.h
        src = pygame.Rect(round((visible.x - rect.x) * sx), round((visible.y - rect.y) * sy),
                          max(1, round(visible.w * sx)), max(1, round(visible.h * sy))).clip(surf.get_rect())
        if src.w <= 0 or src.h <= 0:
            return
        piece = surf.subsurface(src)
        quick = self._lag.active or self._scaler.pending((self.book.key(i), rect.size))          # moving, or the smooth one is on its way
        self._rough = self._rough or (quick and not self._lag.active)
        smooth = self.get("pictures.smooth") and (sx != 1 or sy != 1) and not quick
        p.surface.blit(pygame.transform.smoothscale(piece, visible.size) if smooth else pygame.transform.scale(piece, visible.size), visible.topleft)

    # --- actions
    def handle(self, action: str) -> str | None:
        if action == "comic.pages":
            if self.on_pages is not None:
                self.on_pages(self)
        elif action == "comic.turn":
            self._toggle_turn()
        elif action in ("comic.layout", "comic.pairing") and self.turned:
            self._say(tr("The turned view shows one page at a time"))
        elif action == "comic.layout":
            self.layout = LAYOUTS[(LAYOUTS.index(self.layout) + 1) % len(LAYOUTS)]
            self._remember("comics.layout", self.layout)
            self._rebuild()
        elif action == "comic.direction":
            self.rtl = not self.rtl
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

    def _step_base(self, g: Strip, vw: int, vh: int) -> float:
        """What the step settings are a share of: the window, the first page on screen, or the page in the middle."""
        base = self.get("comics.step_base")
        if base == "first" and (shown := [v for v in g.visible(vw, vh) if v[1] + v[2] > SLIVER]):   # a sliver of the previous page does not count
            return shown[0][2]
        if base in ("first", "page"):
            return g.lengths(vw, vh)[g.current(vw, vh)]
        return g.main(vw, vh)

    def _strip_action(self, action: str) -> bool:
        g, vw, vh = self.strip, self.viewport.w, self.viewport.h
        main = self._step_base(g, vw, vh)
        along = {"viewer.pan_down": 1, "viewer.pan_up": -1} if g.vertical else {
            "viewer.pan_right": -1 if g.reverse else 1, "viewer.pan_left": 1 if g.reverse else -1}
        across = {"viewer.pan_left": 1, "viewer.pan_right": -1} if g.vertical else {"viewer.pan_up": 1, "viewer.pan_down": -1}
        if action in along:
            self._slide_strip(g.scroll(along[action] * main * int(self.get("comics.step")) / 100, vw, vh))
        elif action in across:
            if g.zoom > 1:
                g.pan_cross(across[action] * (vw if g.vertical else vh) * int(self.get("comics.step")) / 100, vw, vh)
            elif g.vertical:                                          # sideways in a vertical strip: page by page
                self._slide_strip(g.jump(-1 if (action == "viewer.pan_left") != self.rtl else 1, vw, vh))
        elif action in ("viewer.next", "viewer.prev"):
            self._slide_strip(g.scroll((1 if action == "viewer.next" else -1) * main * int(self.get("comics.screen")) / 100, vw, vh))
        elif action in ("viewer.zoom_in", "viewer.zoom_out"):
            g.zoom_by(ZOOM_STEP if action == "viewer.zoom_in" else 1 / ZOOM_STEP, vw, vh)
            self._lag.snap()                                          # the sizes change: what trailed is meaningless now
        elif action in ("viewer.zoom_fit", "viewer.zoom_width", "viewer.zoom_actual"):
            g.reset_zoom()
            self._lag.snap()
        elif action in ("viewer.rotate", "viewer.edit"):
            pass
        else:
            return False
        self._want_strip()
        self._note(self._current_page())
        return True
