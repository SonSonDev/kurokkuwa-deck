"""A flag at the end of a list row, in every skin and size: seen, not covering the text, the row still looking like a row."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from zettai_ui import flags
from zettai_ui.itemview import FLAG_SHARE, columns_for, flag_rect, paint_row
from zettai_ui.metrics import make_metrics
from zettai_ui.painter import Painter
from zettai_ui.skin import make_skin, skin_class, skin_keys
from zettai_ui.views import RowView

SIZES = ((1280, 720, 295), (800, 480, 160), (720, 1280, 295))


def row(flag="", focused=False, name="A fairly long gallery title that needs room [English]"):
    return RowView(0, name, name, "", "Doujinshi", False, "32 p", "2026-11-28", "Doujinshi  ·  32 pages  ·  2026-11-28", focused, flag=flag)


class RowFlagTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    def painter(self, key, variant, size):
        w, h, ppi = size
        surface = pygame.Surface((w, h))
        surface.fill((17, 18, 22))
        return Painter(surface, make_skin(key, variant), make_metrics(w, h, ppi)), surface

    def each(self):
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for size in SIZES:
                    with self.subTest(skin=key, variant=variant, size=size[:2]):
                        yield key, variant, size

    def test_a_row_without_a_flag_is_painted_exactly_as_the_skin_does(self):
        for key, variant, size in self.each():
            p1, s1 = self.painter(key, variant, size)
            p2, s2 = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p1.skin.layout(p1.m, col_heads=True).row_h)
            paint_row(p1, rect, row(), columns_for(p1.m))
            p2.skin.paint_row(p2, rect, row(), columns_for(p2.m))
            self.assertEqual(pygame.image.tostring(s1, "RGB"), pygame.image.tostring(s2, "RGB"))

    def test_the_flag_is_drawn_at_the_end_of_the_row_and_is_seen(self):
        for key, variant, size in self.each():
            for focused in (False, True):
                p, s = self.painter(key, variant, size)
                rect = pygame.Rect(0, 100, size[0], p.skin.layout(p.m, col_heads=True).row_h)
                paint_row(p, rect, row("jp", focused), columns_for(p.m))
                f = flag_rect(p, rect)
                self.assertTrue(rect.contains(f))
                self.assertGreaterEqual(f.h, round(rect.h * FLAG_SHARE) - 1)                 # a clearly visible size
                centre = tuple(s.get_at(f.center)[:3])
                self.assertTrue(abs(centre[0] - 188) < 40 and centre[1] < 40, centre)          # the red disc of Japan
                corner = tuple(s.get_at((f.x + 3, f.y + 3))[:3])
                self.assertTrue(min(corner) > 200, corner)                                      # white around it

    def test_the_text_keeps_its_room_the_flag_takes_it_from_the_row_not_from_on_top(self):
        for key, variant, size in self.each():
            p1, s1 = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p1.skin.layout(p1.m, col_heads=True).row_h)
            paint_row(p1, rect, row("fr"), columns_for(p1.m))
            f = flag_rect(p1, rect)
            p2, s2 = self.painter(key, variant, size)
            strip = rect.right - (f.x - p2.m.px(8))
            p2.skin.paint_row(p2, pygame.Rect(rect.x, rect.y, rect.w - strip, rect.h), row(), columns_for(p2.m))
            left = pygame.Rect(0, 100, rect.w - strip, rect.h)
            self.assertEqual(pygame.image.tostring(s1.subsurface(left), "RGB"),
                             pygame.image.tostring(s2.subsurface(left), "RGB"))             # same row, laid out in what is left of it

    def test_the_background_and_the_hairline_go_on_under_the_flag(self):
        for key, variant, size in self.each():
            p, s = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p.skin.layout(p.m, col_heads=True).row_h)
            paint_row(p, rect, row("de", focused=True), columns_for(p.m))
            f = flag_rect(p, rect)
            above = tuple(s.get_at((f.right + 2, rect.y + 1))[:3])
            self.assertEqual(above, tuple(s.get_at((f.x - 40, rect.y + 1))[:3]))              # the focus colour continues to the edge

    def test_a_row_that_keeps_the_room_without_a_flag_lines_up_with_the_others(self):
        from zettai_ui.itemview import NO_FLAG
        for key, variant, size in self.each():
            p1, s1 = self.painter(key, variant, size)
            p2, s2 = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p1.skin.layout(p1.m, col_heads=True).row_h)
            paint_row(p1, rect, row("fr"), columns_for(p1.m))
            paint_row(p2, rect, row(NO_FLAG), columns_for(p2.m))
            f = flag_rect(p1, rect)
            left = pygame.Rect(0, 100, f.x - p1.m.px(8), rect.h)
            self.assertEqual(pygame.image.tostring(s1.subsurface(left), "RGB"), pygame.image.tostring(s2.subsurface(left), "RGB"))
            self.assertEqual(tuple(s2.get_at(f.center)[:3]), tuple(s2.get_at((f.right + 2, f.y))[:3]))      # nothing drawn in the flag's place

    def test_a_code_without_a_flag_becomes_a_label(self):
        p, s = self.painter("silkscreen", next(iter(skin_class("silkscreen").variants)), SIZES[0])
        rect = pygame.Rect(0, 100, SIZES[0][0], p.skin.layout(p.m, col_heads=True).row_h)
        paint_row(p, rect, row("he"), columns_for(p.m))
        f = flag_rect(p, rect)
        self.assertEqual(tuple(s.get_at((f.x + 3, f.y + f.h // 2))[:3]), (90, 96, 110))      # the neutral badge colour
        self.assertFalse(flags.has_flag("he"))

    def test_a_row_at_the_edge_of_the_screen_does_not_crash(self):
        p, s = self.painter("swiss", next(iter(skin_class("swiss").variants)), SIZES[1])
        rect = pygame.Rect(0, s.get_height() - 3, SIZES[1][0], 40)                          # mostly below the surface
        paint_row(p, rect, row("us"), columns_for(p.m))


if __name__ == "__main__":
    unittest.main()
