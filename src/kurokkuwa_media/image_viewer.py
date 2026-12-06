"""The picture and PDF viewer: one layer over a `PageSource` (a folder's pictures, or the pages of a PDF).

Zoom and pan are `viewing.ViewState`; decoding runs in `PageLoader`'s worker; drawing goes through the skin's viewer hooks.
Only the part of the picture that is on screen is scaled, so moving around a large zoomed picture stays quick."""
from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import replace

import pygame

from kurokkuwa_core.i18n import tr, tr_var
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.painter import Painter

from .glide import Glide
from .prescale import Prescaler
from .ball_reading import BallReading
from .viewer_menu import PictureMenu
from .viewing import Loaded, PageLoader, PageSource, ViewState

PAN_FRACTION = 0.12     # of the screen, per key press or ball step
ZOOM_STEP = 1.25
TURN_GAP = 0.04         # share of the window's width left dark between two pages while one slides over the other
TURN_WAIT = 0.6         # seconds a page turn waits for the new page before the "Loading…" screen takes over
KEEP_PIECES = 3         # pages whose picture is kept scaled while they slide (the one leaving, the one arriving, one more)
MAX_TURN = 3.0          # pages: a turn that would slide further than this (keys far ahead of the pictures) shows the place at once


class ImageViewerLayer(BallReading, PictureMenu):
    context = "viewer"
    wants_raw_keys = False

    def __init__(self, source: PageSource, index: int, settings: Callable[[str], object], *, loader: PageLoader | None = None,
                 on_edit: Callable[[str], None] | None = None):
        self.source, self.index, self.get = source, index, settings
        self.on_edit = on_edit
        self.loader = loader or PageLoader(source, capacity=2 * int(settings("pictures.preload")) + 1)
        self.state = ViewState()
        self.show_info = False
        self.bars = True
        self.closed = False
        self.after_close: Callable[[], None] | None = None
        self.viewport = pygame.Rect(0, 0, 1280, 720)         # set at draw time
        self._drew_blank = True                              # nothing drawn yet: the first frame is still to come
        self._surfaces: dict = {}                            # page key -> [Surface, …] (kept for the pages in the loader's cache)
        self._pieces: dict[int, tuple] = {}                  # page index -> (key, scaled part on screen, its top left)
        self._scaler = Prescaler()                           # scales pictures in the background (the thread starts when first asked)
        self._rough = False                                  # the last frame used a quick picture while the smooth one is being made
        self._glide = Glide(0.0, epsilon=0.002)              # a page turn in progress, in pages (see `go`)
        self._left: dict[int, ViewState] = {}                # how each page was when it was left: it slides away as it was
        self._turn_since = 0.0
        self._origin = time.monotonic()
        self._apply_default_mode()
        self._want()

    # --- state
    def _apply_default_mode(self) -> None:
        mode = self.source.default_mode if self.source.default_mode != "fit" else self.get("pictures.zoom")
        self.state.set_mode(mode)
        self._pending = "top"        # where to put the view once the page size is known: "top", "bottom" or None

    def _want(self) -> None:
        n = int(self.get("pictures.preload"))
        order = [self.index] + [self.index + d * k for k in range(1, n + 1) for d in (1, -1)]
        self.loader.want(order)

    @property
    def live(self) -> bool:
        """Whether the loop must keep redrawing. Also true while the last frame drawn was the loading screen: the picture
        may have arrived since, and without one more frame "Loading…" would stay until a key is pressed."""
        page = self.loader.get(self.index)
        return page is None or len(page.frames) > 1 or self.loader.busy() or self._drew_blank or self._glide.active or self._rough

    @property
    def animating(self) -> bool:
        """Whether something is moving on screen: the loop then draws as often as it can (see kurokkuwa_ui.framerate)."""
        return self._glide.active

    def _now(self) -> float:
        return time.monotonic()

    def _turn_seconds(self) -> float:
        """How long turning to the next page takes; 0 shows it at once. A viewer that wants the pages to slide says so."""
        return 0.0

    def close(self) -> None:
        self._scaler.stop()
        self.loader.stop()

    def _page(self) -> Loaded | None:
        return self.loader.get(self.index)

    def _surface(self, page: Loaded, frame: int, index: int | None = None) -> pygame.Surface:
        index = self.index if index is None else index
        key = self.source.key(index)
        frames = self._surfaces.get(key)
        if frames is None:
            keep = KEEP_PIECES if self._turn_seconds() > 0 else 1              # other pages are forgotten; with turns, the neighbours stay
            while len(self._surfaces) >= keep:
                self._surfaces.pop(next(iter(self._surfaces)))                  # the oldest first
            frames = self._surfaces[key] = [None] * len(page.frames)
        if frames[frame] is None:
            frames[frame] = pygame.image.frombuffer(page.frames[frame], page.size, "RGB")
        return frames[frame]

    def _frame_index(self, page: Loaded) -> int:
        if len(page.frames) < 2:
            return 0
        total = sum(page.durations) or 1
        t = (time.monotonic() - self._origin) % total
        for i, d in enumerate(page.durations):
            if t < d:
                return i
            t -= d
        return 0

    # --- actions
    def go(self, step: int) -> bool:
        new = self.index + step
        if not 0 <= new < self.source.count:
            return False
        seconds = self._turn_seconds()
        slide = abs(step) == 1 and seconds > 0                                       # only to the next page
        if slide and abs(self._glide.offset + step) > MAX_TURN:                      # far ahead of what is on screen: no use sliding
            slide = False
        if slide:
            self._left[self.index] = replace(self.state)                             # the page leaves as it is (zoomed, moved…)
        else:
            self._left.clear()
            self._glide.snap()
        self.index = new
        if slide and new in self._left:                                              # back to a page still sliding away: as it is
            self.state = self._left.pop(new)
            self._pending = None
        else:
            self.state.ox = self.state.oy = 0.0
            self._pending = "top"
        self._origin = time.monotonic()
        if slide:
            now = self._now()
            if not self._glide.active:
                self._turn_since = now
            self._glide.duration = seconds
            self._glide.push(step, now)                                              # a turn in progress carries on, it does not restart
        self._want()
        return True

    def retry_page(self) -> None:
        """Load the page on screen again (it failed, or the source has a newer copy)."""
        self.loader.forget(self.index)
        self._want()

    def _geometry(self):
        page = self._page()
        if page is None or not page.frames:
            return None
        return (*page.size, self.viewport.w, self.viewport.h, bool(self.get("pictures.enlarge")))

    def _pan(self, dx: float, dy: float) -> None:
        g = self._geometry()
        axis, direction = ("x", 1 if dx > 0 else -1) if dx else ("y", 1 if dy > 0 else -1)
        if g is None:
            return
        iw, ih, vw, vh, enlarge = g
        movable = self.state.limits(iw, ih, vw, vh, enlarge)[0 if axis == "x" else 1] > 0.5
        if not movable:
            if self.get("pictures.ball") == "auto":
                self.go(-direction if axis == "x" and self._flip_x() else direction)
            return
        step = (vw if axis == "x" else vh) * PAN_FRACTION
        if self.state.at_edge(axis, direction, iw, ih, vw, vh, enlarge) and self.source.pages_of_one_file and axis == "y":
            if self.go(direction):                                       # past the end of a PDF page: the next page, at its top
                self._pending = "top" if direction > 0 else "bottom"
            return
        self.state.pan(direction * step if axis == "x" else 0, direction * step if axis == "y" else 0, iw, ih, vw, vh, enlarge)

    def handle(self, action: str) -> str | None:
        g = self._geometry()
        if action in ("viewer.close", "nav.cancel"):
            self.close()
            return CLOSE
        if action == "viewer.next":
            self.go(1)
        elif action == "viewer.prev":
            self.go(-1)
        elif action == "viewer.pan_left":
            self._pan(-1, 0)
        elif action == "viewer.pan_right":
            self._pan(1, 0)
        elif action == "viewer.pan_up":
            self._pan(0, -1)
        elif action == "viewer.pan_down":
            self._pan(0, 1)
        elif action in ("viewer.zoom_in", "viewer.zoom_out") and g:
            self.state.zoom_by(ZOOM_STEP if action == "viewer.zoom_in" else 1 / ZOOM_STEP, *g)
        elif action == "viewer.zoom_fit":
            self.state.set_mode("fit")
        elif action == "viewer.zoom_width":
            self.state.set_mode("width")
            self._pending = "top"
        elif action == "viewer.zoom_actual":
            self.state.set_mode("actual")
        elif action == "viewer.rotate":
            self.state.rotate()
        elif action == "viewer.edit":
            if self.on_edit and not self.source.pages_of_one_file:
                self.on_edit(str(self.source.paths[self.index]))
        elif action == "viewer.retry":
            self.retry_page()
        elif action == "viewer.info":
            self.show_info = not self.show_info
        elif action == "viewer.fullscreen":
            self.bars = not self.bars
        return None

    # --- drawing
    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        pal = skin.palette
        p.fill(p.rect, (0, 0, 0) if sum(pal.bg) < 384 else pal.bg)
        bar_h = skin.viewer_bar_h(m)
        view = pygame.Rect(0, 0, p.rect.w, p.rect.h)
        self.viewport = view
        self._drew_blank = self._page() is None
        right = self._paint(p, view)
        if self.bars:
            skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), self.source.name(self.index), self._count_text() + (f"   ·   {right}" if right else ""))
            skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h), self._hint(), "", top=False)
        page = self._info_page()
        if self.show_info and page is not None:
            width = min(p.rect.w // 3, m.px(150))
            top = bar_h if self.bars else 0
            skin.paint_viewer_info(p, pygame.Rect(p.rect.w - width, top, width, p.rect.h - top - (bar_h if self.bars else 0)),
                                   tuple((tr_var(k), v) for k, v in page.info))

    # --- hooks (a subclass shows something other than one page: see comic_viewer)
    def _paint(self, p: Painter, view: pygame.Rect) -> str:
        """Draw the content of the viewport; returns the text for the right of the top bar (the zoom)."""
        skin = p.skin
        page = self._page()
        self._rough = False
        self._advance_turn(page)
        if self._glide.active:
            self._paint_turn(p, view)
            return self._zoom_text()
        if page is None:
            skin.paint_message(p, view, tr("Loading…"), "")
        elif page.error or not page.frames:
            skin.paint_message(p, view, tr("This file cannot be shown"), page.error)
        else:
            self._draw_page(p, page, view)
            self._warm(view)
            return self._zoom_text()
        return ""

    def _warm(self, view: pygame.Rect) -> None:
        """While nothing moves, have the neighbouring pages scaled, as they will look on arrival, by the background thread: a turn
        then starts at once instead of with a pause of a tenth of a second to scale the page that comes in."""
        if self._turn_seconds() <= 0:
            return
        for j in (self.index + 1, self.index - 1):
            page = self.loader.get(j) if 0 <= j < self.source.count else None
            if page is None or page.error or not page.frames:
                continue
            st = self._arrival_state(page, view)
            plan = self._plan(j, page, st, view)
            if plan is not None and self._pieces.get(j, (None,))[0] != plan[0]:
                self._ask_background(plan, page)

    def _arrival_state(self, page: Loaded, view: pygame.Rect) -> ViewState:
        """How a page looks when it is turned to: the zoom and rotation in use, at its top."""
        st = replace(self.state, ox=0.0, oy=0.0)
        st.oy = st.limits(*page.size, view.w, view.h, bool(self.get("pictures.enlarge")))[1]
        return st

    def _zoom_text(self) -> str:
        g = self._geometry()
        return f"{round(self.state.effective(*g) * 100)} %" if g is not None else ""

    # --- page turns: the pages slide along one line, the window moving from the page left to the one reached
    def _advance_turn(self, page: Loaded | None) -> None:
        """Move a turn on by the time that passed. While the new page is not here, the old one stays (nothing moves); after
        TURN_WAIT seconds the turn is dropped and the loading screen is shown instead."""
        if not self._glide.active:
            if self._left:
                self._left.clear()
                self._pieces = {k: v for k, v in self._pieces.items() if k == self.index}
            return
        now = self._now()
        if page is None and now - self._turn_since < TURN_WAIT:
            self._glide.hold(now)
        elif page is None or page.error or not page.frames:
            self._glide.snap()
            self._left.clear()
        else:
            self._glide.step(now)

    def _paint_turn(self, p: Painter, view: pygame.Rect) -> None:
        """Every page in the window, each at its place on the line: page j is (j - c) windows away from the camera c."""
        gap = round(view.w * TURN_GAP)
        along = view.w + gap
        camera = self.index - self._glide.offset
        sign = -1 if self._flip_x() else 1                          # right to left: the next page comes from the left
        first = math.floor(camera)
        for j in (first, first + 1):
            if not 0 <= j < self.source.count:
                continue
            dx = round(sign * (j - camera) * along)
            if abs(dx) < view.w:
                self._draw_page_at(p, j, view, dx)

    def _draw_page_at(self, p: Painter, j: int, view: pygame.Rect, dx: int) -> None:
        page = self.loader.get(j)
        if page is None or page.error or not page.frames:
            return
        state = self.state if j == self.index else self._left.get(j) or self._fresh_state()
        piece = self._piece(j, page, state, view)
        if piece is not None:
            surface, (x, y) = piece
            p.surface.blit(surface, (x + dx, y))

    def _fresh_state(self) -> ViewState:
        """A page nobody has touched: the zoom and rotation in use, in the middle (the one being turned to starts at its top)."""
        return replace(self.state, ox=0.0, oy=0.0)

    def _count_text(self) -> str:
        return f"{self.index + 1} / {self.source.count}"

    def _info_page(self) -> Loaded | None:
        return self._page()

    def _flip_x(self) -> bool:
        """True when Left means "next page" (right-to-left reading)."""
        return False

    def _draw_page(self, p: Painter, page: Loaded, view: pygame.Rect) -> None:
        piece = self._piece(self.index, page, self.state, view)
        if piece is not None:
            p.surface.blit(piece[0], piece[1])

    def _plan(self, j: int, page: Loaded, st: ViewState, view: pygame.Rect):
        """Where page `j` goes in the window with state `st`: (key, part of the page, where it lands, scale, smooth) or None if
        nothing of it shows. The key names everything the picture depends on: the same key is the same picture."""
        iw, ih = page.size
        vw, vh, enlarge = view.w, view.h, bool(self.get("pictures.enlarge"))
        st.clamp(iw, ih, vw, vh, enlarge)
        frame = self._frame_index(page) if j == self.index else 0
        scale = st.effective(iw, ih, vw, vh, enlarge)
        sw, sh = st.scaled(iw, ih, vw, vh, enlarge)
        # where the scaled picture sits on screen, then the part of it that is visible
        left, top = view.centerx + st.ox - sw / 2, view.centery + st.oy - sh / 2
        visible = pygame.Rect(round(left), round(top), sw, sh).clip(view)
        if visible.w <= 0 or visible.h <= 0:
            return None
        src = pygame.Rect(round((visible.x - left) / scale), round((visible.y - top) / scale),
                          max(1, round(visible.w / scale)), max(1, round(visible.h / scale))).clip(pygame.Rect(0, 0, *st.dims(iw, ih)))
        if src.w <= 0 or src.h <= 0:
            return None
        smooth = bool(self.get("pictures.smooth"))
        return (self.source.key(j), frame, st.rotation, src.topleft, src.size, visible.size, smooth), src, visible, scale, smooth

    def _ask_background(self, plan, page: Loaded) -> None:
        """Have the thread cut and scale this picture. Not for a rotated page (the rotation is done on the surface)."""
        key, src, visible, scale, smooth = plan
        if key[2] == 0:
            self._scaler.request(key, page.size, page.frames[key[1]], visible.size, smooth, (src.x, src.y, src.right, src.bottom))

    def _piece(self, j: int, page: Loaded, st: ViewState, view: pygame.Rect):
        """(the part of page `j` that shows in the window with state `st`, scaled; where it goes), or None if nothing shows.
        Kept while nothing changes, so a frame in which only the place moves (a turn) scales nothing. If the background thread
        has already made it (see `_warm`) it is only picked up; otherwise it is made here."""
        iw, ih = page.size
        if j == self.index and self._pending:
            lim = st.limits(iw, ih, view.w, view.h, bool(self.get("pictures.enlarge")))[1]
            st.oy = lim if self._pending == "top" else -lim             # +: the picture's top edge is at the top of the screen
            self._pending = None
        plan = self._plan(j, page, st, view)
        if plan is None:
            return None
        key, src, visible, scale, smooth = plan
        cached = self._pieces.get(j)
        if cached is None or cached[0] != key:
            ready = self._scaler.get(key)
            if ready is not None:                                       # made in the background: only turned into a Surface here
                out = pygame.image.frombuffer(ready, visible.size, "RGB")
            elif smooth and scale != 1 and not st.rotation and (self._glide.active or self._scaler.pending(key)):
                # Moving, or the smooth version is on its way: a pause of a tenth of a second now would be worse than a rougher
                # picture for the few frames until the background has it. The quick one is not kept; the smooth one replaces it
                # (the loop keeps drawing while it is awaited: `live`).
                self._ask_background(plan, page)
                self._rough = self._rough or not self._glide.active
                return pygame.transform.scale(self._surface(page, key[1], j).subsurface(src), visible.size), visible.topleft
            else:
                base = self._surface(page, key[1], j)
                if st.rotation:
                    base = pygame.transform.rotate(base, -st.rotation)
                part = base.subsurface(src)
                out = pygame.transform.smoothscale(part, visible.size) if smooth and scale != 1 else pygame.transform.scale(part, visible.size)
            while len(self._pieces) >= KEEP_PIECES and j not in self._pieces:
                self._pieces.pop(next(iter(self._pieces)))
            cached = self._pieces[j] = (key, out)
        return cached[1], visible.topleft
