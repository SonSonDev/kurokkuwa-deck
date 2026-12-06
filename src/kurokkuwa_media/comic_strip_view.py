"""What the comic reader does in its two strip layouts: drawing the pages along the strip, and what the keys move there.
Mixed into `ComicViewerLayer`, which owns the strip, the loader and the lag of the smooth scrolling."""
from __future__ import annotations

import math

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.painter import Painter

from .comic_strip import Strip
from .ball_reading import px_per_count
from .image_viewer import ZOOM_STEP
from .viewing import Loaded

STRIP_CAPACITY = 8              # pages kept decoded in a strip
SLIVER = 3                      # pixels: less of a page than this on screen is rounding, not a page
FIT_CACHE_PIXELS = 4_000_000    # a strip page up to this size on screen is scaled once and kept; bigger ones (zoomed) per frame


class StripView:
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

    # --- the ball
    def ball_motion(self, dx: float, dy: float, now: float) -> None:
        """A strip follows the ball continuously: pixels in proportion to the roll, not a step at a time."""
        g = self.strip
        if g is None:
            super().ball_motion(dx, dy, now)                          # one page or two: the picture viewer's way
            return
        vw, vh = self.viewport.w, self.viewport.h
        if g.vertical:
            along, across = dy, -dx
        else:
            along = dx if abs(dx) >= abs(dy) else dy                    # a strip across the screen is rolled with either direction
            along *= -1 if g.reverse else 1
            across = 0.0
        if across and g.zoom > 1:
            g.pan_cross(across * px_per_count(self.get, vw if g.vertical else vh), vw, vh)
        if along:
            self._slide_strip(g.scroll(along * px_per_count(self.get, g.main(vw, vh)), vw, vh), follow=True)
        self._want_strip()
        self._note(self._current_page())

    # --- keys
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
