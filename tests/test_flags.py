"""The flags the program draws itself: known ones render at every size with the right colours, unknown ones give nothing."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from zettai_ui import flags


def at(surface, fx, fy):
    w, h = surface.get_size()
    return tuple(surface.get_at((min(w - 1, int(w * fx)), min(h - 1, int(h * fy))))[:3])


def near(a, b, tol=40):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


class FlagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    def test_every_flag_renders_at_every_size_without_error(self):
        for code in flags.FLAGS:
            for size in ((12, 8), (24, 16), (36, 24), (54, 36), (90, 60)):
                s = flags.flag_surface(code, *size)
                self.assertIsNotNone(s, (code, size))
                self.assertEqual(s.get_size(), size)

    def test_the_colours_are_right_where_it_matters(self):
        jp = flags.flag_surface("jp", 90, 60)
        self.assertTrue(near(at(jp, 0.5, 0.5), (188, 0, 45)) and near(at(jp, 0.15, 0.2), (255, 255, 255)))     # red disc on white
        fr = flags.flag_surface("fr", 90, 60)
        self.assertTrue(near(at(fr, 0.2, 0.5), (0, 85, 164)) and near(at(fr, 0.5, 0.5), (255, 255, 255)) and near(at(fr, 0.8, 0.5), (239, 65, 53)))
        de = flags.flag_surface("de", 90, 60)
        self.assertTrue(near(at(de, 0.5, 0.15), (20, 20, 20)) and near(at(de, 0.5, 0.5), (221, 0, 0)) and near(at(de, 0.5, 0.85), (255, 206, 0)))
        it = flags.flag_surface("it", 90, 60)
        self.assertTrue(near(at(it, 0.2, 0.5), (0, 146, 70)) and near(at(it, 0.8, 0.5), (206, 43, 55)))
        gb = flags.flag_surface("gb", 90, 60)
        self.assertTrue(near(at(gb, 0.5, 0.5), (200, 16, 46)) and near(at(gb, 0.5, 0.1), (200, 16, 46)))     # the red cross
        cn = flags.flag_surface("cn", 90, 60)
        self.assertTrue(near(at(cn, 0.8, 0.8), (222, 41, 16)) and near(at(cn, 0.17, 0.3), (252, 209, 22)))     # red field, yellow star
        es = flags.flag_surface("es", 90, 60)
        self.assertTrue(near(at(es, 0.5, 0.5), (241, 191, 0)) and near(at(es, 0.5, 0.05), (170, 21, 27)))      # the yellow band is twice as tall
        kr = flags.flag_surface("kr", 90, 60)
        self.assertTrue(near(at(kr, 0.5, 0.4), (205, 46, 58)) and near(at(kr, 0.5, 0.6), (0, 71, 160)))        # red above, blue below

    def test_a_thin_dark_edge_shows_a_white_flag_on_a_white_row(self):
        pl = flags.flag_surface("pl", 36, 24)
        self.assertEqual(tuple(pl.get_at((0, 0))[:3]), (60, 60, 60))
        self.assertEqual(tuple(pl.get_at((35, 23))[:3]), (60, 60, 60))

    def test_unknown_codes_and_absurd_sizes_give_nothing(self):
        self.assertIsNone(flags.flag_surface("zz", 36, 24))
        self.assertIsNone(flags.flag_surface("jp", 2, 2))
        self.assertFalse(flags.has_flag("xx"))
        self.assertTrue(flags.has_flag("JP"))                                   # case does not matter
        self.assertIsNotNone(flags.flag_surface("JP", 36, 24))

    def test_surfaces_are_cached(self):
        self.assertIs(flags.flag_surface("fr", 36, 24), flags.flag_surface("fr", 36, 24))
        self.assertIs(flags.badge_surface("HE", 36, 24), flags.badge_surface("HE", 36, 24))

    def test_the_neutral_badge_carries_its_letters(self):
        b = flags.badge_surface("he", 36, 24)
        self.assertEqual(b.get_size(), (36, 24))
        bright = sum(1 for x in range(36) for y in range(24) if sum(b.get_at((x, y))[:3]) > 600)
        self.assertGreater(bright, 5)                                           # some light pixels: the letters


if __name__ == "__main__":
    unittest.main()
