"""File icons: every id is drawn in every skin and variant at every size, nothing is blank or repeated, small sizes draw nothing."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_media.file_icons import FILES, ICON_IDS, PLACES
from kurokkuwa_ui import iconshapes as shapes
from kurokkuwa_ui.fileicons import DIM, MIN_PX, STYLES, IconColors, icon_surface, skin_icon, style_of
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys

SIZES = (14, 16, 24, 32, 48, 72, 96)
WHITE, BLACK, RED = (255, 255, 255), (0, 0, 0), (255, 0, 0)
COLORS = IconColors(ink=WHITE, accent=RED, paper=BLACK, on_accent=BLACK)


def lit(surface):
    return sum(1 for x in range(surface.get_width()) for y in range(surface.get_height()) if surface.get_at((x, y)).a > 0)


class Drawings(unittest.TestCase):
    def test_every_id_has_its_drawings(self):
        self.assertEqual(set(FILES) - set(shapes.SYMBOLS), set())
        self.assertEqual(set(FILES) - set(shapes.CODES), set())
        self.assertEqual({"open"} | set(shapes.FOLDER_SYMBOLS) | set(shapes.PLACES), set(ICON_IDS) - set(FILES))
        self.assertEqual(set(shapes.SYMBOL_BITS) | {"unknown"}, set(FILES))
        self.assertEqual(set(shapes.MINI_BITS), set(shapes.FOLDER_SYMBOLS) - {"dir", "hidden"})
        self.assertEqual(set(shapes.PLACE_BITS), set(shapes.PLACES))

    def test_bitmaps_are_rectangles_of_the_expected_size(self):
        for name, table, size in (("symbols", shapes.SYMBOL_BITS, (8, 8)), ("minis", shapes.MINI_BITS, (6, 6))):
            for key, rows in table.items():
                self.assertEqual((len(rows[0]), len(rows)), size, f"{name} {key}")
                self.assertEqual({len(r) for r in rows}, {size[0]}, f"{name} {key}")
        for rows in (shapes.FOLDER_BITS, shapes.OPEN_FOLDER_BITS):
            self.assertEqual({len(r) for r in rows}, {16})


class EverySkin(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    def skins(self):
        for key in skin_keys():
            for variant in skin_class(key).variants:
                yield key, variant, make_skin(key, variant)

    def test_all_ids_draw_at_every_size_in_every_skin_and_variant(self):
        for key, variant, skin in self.skins():
            for icon_id in ICON_IDS:
                for px in SIZES:
                    s = skin_icon(skin, icon_id, px)
                    if style_of(skin) == "pix" and px < 16:
                        self.assertIsNone(s)
                        continue
                    self.assertIsNotNone(s, (key, variant, icon_id, px))
                    self.assertGreater(lit(s), 0, f"blank: {key}/{variant} {icon_id} {px}")
                    if style_of(skin) == "pix":
                        self.assertEqual((s.get_width() % 16, s.get_width() == s.get_height(), s.get_width() <= px), (0, True, True))
                    else:
                        self.assertEqual(s.get_size(), (px, px))

    def test_too_small_for_an_icon_draws_nothing(self):
        for _, _, skin in self.skins():
            self.assertIsNone(skin_icon(skin, "dir", MIN_PX - 1))
            self.assertIsNotNone(skin_icon(skin, "dir", 16))

    def test_no_two_ids_look_the_same_in_a_skin(self):
        for key in skin_keys():
            skin = make_skin(key, next(iter(skin_class(key).variants)))
            seen = {}
            for icon_id in ICON_IDS:
                pixels = pygame.image.tostring(skin_icon(skin, icon_id, 96), "RGBA")
                self.assertNotIn(pixels, seen, f"{key}: {icon_id} looks like {seen.get(pixels)}")
                seen[pixels] = icon_id

    def test_the_writings_differ_and_every_skin_names_one(self):
        self.assertEqual({style_of(make_skin(k, next(iter(skin_class(k).variants)))) for k in skin_keys()} - set(STYLES), set())
        first = {s: pygame.image.tostring(icon_surface(s, "audio", 48, COLORS), "RGBA") for s in STYLES}
        self.assertEqual(len(set(first.values())), len(STYLES))


class Details(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    def test_an_unknown_id_draws_the_neutral_page_and_the_surface_is_cached(self):
        for style in STYLES:
            a, b = icon_surface(style, "nothing-like-it", 48, COLORS), icon_surface(style, "unknown", 48, COLORS)
            self.assertEqual(pygame.image.tostring(a, "RGBA"), pygame.image.tostring(b, "RGBA"), style)
            self.assertIs(icon_surface(style, "audio", 48, COLORS), icon_surface(style, "audio", 48, COLORS))

    def test_a_dimmed_icon_is_fainter_and_the_cached_one_is_untouched(self):
        for style in STYLES:
            full, dim = icon_surface(style, "audio", 48, COLORS), icon_surface(style, "audio", 48, COLORS, dim=True)
            top = lambda s: max(s.get_at((x, y)).a for x in range(48) for y in range(48))
            self.assertEqual(top(full), 255)
            self.assertLessEqual(abs(top(dim) - round(255 * DIM)), 2)
            self.assertEqual(top(icon_surface(style, "audio", 48, COLORS)), 255)

    def test_colours_are_those_asked_for(self):
        for style in STYLES:
            s = icon_surface(style, "dir", 48, IconColors(ink=(10, 200, 30), accent=(10, 200, 30), paper=BLACK, on_accent=BLACK))
            colours = {tuple(s.get_at((x, y)))[:3] for x in range(s.get_width()) for y in range(s.get_height()) if s.get_at((x, y)).a > 200}
            self.assertIn((10, 200, 30), colours, style)

    def test_places_are_not_files(self):
        self.assertEqual(set(PLACES) & set(FILES), set())


if __name__ == "__main__":
    unittest.main()
