import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_ui import fonts
from kurokkuwa_ui.fonts import has_glyphs, is_wide, load_font, render_text, runs, text_width
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.skin import make_skin, skin_keys

HAS_CJK = any(os.path.isfile(p) for p in fonts._SYSTEM_CJK)
SAMPLES = {"japanese": "日本語かな", "simplified": "你好，世界，这是测试", "traditional": "這是一個測試", "korean": "안녕하세요"}


class WideTests(unittest.TestCase):
    def test_which_characters_need_the_fallback(self):
        self.assertTrue(all(is_wide(c) for c in "日本語こんにちはカタカナ한글，"))
        self.assertFalse(any(is_wide(c) for c in "abc é…·—↑↓ 123"))

    def test_plain_text_is_one_run_in_the_normal_font(self):
        pygame.font.init()
        font = load_font("plex-sans", False, 20)
        self.assertEqual(runs(font, "Hello é"), [(font, "Hello é")])
        self.assertEqual(text_width(font, "Hello é"), font.size("Hello é")[0])


@unittest.skipUnless(HAS_CJK, "no system font with Japanese glyphs")
class JapaneseTests(unittest.TestCase):
    def setUp(self):
        pygame.font.init()
        self.font = load_font("plex-sans", False, 24)

    def test_the_bundled_font_has_no_japanese_but_the_fallback_draws_it(self):
        self.assertFalse(has_glyphs(self.font, "日本語"))
        pieces = runs(self.font, "abc日本語def")
        self.assertEqual([t for _, t in pieces], ["abc", "日本語", "def"])
        self.assertTrue(has_glyphs(pieces[1][0], "日本語"))

    def test_width_and_rendering_agree_and_are_not_blank(self):
        text = "メモ: 買い物リスト"
        img = render_text(self.font, text, (255, 255, 255))
        self.assertEqual(img.get_width(), text_width(self.font, text))
        self.assertGreater(text_width(self.font, "日本語"), text_width(self.font, "abc"))
        self.assertTrue(any(img.get_at((x, y))[3] > 0 for x in range(img.get_width()) for y in range(img.get_height())))

    def test_text_made_only_of_wide_characters_is_drawn_with_the_fallback(self):
        img = render_text(self.font, "日本語", (255, 255, 255))
        tofu = render_text(self.font, "\ufdd0\ufdd0\ufdd0", (255, 255, 255))   # what the bundled font draws for a missing glyph
        self.assertNotEqual(pygame.image.tostring(img, "RGBA"), pygame.image.tostring(tofu, "RGBA"))
        self.assertEqual(img.get_width(), text_width(self.font, "日本語"))

    def test_each_script_is_drawn_by_a_font_that_has_it(self):
        """No single system font has everything: Droid lacks hangul. Scripts nobody installed a font for are skipped, not failed."""
        for name, text in SAMPLES.items():
            covered = any(has_glyphs(f, text) for f in fonts._cjk_fonts(24))
            if not covered:
                continue
            for char in text:
                if is_wide(char):
                    self.assertTrue(has_glyphs(fonts._font_for(24, char), char), f"{name}: {char}")
            self.assertTrue(all(is_wide(c) or c.isspace() for c in "안녕하세요ᄀ"))

    def test_every_skin_draws_and_shortens_japanese_text(self):
        for key in skin_keys():
            surface = pygame.Surface((600, 100))
            p = Painter(surface, make_skin(key, None), make_metrics(600, 100, 160))
            rect = p.text("日本語のとても長いファイル名はここで切られる.txt", "body", (255, 255, 255), (4, 4), max_w=200)
            self.assertLessEqual(rect.w, 200, key)
            self.assertGreater(rect.w, 20, key)


if __name__ == "__main__":
    unittest.main()
