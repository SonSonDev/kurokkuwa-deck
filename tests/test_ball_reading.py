"""The ball in the comic reader: one roll turns one page in page by page reading, a strip or a zoomed page follows the ball
continuously. The ball's movements are fed through the engine exactly as the shell does; time is a fake clock."""
import os
import tempfile
import unittest
import zipfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core.trackball import (PAGE_DISTANCE, SCROLL_SPEED, PageGesture, TrackballConfig, TrackballEngine)
from kurokkuwa_media import comics as c
from kurokkuwa_media.comic_viewer import ComicViewerLayer
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys
from test_smooth_reading import COLORS, H, SETTINGS, W, png

READING = {**SETTINGS, "trackball.scroll_speed": "normal", "trackball.page_distance": "normal"}


class Engine(unittest.TestCase):
    def test_motion_gives_boosted_counts_after_the_dead_zone_and_keeps_the_main_direction(self):
        eng = TrackballEngine(TrackballConfig(acceleration="off", dead_zone=6))
        self.assertIsNone(eng.motion(0, 3, 1.0))                              # inside the dead zone
        got = [eng.motion(2, 10, 1.0 + i * 0.008) for i in range(1, 6)]
        self.assertTrue(all(g is not None for g in got))
        self.assertGreater(sum(g[1] for g in got), 40)
        self.assertEqual(got[-1][0], 0.0)                                     # the roll is vertical: sideways counts are dropped

    def test_motion_follows_the_settings_off_reversed_and_held_keys(self):
        self.assertIsNone(TrackballEngine(TrackballConfig(enabled=False)).motion(0, 30, 1.0))
        self.assertIsNone(TrackballEngine(TrackballConfig(activation="shift")).motion(0, 30, 1.0))
        eng = TrackballEngine(TrackballConfig(invert=True, acceleration="off"))
        self.assertLess(eng.motion(0, 30, 1.0)[1], 0)

    def test_a_roll_turns_one_page_and_the_ball_must_rest_before_another(self):
        g = PageGesture(distance=70, pause=0.25)
        t, turns = 0.0, []
        for _ in range(60):                                                   # a long continuous roll down
            t += 0.008
            turns.append(g.feed(0, 10, t))
        self.assertEqual([x for x in turns if x], [("y", 1)])
        self.assertIsNone(g.feed(0, 10, t + 0.1))                             # not rested yet
        t += 0.4
        self.assertEqual([g.feed(0, -40, t + i * 0.01) for i in range(3)], [None, ("y", -1), None])

    def test_the_main_direction_decides_the_axis_and_small_movements_turn_nothing(self):
        g = PageGesture(distance=70, pause=0.25)
        self.assertIsNone(g.feed(5, 30, 1.0))
        self.assertEqual(g.feed(-10, 50, 1.01), ("y", 1))
        g = PageGesture(distance=70, pause=0.25)
        self.assertEqual(g.feed(-90, 10, 5.0), ("x", -1))
        self.assertIsNone(PageGesture(distance=70).feed(0, 69, 1.0))


class Reading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.addCleanup(self._t.cleanup)
        self.now = 100.0
        key = skin_keys()[0]
        self.p = Painter(pygame.Surface((W, H)), make_skin(key, next(iter(skin_class(key).variants))), make_metrics(W, H, 160))

    def layer(self, size, count=12, **over):
        path = Path(self._t.name) / "book.cbz"
        with zipfile.ZipFile(path, "w") as z:
            for i in range(count):
                z.writestr(f"{i + 1:02d}.png", png(COLORS[i % len(COLORS)], size))
        layer = ComicViewerLayer(c.CbzSource(path), {**READING, **over}.get, None, None)
        layer._now = lambda: self.now
        self.addCleanup(layer.loader.stop)
        layer.loader.wait_idle()
        layer.draw(self.p)
        self.eng = TrackballEngine(TrackballConfig(acceleration="off"))
        return layer

    def roll(self, layer, dx=0, dy=0, counts=300, per_event=5, rest=0.5):
        """One roll of `counts` counts along an axis, event by event at 125 Hz, a frame drawn every 16 ms; then the ball rests."""
        n = counts // per_event
        for i in range(n):
            self.now += 0.008
            got = self.eng.motion(dx and per_event * (1 if dx > 0 else -1), dy and per_event * (1 if dy > 0 else -1), self.now)
            if got:
                layer.ball_motion(got[0], got[1], self.now)
            if i % 2:
                layer.loader.wait_idle()
                layer.draw(self.p)
        self.now += rest
        layer.loader.wait_idle()
        for _ in range(20):
            self.now += 1 / 60
            layer.draw(self.p)

    def test_in_page_by_page_reading_one_roll_turns_one_page_whatever_its_length(self):
        layer = self.layer((160, 90))
        self.roll(layer, dy=1, counts=120)
        self.assertEqual(layer._current_page(), 1)
        self.roll(layer, dy=1, counts=2000)
        self.assertEqual(layer._current_page(), 2)
        self.roll(layer, dy=-1, counts=200)
        self.assertEqual(layer._current_page(), 1)

    def test_a_tiny_roll_turns_nothing_and_the_distance_is_a_setting(self):
        layer = self.layer((160, 90))
        self.roll(layer, dy=1, counts=PAGE_DISTANCE["normal"] // 3)
        self.assertEqual(layer._current_page(), 0)
        layer = self.layer((160, 90), **{"trackball.page_distance": "long"})
        self.roll(layer, dy=1, counts=PAGE_DISTANCE["normal"] + 20)
        self.assertEqual(layer._current_page(), 0)                             # enough for normal, not for long

    def test_sideways_turns_pages_too_and_right_to_left_reverses_it(self):
        layer = self.layer((160, 90))
        self.roll(layer, dx=1, counts=200)
        self.assertEqual(layer._current_page(), 1)
        layer = self.layer((160, 90), **{"comics.direction": "rtl"})
        self.roll(layer, dx=1, counts=200)
        self.assertEqual(layer._current_page(), 0)                             # to the right is backwards in a right to left book
        self.roll(layer, dx=-1, counts=200)
        self.assertEqual(layer._current_page(), 1)

    def test_the_setting_that_turns_nothing_at_full_size_is_respected(self):
        layer = self.layer((160, 90), **{"pictures.ball": "pan"})
        self.roll(layer, dy=1, counts=300)
        self.assertEqual(layer._current_page(), 0)

    def test_a_zoomed_page_follows_the_ball_then_a_further_roll_at_the_edge_turns_the_page(self):
        layer = self.layer((160, 400), **{"comics.zoom": "width", "pictures.zoom": "width"})
        top = layer.state.oy
        self.roll(layer, dy=1, counts=100)
        self.assertLess(layer.state.oy, top)                                   # it moved with the ball
        moved = top - layer.state.oy
        self.assertAlmostEqual(moved, 100 * SCROLL_SPEED["normal"] * H / 100, delta=moved * 0.25)
        self.assertEqual(layer._current_page(), 0)
        self.roll(layer, dy=1, counts=1400, rest=0.6)                          # to the bottom, and on: the next page
        self.assertEqual(layer._current_page(), 1)

    def test_a_vertical_strip_scrolls_in_proportion_to_the_roll_and_the_speed_is_a_setting(self):
        layer = self.layer((160, 400), **{"comics.layout": "scroll"})
        before = layer.strip.position(W, H)
        self.roll(layer, dy=1, counts=100)
        short = layer.strip.position(W, H) - before
        self.roll(layer, dy=1, counts=200)
        longer = layer.strip.position(W, H) - before - short
        self.assertGreater(short, 150)
        self.assertAlmostEqual(longer / short, 2.0, delta=0.5)                 # twice the roll, about twice the distance
        fast = self.layer((160, 400), **{"comics.layout": "scroll", "trackball.scroll_speed": "fast"})
        start = fast.strip.position(W, H)
        self.roll(fast, dy=1, counts=100)
        self.assertGreater(fast.strip.position(W, H) - start, short * 1.4)
        self.roll(fast, dy=-1, counts=300)
        self.assertEqual(fast.strip.position(W, H), 0)                         # back to the top, stopped there

    def test_a_horizontal_strip_follows_either_direction_and_right_to_left_runs_the_other_way(self):
        layer = self.layer((160, 90), **{"comics.layout": "strip"})
        self.roll(layer, dx=1, counts=200)
        forward = layer.strip.position(W, H)
        self.assertGreater(forward, 300)
        self.roll(layer, dy=1, counts=100)                                     # a vertical roll scrolls it too
        self.assertGreater(layer.strip.position(W, H), forward)
        rtl = self.layer((160, 90), **{"comics.layout": "strip", "comics.direction": "rtl"})
        self.roll(rtl, dx=1, counts=200)
        self.assertEqual(rtl.strip.position(W, H), 0)                          # right is backwards: already at the start
        self.roll(rtl, dx=-1, counts=200)
        self.assertGreater(rtl.strip.position(W, H), 300)


if __name__ == "__main__":
    unittest.main()
