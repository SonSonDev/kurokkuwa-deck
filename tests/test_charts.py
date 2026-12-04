"""Chart arithmetic (pure) and the chart / stat hooks every skin inherits (checked on every skin and variant)."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core.chartmath import downsample, format_elapsed, nice_range, nice_step, ticks, time_step
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys
from kurokkuwa_ui.views import ChartSeries, ChartView, StatView

SIZES = ((1280, 720, 295), (720, 1280, 295), (800, 480, 160), (320, 240, 96))


class ChartMathTests(unittest.TestCase):
    def test_nice_range_widens_and_is_never_empty(self):
        lo, hi, step = nice_range(3312, 4187)
        self.assertLessEqual(lo, 3312)
        self.assertGreaterEqual(hi, 4187)
        self.assertAlmostEqual(lo % step, 0)
        lo, hi, _ = nice_range(5, 5)
        self.assertLess(lo, hi)

    def test_ticks_are_inside_and_evenly_spaced(self):
        t = ticks(0, 100, nice_step(100))
        self.assertEqual(t[0], 0)
        self.assertEqual(t[-1], 100)
        self.assertEqual(len({round(b - a, 6) for a, b in zip(t, t[1:])}), 1)

    def test_time_step_and_labels(self):
        self.assertEqual(time_step(60), 10.0)
        self.assertEqual(time_step(3 * 3600), 1800.0)
        self.assertEqual([format_elapsed(s) for s in (45, 60, 125, 3600, 5400, 90000)], ["45s", "1m", "2m05", "1h", "1h30", "1d1h"])
        self.assertEqual(format_elapsed(-30), "-30s")

    def test_downsample_keeps_peaks_and_bounds_size(self):
        xs = list(range(10000))
        ys = [0.0] * 10000
        ys[4321] = 99.0   # one spike must survive
        ys[777] = -50.0
        out = downsample(xs, ys, 100)
        self.assertLessEqual(len(out), 200)
        self.assertIn((4321, 99.0), out)
        self.assertIn((777, -50.0), out)
        self.assertEqual([x for x, _ in out], sorted(x for x, _ in out))

    def test_downsample_short_series_is_untouched(self):
        self.assertEqual(downsample([1, 2, 3], [4, 5, 6], 100), [(1, 4), (2, 5), (3, 6)])
        self.assertEqual(downsample([], [], 10), [])


def chart(points=True, **kw):
    pts = tuple((float(i), 3.3 + i / 100) for i in range(100)) if points else ()
    base = dict(title="Battery voltage", series=(ChartSeries("Voltage", pts, 0, "V"), ChartSeries("Other", pts, 1, "V")),
                x_range=(0, 99), y_range=(3.3, 4.3), x_ticks=((0, "0s"), (50, "50s")), y_ticks=((3.5, "3.5"), (4.0, "4.0")),
                cursor_x=40.0, readout=("3.70 V", "15:26:01"), markers=((99, "CUT"),), references=((3.4, "min 3.3 V"),))
    base.update(kw)
    return ChartView(**base)


class ChartContract(unittest.TestCase):
    def for_each(self, check):
        for key in skin_keys():
            for variant in skin_class(key).variants:
                with self.subTest(skin=key, variant=variant):
                    check(make_skin(key, variant))

    def painter(self, skin, w, h, ppi):
        surface = pygame.Surface((w, h))
        return Painter(surface, skin, make_metrics(w, h, ppi)), surface

    def test_chart_draws_at_every_size_even_empty_or_degenerate(self):
        def check(skin):
            for w, h, ppi in SIZES:
                p, surface = self.painter(skin, w, h, ppi)
                skin.paint_background(p)
                before = pygame.image.tostring(surface, "RGB")
                rect = pygame.Rect(0, 0, w, h)
                skin.paint_chart(p, rect, chart())
                self.assertNotEqual(before, pygame.image.tostring(surface, "RGB"), f"{w}x{h}: nothing drawn")
                skin.paint_chart(p, rect, chart(points=False))                       # no data
                skin.paint_chart(p, rect, chart(x_range=(5, 5), y_range=(1, 1)))     # zero-size ranges
                skin.paint_chart(p, rect, chart(cursor_x=None, readout=(), markers=(), references=()))
                skin.paint_chart(p, pygame.Rect(0, 0, 20, 20), chart())              # tiny rectangle
        self.for_each(check)

    def test_chart_line_uses_the_series_colour_not_the_background(self):
        def check(skin):
            p, surface = self.painter(skin, 1280, 720, 295)
            skin.paint_background(p)
            skin.paint_chart(p, pygame.Rect(0, 0, 1280, 720), chart())
            colors = {tuple(surface.get_at((x, y)))[:3] for x in range(0, 1280, 3) for y in range(0, 720, 3)}
            self.assertIn(tuple(skin.palette.accent), colors)
        self.for_each(check)

    def test_stat_tiles_show_focus_and_stay_inside_their_rect(self):
        def check(skin):
            p, surface = self.painter(skin, 1280, 720, 295)
            rect = pygame.Rect(100, 100, 260, 140)
            skin.paint_background(p)
            skin.paint_stat(p, rect, StatView("Battery", "3.91", "V", "75 %  ·  discharging"))
            plain = pygame.image.tostring(surface, "RGB")
            skin.paint_stat(p, rect, StatView("Battery", "3.91", "V", "75 %  ·  discharging", focused=True))
            self.assertNotEqual(plain, pygame.image.tostring(surface, "RGB"), "focus must show")
            skin.paint_background(p)
            skin.paint_stat(p, rect, StatView("A very long label " * 6, "123456789.123456", "mW", "long " * 40, level="alert"))
            outside = [(x, y) for x in (50, 700) for y in (50, 300)]
            self.assertTrue(all(tuple(surface.get_at(pt))[:3] == tuple(skin.palette.bg) for pt in outside))
            skin.paint_stat(p, pygame.Rect(0, 0, 30, 30), StatView("x", "1"))  # tiny tile must not raise
        self.for_each(check)


if __name__ == "__main__":
    unittest.main()
