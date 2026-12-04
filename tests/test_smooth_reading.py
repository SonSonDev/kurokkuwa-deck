"""Reading with smooth motion: pages slide into place and strips glide, and nothing jumps however fast the keys repeat.
Time is a fake clock, so every frame is exactly where the test says."""
import os
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
from PIL import Image

from kurokkuwa_media import comics as c
from kurokkuwa_media.comic_viewer import ComicViewerLayer
from kurokkuwa_ui.framerate import IDLE_FPS, MOVING_FPS, frame_rate
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys

W, H = 1280, 720
COLORS = [(220, 30, 30), (30, 30, 220), (30, 200, 30), (220, 200, 30), (200, 30, 200), (30, 200, 200), (240, 240, 240), (120, 60, 20)]
BLACK = (0, 0, 0)
SETTINGS = {"comics.layout": "single", "comics.direction": "ltr", "comics.cover": False, "comics.resume": False,
            "pictures.preload": 1, "comics.preload": 2, "pictures.smooth": False, "pictures.ball": "auto", "pictures.zoom": "fit",
            "pictures.enlarge": True, "comics.step": 20, "comics.step_base": "window", "comics.screen": 90, "comics.zoom": "fit",
            "comics.smooth_turn": True, "comics.smooth_scroll": True, "comics.smooth_speed": "normal"}


def png(color, size):
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


class Fake:
    """A fake clock for the layer, and a painter on a 1280 x 720 window."""
    def __init__(self):
        self.t = 100.0


class Reading(unittest.TestCase):
    SIZE = (160, 90)                     # as wide as the window: a page fills it

    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.clock = Fake()

    def layer(self, size=None, count=8, **over):
        path = Path(self._t.name) / "book.cbz"
        with zipfile.ZipFile(path, "w") as z:
            for i in range(count):
                z.writestr(f"{i + 1:02d}.png", png(COLORS[i % len(COLORS)], size or self.SIZE))
        values = {**SETTINGS, **over}
        layer = ComicViewerLayer(c.CbzSource(path), values.get, None, None)
        layer._now = lambda: self.clock.t
        self.addCleanup(layer.loader.stop)
        surface = pygame.Surface((W, H))
        key = skin_keys()[0]
        self.p = Painter(surface, make_skin(key, next(iter(skin_class(key).variants))), make_metrics(W, H, 160))
        self.surface = surface
        layer.loader.wait_idle()
        return layer

    def frame(self, layer, dt=1 / 60):
        """Advance the clock and draw one frame."""
        self.clock.t += dt
        layer.draw(self.p)

    def row(self, y=H // 2, step=8):
        """The colours along a row of the window, as (x, colour)."""
        return [(x, tuple(self.surface.get_at((x, y))[:3])) for x in range(0, W, step)]

    def which(self, rgb):
        """The page (by colour) a pixel belongs to, or None for the dark gutter."""
        for i, colour in enumerate(COLORS):
            if max(abs(a - b) for a, b in zip(rgb, colour)) < 30:
                return i
        return None

    def pages_on_row(self, y=H // 2):
        return [(x, self.which(rgb)) for x, rgb in self.row(y)]


class PageTurnTests(Reading):
    def test_going_to_the_next_page_slides_it_in_over_several_frames(self):
        L = self.layer()
        self.frame(L)
        self.assertEqual({p for _, p in self.pages_on_row()}, {0})
        L.go(1)
        self.assertEqual(L.index, 1)                                              # the place is the new page at once…
        self.assertTrue(L.animating and L.live)                                   # …what is shown follows
        seen = []
        for _ in range(60):
            self.frame(L)
            seen.append([p for _, p in self.pages_on_row()])
            if not L.animating:
                break
        self.assertFalse(L.animating)
        self.assertGreater(len(seen), 8)                                          # not one frame: a motion
        self.assertEqual(set(seen[-1]), {1})                                      # and it ends on the new page, whole
        mid = next(s for s in seen if 0 in s and 1 in s)                          # at some point both are on screen
        first_new = next(i for i, p in enumerate(mid) if p == 1)
        self.assertTrue(all(p == 0 for p in mid[:first_new - 3] if p is not None))   # the old one on the left, the new one entering from the right

    def test_the_boundary_between_the_pages_only_ever_moves_one_way_and_never_leaps(self):
        L = self.layer()
        self.frame(L)
        L.go(1)
        edges = []
        for _ in range(60):
            self.frame(L)
            row = self.pages_on_row()
            new = [x for x, p in row if p == 1]
            edges.append(min(new) if new else W)
            if not L.animating:
                break
        steps = [a - b for a, b in zip(edges, edges[1:])]
        self.assertTrue(all(s >= 0 for s in steps), steps)                       # the new page only advances
        self.assertLess(max(steps), W / 4, steps)                                 # no frame covers a quarter of the window
        self.assertEqual(edges[-1], 0)

    def test_the_first_frame_of_a_turn_barely_moves_it_eases_in(self):
        L = self.layer()
        self.frame(L)
        L.go(1)
        self.frame(L)
        new = [x for x, p in self.pages_on_row() if p == 1]
        self.assertTrue(not new or min(new) > W * 0.9)

    def test_pressing_next_again_and_again_carries_the_motion_on_without_a_jump(self):
        """Keys held down: 22 repeats a second, five pages in a quarter of a second."""
        L = self.layer(count=8)
        self.frame(L)
        camera, next_key, presses = [], self.clock.t, 0
        for _ in range(120):
            if presses < 6 and self.clock.t >= next_key:
                before = L.index - L._glide.offset                                # where the picture is just before the key…
                L.go(1)
                L.loader.wait_idle()
                presses += 1
                self.assertAlmostEqual(L.index - L._glide.offset, before, places=6)   # …and just after: the same
                next_key += 0.045
            self.frame(L)
            camera.append(L.index - L._glide.offset)
            if presses == 6 and not L.animating:
                break
        steps = [b - a for a, b in zip(camera, camera[1:])]
        self.assertTrue(all(s >= -1e-9 for s in steps), steps)                    # always forward
        self.assertLess(max(steps), 22 / 60 * 1.25, steps)                        # never faster than the keys are (22 pages a second)
        jerks = [abs(b - a) for a, b in zip(steps, steps[1:])]
        self.assertLess(max(jerks), 0.08, jerks)                                  # and the speed changes gradually: no sudden start or stop
        self.assertEqual(L.index, 6)
        self.assertEqual({p for _, p in self.pages_on_row()}, {6})                # it ends on the page reached, whole

    def test_every_frame_of_a_fast_flip_shows_pages_never_a_blank_window(self):
        L = self.layer(count=8)
        self.frame(L)
        for press in range(5):
            L.go(1)
            L.loader.wait_idle()                                                  # (the pages come as fast as the keys)
            for _ in range(3):
                self.frame(L)
                shown = {p for _, p in self.pages_on_row()}
                self.assertTrue(shown - {None}, f"blank window at press {press}")  # something of a page is always there

    def test_a_turn_back_while_sliding_brakes_and_stays_continuous(self):
        L = self.layer()
        self.frame(L)
        L.go(1)
        for _ in range(5):
            self.frame(L)
        before = L.index - L._glide.offset
        L.go(-1)
        self.assertEqual(L.index, 0)
        self.assertAlmostEqual(L.index - L._glide.offset, before, places=6)
        for _ in range(60):
            self.frame(L)
        self.assertEqual({p for _, p in self.pages_on_row()}, {0})

    def test_a_far_jump_is_not_animated_across_the_book(self):
        L = self.layer()
        self.frame(L)
        L.go_to_page(5)
        self.assertFalse(L.animating)
        L.loader.wait_idle()
        self.frame(L)
        self.assertEqual({p for _, p in self.pages_on_row()}, {5})

    def test_the_last_page_cannot_be_turned_past_and_nothing_moves(self):
        L = self.layer(count=2)
        self.frame(L)
        L.go(1)
        for _ in range(60):
            self.frame(L)
        self.assertFalse(L.go(1))
        self.assertFalse(L.animating)

    def test_with_the_setting_off_pages_change_at_once(self):
        L = self.layer(**{"comics.smooth_turn": False})
        self.frame(L)
        L.go(1)
        self.assertFalse(L.animating)
        self.frame(L)
        self.assertEqual({p for _, p in self.pages_on_row()}, {1})

    def test_right_to_left_the_next_page_comes_in_from_the_left(self):
        L = self.layer(**{"comics.direction": "rtl"})
        self.frame(L)
        L.go(1)
        for _ in range(4):
            self.frame(L)
        row = self.pages_on_row()
        new = [x for x, p in row if p == 1]
        self.assertTrue(new and max(new) < W * 0.6 and min(new) == 0, new[:3])     # the new page is on the left, growing

    def test_two_pages_slide_too(self):
        L = self.layer(size=(80, 90), count=8, **{"comics.layout": "double", "comics.cover": False})
        L.loader.wait_idle()
        self.frame(L)
        L.go(1)
        self.assertTrue(L.animating)
        for _ in range(60):
            self.frame(L)
            if not L.animating:
                break
        self.assertFalse(L.animating)
        self.assertEqual(L.index, 1)

    def test_a_turn_waits_for_a_page_that_is_not_here_yet_and_shows_the_old_one_meanwhile(self):
        L = self.layer()
        self.frame(L)
        real_get = L.loader.get
        L.loader.get = lambda i: None if i == 1 else real_get(i)                 # page 1 is slow to arrive
        L.go(1)
        offsets = []
        for _ in range(10):
            self.frame(L)
            offsets.append(L._glide.offset)
        self.assertEqual(len(set(offsets)), 1)                                    # nothing moves while it is awaited
        self.assertEqual({p for _, p in self.pages_on_row()}, {0})                # the old page stays, not "Loading…"
        L.loader.get = real_get                                                   # it arrives
        for _ in range(60):
            self.frame(L)
            if not L.animating:
                break
        self.assertEqual({p for _, p in self.pages_on_row()}, {1})                # and the slide goes on from where it stopped

    def test_a_page_that_never_arrives_gives_the_loading_screen_after_a_while(self):
        L = self.layer()
        self.frame(L)
        real_get = L.loader.get
        L.loader.get = lambda i: None if i == 1 else real_get(i)
        L.go(1)
        for _ in range(80):
            self.frame(L)                                                         # 1.3 s
        self.assertFalse(L.animating)

    def test_the_zoomed_page_slides_away_as_it_was_and_the_new_one_arrives_at_its_top(self):
        L = self.layer(size=(90, 160), **{"comics.zoom": "width", "pictures.zoom": "width"})
        L._apply_default_mode()
        self.frame(L)
        L.state.oy = -200                                                         # the reader had scrolled down the page
        self.frame(L)
        L.go(1)
        self.frame(L)
        self.assertIn(0, L._left)                                                 # the page leaving keeps where it was
        self.assertEqual(L._left[0].oy, -200)

    def test_a_page_that_is_not_ready_in_the_background_is_not_scaled_smoothly_on_the_drawing_thread_while_it_slides(self):
        L = self.layer(size=(1600, 900), **{"pictures.smooth": True})
        L._scaler.stop()                                                          # the background never delivers: nothing is warm
        self.frame(L)
        sizes = []
        real = pygame.transform.smoothscale
        pygame.transform.smoothscale = lambda surf, size, *a, **k: (sizes.append(surf.get_size()), real(surf, size, *a, **k))[1]
        self.addCleanup(setattr, pygame.transform, "smoothscale", real)
        L.go(1)
        moving = 0
        while L.animating:
            self.frame(L)
            if L.animating:                                                       # (the frame that ends the motion may take its time)
                moving += 1
                self.assertEqual(sizes, [], "the slide waited for a smooth scaling")   # quick scaling meanwhile: the motion never stops
        self.assertGreater(moving, 5)
        self.assertEqual({p for _, p in self.pages_on_row()}, {1})                # and the page is there at the end

    def test_the_smooth_version_replaces_the_quick_one_once_the_background_has_made_it(self):
        L = self.layer(size=(1600, 900), **{"pictures.smooth": True})
        self.frame(L)
        L._scaler.wait_idle()
        self.frame(L)                                                             # the neighbours are asked for…
        L._scaler.wait_idle()                                                     # …and made
        calls = []
        real = pygame.transform.smoothscale
        pygame.transform.smoothscale = lambda *a, **k: (calls.append(1), real(*a, **k))[1]
        self.addCleanup(setattr, pygame.transform, "smoothscale", real)
        L.go(1)
        while L.animating:
            self.frame(L)
        self.assertEqual(calls, [])                                               # the page arrived already scaled: nothing was scaled here
        self.assertEqual({p for _, p in self.pages_on_row()}, {1})

    def slow_background(self):
        """Make the background scaling wait until the test lets it go; returns the gate."""
        import threading
        from PIL import Image as PilImage
        gate = threading.Event()
        real = PilImage.Image.resize

        def slow(self_, *a, **k):
            gate.wait(5)
            return real(self_, *a, **k)
        PilImage.Image.resize = slow
        self.addCleanup(setattr, PilImage.Image, "resize", real)
        self.addCleanup(gate.set)
        return gate

    def test_when_the_motion_ends_before_the_smooth_picture_is_ready_nothing_stalls_and_it_is_swapped_in_later(self):
        L = self.layer(size=(1600, 900), **{"pictures.smooth": True})
        gate = self.slow_background()
        L.go(1)
        sizes = []
        real = pygame.transform.smoothscale
        pygame.transform.smoothscale = lambda surf, size, *a, **k: (sizes.append(size), real(surf, size, *a, **k))[1]
        self.addCleanup(setattr, pygame.transform, "smoothscale", real)
        while L.animating:
            self.frame(L)
        self.frame(L)                                                             # at rest, the smooth picture still being made
        self.assertEqual(sizes, [])                                               # nothing scaled smoothly here: no pause
        self.assertTrue(L.live)                                                   # the loop keeps drawing, to swap it in when it is there
        gate.set()
        L._scaler.wait_idle()
        self.frame(L)
        self.assertEqual(sizes, [])                                               # it arrived: picked up, still nothing scaled here
        self.assertFalse(L._rough)
        self.frame(L)
        self.assertFalse(L.live)                                                  # and the loop can rest

    def test_if_the_background_cannot_make_the_picture_the_loop_does_not_draw_forever(self):
        L = self.layer(size=(1600, 900), **{"pictures.smooth": True})
        L._scaler.stop()                                                          # (nothing is ever pending then)
        L.go(1)
        while L.animating:
            self.frame(L)
        for _ in range(3):
            self.frame(L)
        self.assertFalse(L.live)

    def test_a_strip_does_not_stall_at_the_end_of_its_glide_either(self):
        L = self.layer(size=(1000, 1500), count=8, **{"comics.layout": "scroll", "pictures.smooth": True})
        gate = self.slow_background()
        self.frame(L)
        sizes = []
        real = pygame.transform.smoothscale
        pygame.transform.smoothscale = lambda surf, size, *a, **k: (sizes.append(size), real(surf, size, *a, **k))[1]
        self.addCleanup(setattr, pygame.transform, "smoothscale", real)
        L.handle("viewer.pan_down")
        while L.animating:
            self.frame(L)
        self.frame(L)
        self.assertEqual(sizes, [])
        self.assertTrue(L.live)
        gate.set()
        L._scaler.wait_idle()
        self.frame(L)
        self.frame(L)
        self.assertFalse(L._rough)

    def test_a_still_screen_is_not_animating(self):
        L = self.layer()
        self.frame(L)
        self.assertFalse(L.animating)
        L.go(1)
        for _ in range(60):
            self.frame(L)
        self.assertFalse(L.animating)
        self.assertEqual(frame_rate([L]), IDLE_FPS)


class StripGlideTests(Reading):
    SIZE = (90, 160)                       # portrait pages in a vertical strip: each is 2276 px tall at the window's width

    def strip_layer(self, **over):
        L = self.layer(size=self.SIZE, count=8, **{"comics.layout": "scroll", **over})
        self.frame(L)
        return L

    def test_a_scroll_key_moves_the_reading_place_at_once_and_the_picture_follows(self):
        L = self.strip_layer()
        before = L.strip.position(W, H)
        L.handle("viewer.pan_down")
        moved = L.strip.position(W, H) - before
        self.assertGreater(moved, 100)                                            # the place is already there…
        self.assertAlmostEqual(L._lag.offset, moved)                              # …the picture trails by exactly that
        self.assertTrue(L.animating and L.live)
        shown = []
        for _ in range(60):
            self.frame(L)
            shown.append(L.strip.visible(W, H, L._lag.offset)[0][1])              # where the first page starts on screen
            if not L.animating:
                break
        self.assertFalse(L.animating)
        ys = [-y for y in shown]
        self.assertTrue(all(b >= a - 1e-9 for a, b in zip(ys, ys[1:])), ys)       # the content only moves up (down the strip)
        self.assertAlmostEqual(ys[-1], moved, delta=1)                            # and ends exactly where the place is

    def test_keys_held_down_glide_on_without_a_jump_and_end_exactly_where_they_led(self):
        L = self.strip_layer()
        shown, next_key, presses = [], self.clock.t, 0
        for _ in range(240):
            if presses < 24 and self.clock.t >= next_key:
                before = L.strip.position(W, H) - L._lag.offset
                L.handle("viewer.pan_down")
                presses += 1
                after = L.strip.position(W, H) - L._lag.offset
                self.assertAlmostEqual(before, after, places=6)                   # the key itself moves nothing on screen
                next_key += 0.045                                                 # 22 a second: the keys' repeat
            self.frame(L)
            shown.append(L.strip.position(W, H) - L._lag.offset)
            if presses == 24 and not L.animating:
                break
        steps = [b - a for a, b in zip(shown, shown[1:])]
        self.assertTrue(all(s >= -1e-6 for s in steps))                          # never goes back
        step = H * 20 / 100
        self.assertLess(max(steps), 2 * step)                                     # no frame leaps by more than two keys' worth
        self.assertAlmostEqual(shown[-1], L.strip.position(W, H), delta=0.6)

    def test_the_whole_window_is_covered_by_pages_at_every_frame_of_a_scroll_no_dark_seam(self):
        L = self.layer(size=(90, 159), count=8, **{"comics.layout": "scroll"})     # a page is 2261.33 px: its end falls between two pixels
        self.frame(L)
        L.strip.scroll(L.strip.lengths(W, H)[0] - H // 2, W, H)                   # the seam between page 0 and page 1 is on screen
        self.frame(L)
        for press in range(6):
            L.handle("viewer.pan_down")
            for _ in range(4):
                self.frame(L)
                column = [tuple(self.surface.get_at((W // 2, y))[:3]) for y in range(90, H - 90)]     # between the bars
                dark = [i for i, rgb in enumerate(column) if self.which(rgb) is None]
                self.assertEqual(dark, [], f"dark pixels at rows {dark[:5]} (press {press})")

    def test_a_scroll_scales_nothing_after_the_first_frame(self):
        L = self.strip_layer(**{"pictures.smooth": True})
        calls = []
        real = pygame.transform.smoothscale
        pygame.transform.smoothscale = lambda *a, **k: (calls.append(a[1]), real(*a, **k))[1]
        self.addCleanup(setattr, pygame.transform, "smoothscale", real)
        self.frame(L)
        L._scaler.wait_idle()                                                     # the background has scaled the pages in view
        self.frame(L)
        L.handle("viewer.pan_down")
        calls.clear()
        for _ in range(30):
            self.frame(L)
        self.assertEqual(calls, [], calls)                                        # a frame of the scroll only copies what shows

    def test_a_page_coming_into_view_is_not_scaled_whole_on_the_drawing_thread(self):
        """Scaling a whole page takes a tenth of a second here: it is done in the background, the frame only scales what shows."""
        L = self.layer(size=(1000, 1500), count=8, **{"comics.layout": "scroll", "pictures.smooth": True})
        self.frame(L)
        sizes = []
        real = pygame.transform.smoothscale
        pygame.transform.smoothscale = lambda surf, size, *a, **k: (sizes.append(surf.get_width() * surf.get_height()), real(surf, size, *a, **k))[1]
        self.addCleanup(setattr, pygame.transform, "smoothscale", real)
        for _ in range(40):                                                       # scroll through three pages
            L.handle("viewer.pan_down")
            L.loader.wait_idle()
            for _ in range(3):
                self.frame(L)
        whole = 1000 * 1500
        self.assertLess(max(sizes, default=0), whole * 0.8)                       # never a whole page: only the part that shows

    def test_while_it_glides_a_page_not_made_yet_is_scaled_quickly_and_at_rest_smoothly(self):
        L = self.layer(size=(1000, 1500), count=8, **{"comics.layout": "scroll", "pictures.smooth": True})
        L._scaler.stop()                                                          # the background never delivers
        self.frame(L)
        sizes = []
        real = pygame.transform.smoothscale
        pygame.transform.smoothscale = lambda surf, size, *a, **k: (sizes.append(size), real(surf, size, *a, **k))[1]
        self.addCleanup(setattr, pygame.transform, "smoothscale", real)
        L.handle("viewer.pan_down")
        while L.animating:
            self.frame(L)
            if L.animating:
                self.assertEqual(sizes, [])                                       # moving: nothing smooth, the motion never stops
        self.frame(L)                                                             # at rest: the picture is made properly
        self.assertTrue(sizes)

    def test_the_page_beyond_the_ones_in_view_is_scaled_before_it_arrives(self):
        L = self.strip_layer()
        L.loader.wait_idle()
        self.frame(L)
        L._scaler.wait_idle()
        self.frame(L)
        shown = [i for i, *_ in L._visible()]
        ahead = shown[-1] + 1
        self.assertGreaterEqual(L._scaler.built, 1)
        self.assertTrue(any(key[0] == L.book.key(ahead) for key in L._scaler._done), shown)   # the next one is done already

    def test_closing_the_reader_stops_the_background_scaling(self):
        L = self.strip_layer()
        L.close()
        self.assertTrue(L._scaler._stop)

    def test_scrolling_past_the_end_makes_no_motion(self):
        L = self.strip_layer()
        L.strip.scroll(10 ** 7, W, H)
        L._lag.snap()
        L.handle("viewer.pan_down")
        self.assertFalse(L.animating)

    def test_zoom_does_not_animate_and_clears_what_trailed(self):
        L = self.strip_layer()
        L.handle("viewer.pan_down")
        self.assertTrue(L.animating)
        L.handle("viewer.zoom_in")
        self.assertFalse(L.animating)

    def test_a_far_jump_in_a_strip_is_not_animated(self):
        L = self.strip_layer()
        L.handle("viewer.pan_down")
        L.go_to_page(6)
        self.assertFalse(L.animating)

    def test_sideways_page_by_page_in_a_vertical_strip_glides_too(self):
        L = self.strip_layer()
        L.handle("viewer.pan_right")
        self.assertEqual(L.strip.page, 1)
        self.assertGreater(L._lag.offset, 1000)                                   # a whole page to cover
        for _ in range(80):
            self.frame(L)
        self.assertFalse(L.animating)

    def test_the_horizontal_strip_glides_the_same_way(self):
        L = self.layer(size=(160, 90), count=8, **{"comics.layout": "strip"})
        self.frame(L)
        L.handle("viewer.pan_right")
        self.assertTrue(L.animating)
        for _ in range(80):
            self.frame(L)
        self.assertFalse(L.animating)

    def test_with_the_setting_off_a_strip_jumps_as_before(self):
        L = self.strip_layer(**{"comics.smooth_scroll": False})
        L.handle("viewer.pan_down")
        self.assertFalse(L.animating)

    def test_the_speed_setting_changes_how_long_it_takes(self):
        durations = {}
        for speed in ("quick", "slow"):
            L = self.strip_layer(**{"comics.smooth_speed": speed})
            L.handle("viewer.pan_down")
            frames = 0
            while L.animating and frames < 200:
                self.frame(L)
                frames += 1
            durations[speed] = frames
        self.assertLess(durations["quick"] * 1.8, durations["slow"])

    def test_changing_the_layout_drops_any_motion(self):
        L = self.strip_layer()
        L.handle("viewer.pan_down")
        L.handle("comic.layout")
        self.assertFalse(L.animating)


class FrameRateTests(unittest.TestCase):
    def test_the_loop_draws_faster_only_while_the_top_layer_moves(self):
        class Layer:
            animating = False
        still, moving = Layer(), Layer()
        moving.animating = True
        self.assertEqual(frame_rate([]), IDLE_FPS)
        self.assertEqual(frame_rate([still]), IDLE_FPS)
        self.assertEqual(frame_rate([still, moving]), MOVING_FPS)
        self.assertEqual(frame_rate([moving, still]), IDLE_FPS)                   # a moving layer underneath does not count
        self.assertEqual(frame_rate([object()]), IDLE_FPS)                        # a layer that does not say: calm
        self.assertGreater(MOVING_FPS, IDLE_FPS)


if __name__ == "__main__":
    unittest.main()
