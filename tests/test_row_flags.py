"""A flag at the end of a list row, in every skin and size: seen, not covering the text, the row still looking like a row."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_ui import flags
from kurokkuwa_ui.itemview import _area, columns_for, draw_pane_items, flag_rect, flag_strip, paint_row
from kurokkuwa_ui.metrics import Viewport, make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys
from kurokkuwa_ui.views import RowView

SIZES = ((1280, 720, 295), (800, 480, 160), (720, 1280, 295))


def row(flag="", focused=False, name="A fairly long gallery title that needs room [English]"):
    return RowView(0, name, name, "", "Doujinshi", False, "32 p", "2026-11-28", "Doujinshi  ·  32 pages  ·  2026-11-28", focused, flag=flag)


class FlagCase(unittest.TestCase):
    """The painter and the loop over every skin and size, shared by the tests below."""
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


class RowFlagTests(FlagCase):
    def test_a_row_without_a_flag_is_painted_exactly_as_the_skin_does(self):
        for key, variant, size in self.each():
            p1, s1 = self.painter(key, variant, size)
            p2, s2 = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p1.skin.layout(p1.m, col_heads=True).row_h)
            paint_row(p1, rect, row(), columns_for(p1.m))
            p2.skin.paint_row(p2, rect, row(), columns_for(p2.m))
            self.assertEqual(pygame.image.tostring(s1, "RGB"), pygame.image.tostring(s2, "RGB"))

    def expected(self, p, s, rect, code, focused):
        """The flag as this skin draws it on this row: the same call, with the background read back from the row."""
        f = flag_rect(p, rect)
        pal = p.skin.palette
        background = tuple(s.get_at((f.right + 2, rect.y))[:3])
        return flags.styled_flag(code, f.w, f.h, p.skin.flag_style, tuple(pal.text[:3]), background, tuple(pal.line[:3]), focused), f

    def test_the_flag_is_drawn_at_the_end_of_the_row_in_the_skins_manner(self):
        for key, variant, size in self.each():
            for focused in (False, True):
                p, s = self.painter(key, variant, size)
                rect = pygame.Rect(0, 100, size[0], p.skin.layout(p.m, col_heads=True).row_h)
                paint_row(p, rect, row("jp", focused), columns_for(p.m))
                image, f = self.expected(p, s, rect, "jp", focused)
                self.assertTrue(rect.contains(f))
                self.assertLessEqual(f.h, round(rect.h * 0.5))                                   # discreet: at most half the row
                self.assertGreaterEqual(f.h, 8)                                                  # but readable
                for fx, fy in ((0.5, 0.5), (0.2, 0.2), (0.5, 0.2)):                              # the disc, a corner of white, the edge of the disc
                    x, y = int(f.w * fx), int(f.h * fy)
                    got = tuple(s.get_at((f.x + x, f.y + y))[:3])
                    self.assertEqual(got, tuple(image.get_at((x, y))[:3]), (fx, fy))

    def test_flags_are_softer_on_rows_that_are_not_under_the_cursor(self):
        for key, variant, size in self.each():
            p1, s1 = self.painter(key, variant, size)
            p2, s2 = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p1.skin.layout(p1.m, col_heads=True).row_h)
            paint_row(p1, rect, row("fr", False), columns_for(p1.m))
            paint_row(p2, rect, row("fr", True), columns_for(p2.m))
            f = flag_rect(p1, rect)
            blue = (f.x + f.w // 6, f.centery)                                                  # the blue band of France
            quiet = tuple(s1.get_at(blue)[:3])
            loud = tuple(s2.get_at(blue)[:3])
            self.assertNotEqual(quiet, loud)

    def test_the_text_keeps_its_room_the_flag_takes_it_from_the_row_not_from_on_top(self):
        for key, variant, size in self.each():
            p1, s1 = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p1.skin.layout(p1.m, col_heads=True).row_h)
            paint_row(p1, rect, row("fr"), columns_for(p1.m))
            f = flag_rect(p1, rect)
            p2, s2 = self.painter(key, variant, size)
            strip = flag_strip(p2, rect.h)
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
        from kurokkuwa_ui.itemview import NO_FLAG
        for key, variant, size in self.each():
            p1, s1 = self.painter(key, variant, size)
            p2, s2 = self.painter(key, variant, size)
            rect = pygame.Rect(0, 100, size[0], p1.skin.layout(p1.m, col_heads=True).row_h)
            paint_row(p1, rect, row("fr"), columns_for(p1.m))
            paint_row(p2, rect, row(NO_FLAG), columns_for(p2.m))
            f = flag_rect(p1, rect)
            left = pygame.Rect(0, 100, rect.w - flag_strip(p1, rect.h), rect.h)
            self.assertEqual(pygame.image.tostring(s1.subsurface(left), "RGB"), pygame.image.tostring(s2.subsurface(left), "RGB"))
            self.assertEqual(tuple(s2.get_at(f.center)[:3]), tuple(s2.get_at((f.right + 2, f.y))[:3]))      # nothing drawn in the flag's place

    def test_a_code_without_a_flag_becomes_a_label(self):
        p, s = self.painter("silkscreen", next(iter(skin_class("silkscreen").variants)), SIZES[0])
        rect = pygame.Rect(0, 100, SIZES[0][0], p.skin.layout(p.m, col_heads=True).row_h)
        paint_row(p, rect, row("he"), columns_for(p.m))
        f = flag_rect(p, rect)
        self.assertFalse(flags.has_flag("he"))
        background = tuple(s.get_at((f.right + 2, rect.y))[:3])
        pal = p.skin.palette
        plate = flags.styled_badge("he", f.w, f.h, p.skin.flag_style, tuple(pal.text[:3]), background, tuple(pal.line[:3]), False)
        self.assertEqual(tuple(s.get_at((f.x + 3, f.y + f.h // 2))[:3]), tuple(plate.get_at((3, f.h // 2))[:3]))      # the muted plate

    def test_a_row_at_the_edge_of_the_screen_does_not_crash(self):
        p, s = self.painter("swiss", next(iter(skin_class("swiss").variants)), SIZES[1])
        rect = pygame.Rect(0, s.get_height() - 3, SIZES[1][0], 40)                          # mostly below the surface
        paint_row(p, rect, row("us"), columns_for(p.m))


class ColumnsStayUnderTheirTitles(FlagCase):
    """A list with flags gives its column heads and its rows the same width, so the size and date columns stay under
    "Size" and "Date" (the flags sit in a strip of their own at the right end, under no title)."""
    def pane(self, key, variant, size, rows):
        p, s = self.painter(key, variant, size)
        w, h, _ = size
        rect = pygame.Rect(0, 60, w, h - 120)
        cols = columns_for(p.m)
        area, heads, row_h, tile = _area(p.skin, p.m, rect, "list", cols)
        draw_pane_items(p, rect, rows, Viewport(rows=len(rows), columns=1), "list", 0, len(rows), cols)
        return p, s, rect, cols, area, heads, row_h

    def test_the_heads_and_the_rows_are_laid_out_in_the_same_width(self):
        for key, variant, size in self.each():
            rows = [row("fr"), row("jp", focused=True), row("-"), row("")]                 # a flag, a flag, no flag but the room, no flag
            p, s, rect, cols, area, heads, row_h = self.pane(key, variant, size, rows)
            strip = flag_strip(p, row_h)
            if heads is not None:                                                         # compact rows have no column heads
                q, t = self.painter(key, variant, size)
                narrow = pygame.Rect(heads.x, heads.y, heads.w - strip, heads.h)
                q.skin.paint_col_heads(q, narrow, cols)
                self.assertEqual(pygame.image.tostring(s.subsurface(narrow), "RGB"), pygame.image.tostring(t.subsurface(narrow), "RGB"))
            for i, v in enumerate(rows):
                q, t = self.painter(key, variant, size)
                r = pygame.Rect(area.x, area.y + i * row_h, area.w - strip, row_h)
                q.skin.paint_row(q, r, RowView(**{**v.__dict__, "flag": ""}), cols)
                self.assertEqual(pygame.image.tostring(s.subsurface(r), "RGB"), pygame.image.tostring(t.subsurface(r), "RGB"), i)

    def test_the_flags_are_in_the_strip_under_no_title(self):
        for key, variant, size in self.each():
            p, s, rect, cols, area, heads, row_h = self.pane(key, variant, size, [row("jp")])
            f = flag_rect(p, pygame.Rect(area.x, area.y, area.w, row_h))
            self.assertGreaterEqual(f.x, rect.right - flag_strip(p, row_h))               # inside the strip
            self.assertLessEqual(f.right, rect.right)

    def test_a_list_with_no_flag_is_laid_out_as_before(self):
        for key, variant, size in self.each():
            p, s, rect, cols, area, heads, row_h = self.pane(key, variant, size, [row(""), row("")])
            q, t = self.painter(key, variant, size)
            if heads is not None:
                q.skin.paint_col_heads(q, heads, cols)
            for i in range(2):
                q.skin.paint_row(q, pygame.Rect(area.x, area.y + i * row_h, area.w, row_h), row(""), cols)
            self.assertEqual(pygame.image.tostring(s.subsurface(pygame.Rect(0, 60, size[0], 120)), "RGB"),
                             pygame.image.tostring(t.subsurface(pygame.Rect(0, 60, size[0], 120)), "RGB"))


if __name__ == "__main__":
    unittest.main()
