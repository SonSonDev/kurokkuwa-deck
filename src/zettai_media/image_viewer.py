"""The picture and PDF viewer: one layer over a `PageSource` (a folder's pictures, or the pages of a PDF).

Zoom and pan are `viewing.ViewState`; decoding runs in `PageLoader`'s worker; drawing goes through the skin's viewer hooks.
Only the part of the picture that is on screen is scaled, so moving around a large zoomed picture stays quick."""
from __future__ import annotations

import time
from collections.abc import Callable

import pygame

from zettai_core.i18n import tr, tr_var
from zettai_ui.layers import CLOSE
from zettai_ui.painter import Painter

from .viewing import Loaded, PageLoader, PageSource, ViewState

PAN_FRACTION = 0.12     # of the screen, per key press or ball step
ZOOM_STEP = 1.25


class ImageViewerLayer:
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
        self._scaled: tuple | None = None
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
        return page is None or len(page.frames) > 1 or self.loader.busy() or self._drew_blank

    def close(self) -> None:
        self.loader.stop()

    def _page(self) -> Loaded | None:
        return self.loader.get(self.index)

    def _surface(self, page: Loaded, frame: int) -> pygame.Surface:
        key = self.source.key(self.index)
        frames = self._surfaces.get(key)
        if frames is None:
            self._surfaces = {k: v for k, v in self._surfaces.items() if k == key}     # forget other pages
            frames = self._surfaces[key] = [None] * len(page.frames)
        if frames[frame] is None:
            frames[frame] = pygame.image.frombuffer(page.frames[frame], page.size, "RGB").convert()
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
        self.index = new
        self.state.ox = self.state.oy = 0.0
        self._pending = "top"
        self._origin = time.monotonic()
        self._scaled = None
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
        if page is None:
            skin.paint_message(p, view, tr("Loading…"), "")
        elif page.error or not page.frames:
            skin.paint_message(p, view, tr("This file cannot be shown"), page.error)
        else:
            self._draw_page(p, page, view)
            iw, ih, vw, vh, enlarge = self._geometry()
            return f"{round(self.state.effective(iw, ih, vw, vh, enlarge) * 100)} %"
        return ""

    def _count_text(self) -> str:
        return f"{self.index + 1} / {self.source.count}"

    def _info_page(self) -> Loaded | None:
        return self._page()

    def _flip_x(self) -> bool:
        """True when Left means "next page" (right-to-left reading)."""
        return False

    def _hint(self) -> str:
        return tr("? shortcuts")

    def _draw_page(self, p: Painter, page: Loaded, view: pygame.Rect) -> None:
        iw, ih, vw, vh, enlarge = self._geometry()
        st = self.state
        if self._pending:
            lim = st.limits(iw, ih, vw, vh, enlarge)[1]
            st.oy = lim if self._pending == "top" else -lim             # +: the picture's top edge is at the top of the screen
            self._pending = None
        st.clamp(iw, ih, vw, vh, enlarge)
        base = self._surface(page, self._frame_index(page))
        if st.rotation:
            base = pygame.transform.rotate(base, -st.rotation)
        scale = st.effective(iw, ih, vw, vh, enlarge)
        sw, sh = st.scaled(iw, ih, vw, vh, enlarge)
        # where the scaled picture sits on screen, then the part of it that is visible
        left, top = view.centerx + st.ox - sw / 2, view.centery + st.oy - sh / 2
        visible = pygame.Rect(round(left), round(top), sw, sh).clip(view)
        if visible.w <= 0 or visible.h <= 0:
            return
        src = pygame.Rect(round((visible.x - left) / scale), round((visible.y - top) / scale),
                          max(1, round(visible.w / scale)), max(1, round(visible.h / scale))).clip(base.get_rect())
        if src.w <= 0 or src.h <= 0:
            return
        key = (self.source.key(self.index), self._frame_index(page), st.rotation, src.topleft, src.size, visible.size, bool(self.get("pictures.smooth")))
        if self._scaled is None or self._scaled[0] != key:
            piece = base.subsurface(src)
            out = pygame.transform.smoothscale(piece, visible.size) if self.get("pictures.smooth") and scale != 1 else pygame.transform.scale(piece, visible.size)
            self._scaled = (key, out)
        p.surface.blit(self._scaled[1], visible.topleft)
