"""Icons in list rows and tiles: the first column holds them, the badge replaces the mark column, small rows draw none."""
import os
import unittest
from dataclasses import replace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_files.browser_screen import row_view
from kurokkuwa_files.listing import Entry
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_keys
from kurokkuwa_ui.views import Columns

COLS = Columns(size=True, date=True, kind=False, compact=False)


def entry(name, is_dir=False, link=False):
    return Entry(name, "/x/" + name, is_dir, link, 0, 0.0, "dir" if is_dir else "file")


class RowIcons(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        self.screen = pygame.display.set_mode((1920, 1080))

    def skins(self):
        return [make_skin(k, None) for k in skin_keys()]

    def test_row_view_names_the_icon_only_when_asked(self):
        self.assertEqual(row_view(0, entry("a.mp3"), False, False, icons=True).icon_id, "audio")
        self.assertEqual(row_view(0, entry("a.mp3"), False, False).icon_id, "")
        self.assertEqual(row_view(0, entry("d", True), False, False, icons=True).icon_id, "dir")
        self.assertTrue(row_view(0, entry(".x", link=True), False, False, icons=True).link)
        self.assertTrue(row_view(0, entry(".x"), False, False).hidden)

    def test_icons_widen_the_first_column_and_paint_something(self):
        for skin in self.skins():
            p = Painter(self.screen, skin, make_metrics(1280, 720, 295))
            rect = pygame.Rect(0, 0, 700, skin.layout(p.m).row_h)
            on, off = replace(COLS, icons=True), COLS
            self.assertGreater(skin._cols(p, rect, on)[0][1], skin._cols(p, rect, off)[0][1], skin.key)
            before = {}
            for name, cols in (("on", on), ("off", off)):
                self.screen.fill((0, 0, 0))
                skin.paint_row(p, rect, row_view(0, entry("a.mp3"), False, False, icons=cols.icons), cols)
                before[name] = pygame.image.tostring(self.screen, "RGB")
            self.assertNotEqual(before["on"], before["off"], skin.key)

    def test_a_row_too_low_for_an_icon_keeps_its_column(self):
        for skin in self.skins():
            p = Painter(self.screen, skin, make_metrics(1920, 1080, 30))      # a huge, low-density screen: rows of a few pixels
            rect = pygame.Rect(0, 0, 700, skin.layout(p.m).row_h)
            self.assertEqual(skin._cols(p, rect, replace(COLS, icons=True)), skin._cols(p, rect, COLS), skin.key)


if __name__ == "__main__":
    unittest.main()


class PreviewIcon(unittest.TestCase):
    def test_the_icon_of_a_title_stays_within_its_line(self):
        from kurokkuwa_ui.skins._icons import title_icon
        pygame.display.init()
        pygame.font.init()
        screen = pygame.display.set_mode((1280, 720))
        for key in skin_keys():
            skin = make_skin(key, None)
            for ppi in (295, 150, 60):
                p = Painter(screen, skin, make_metrics(1280, 720, ppi))
                inner = pygame.Rect(50, 50, 500, 300)
                screen.fill((0, 0, 0))
                rest = title_icon(skin, p, "pdf", inner)
                lit = [(x, y) for x in range(50, 50 + 200) for y in range(50, 350) if screen.get_at((x, y))[:3] != (0, 0, 0)]
                if rest == inner:
                    self.assertEqual(lit, [], key)
                    continue
                self.assertLessEqual(max(y for _, y in lit), 50 + p.line_h("body"), (key, ppi))
                self.assertGreater(rest.x, inner.x)
