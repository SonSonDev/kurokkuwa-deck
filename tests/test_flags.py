"""The flags the program draws itself: known ones render at every size with the right colours, unknown ones give nothing."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_ui import flags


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


class StyleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    INK, BG, LINE = (166, 255, 192), (10, 12, 14), (60, 80, 70)

    def look(self, code="fr", style=None, focused=False, size=(30, 20)):
        return flags.styled_flag(code, *size, style or flags.FlagStyle(), self.INK, self.BG, self.LINE, focused)

    def test_no_saturation_gives_greys_and_full_saturation_keeps_the_colours(self):
        grey = self.look("fr", flags.FlagStyle(saturation=0.0, fade=0.0, edge=0.0, radius=0))
        for x, y in ((3, 10), (15, 10), (26, 10)):
            r, g, b = grey.get_at((x, y))[:3]
            self.assertLessEqual(max(r, g, b) - min(r, g, b), 2, (x, y))
        true = self.look("fr", flags.FlagStyle(saturation=1.0, fade=0.0, edge=0.0, radius=0))
        self.assertGreater(true.get_at((3, 10))[2], true.get_at((3, 10))[0] + 40)           # the blue band is blue

    def test_a_tint_pulls_the_flag_toward_the_skins_ink(self):
        plain = self.look("fr", flags.FlagStyle(tint=0.0, saturation=1.0, fade=0.0, edge=0.0, radius=0))
        mono = self.look("fr", flags.FlagStyle(tint=1.0, saturation=0.0, fade=0.0, edge=0.0, radius=0))
        r, g, b = mono.get_at((15, 10))[:3]                                                   # the white band: the ink itself
        self.assertTrue(g > r and g > 200, (r, g, b))                                         # green-ish, like the phosphor
        self.assertNotEqual(tuple(plain.get_at((15, 10))[:3]), (r, g, b))

    def test_fade_melts_the_flag_into_the_background_but_not_under_the_cursor(self):
        style = flags.FlagStyle(fade=0.6, edge=0.0, radius=0, saturation=1.0)
        quiet, loud = self.look("fr", style, focused=False), self.look("fr", style, focused=True)
        for q, l, bg in zip(quiet.get_at((26, 10))[:3], loud.get_at((26, 10))[:3], self.BG):
            self.assertLess(abs(q - bg), abs(l - bg))                                         # the quiet one is nearer the background

    def test_corners_are_rounded_and_the_edge_is_drawn_in_the_line_colour(self):
        s = self.look("pl", flags.FlagStyle(radius=2, edge=1.0, fade=0.0))
        self.assertEqual(s.get_at((0, 0))[3], 0)                                              # the corner is transparent
        self.assertEqual(s.get_at((29, 19))[3], 0)
        self.assertEqual(s.get_at((15, 10))[3], 255)
        self.assertEqual(tuple(s.get_at((15, 0))[:3]), self.LINE)                             # top edge, in the line colour
        square = self.look("pl", flags.FlagStyle(radius=0, edge=0.0, fade=0.0))
        self.assertEqual(square.get_at((0, 0))[3], 255)

    def test_the_label_follows_the_same_manner_and_unknown_flags_give_nothing(self):
        badge = flags.styled_badge("he", 30, 20, flags.FlagStyle(radius=2), self.INK, self.BG, self.LINE, False)
        self.assertEqual((badge.get_size(), badge.get_at((0, 0))[3]), ((30, 20), 0))
        self.assertIsNone(self.look("zz"))

    def test_every_skin_asks_for_a_discreet_flag_that_is_within_its_limits(self):
        from kurokkuwa_ui.skin import skin_class, skin_keys
        for key in skin_keys():
            st = skin_class(key).flag_style
            self.assertTrue(0.25 <= st.share <= 0.5, key)                                     # small, but a readable size
            for value in (st.saturation, st.tint, st.fade, st.edge):
                self.assertTrue(0.0 <= value <= 1.0, key)
            self.assertTrue(0 <= st.radius <= 3, key)
        self.assertGreater(skin_class("phosphor").flag_style.tint, 0)                         # the terminal skin is monochrome

    def test_styled_surfaces_are_cached(self):
        self.assertIs(self.look("fr"), self.look("fr"))


if __name__ == "__main__":
    unittest.main()
