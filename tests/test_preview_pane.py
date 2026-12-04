"""The preview pane: text broken into lines (title, tags) and the picture filling the room above facts packed at the bottom."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys
from kurokkuwa_ui.views import PreviewView

SIZES = ((1280, 720, 295), (800, 480, 160), (720, 1280, 295))
TITLE = "A very long gallery title with many words in it so that one line of the preview pane can never hold all of it [English]"
FACTS = tuple((name, "value") for name in ("Category", "Rating", "Pages", "Language", "Uploader", "Size", "Posted"))
TAGS = ("artist: someone, another", "female: glasses, stockings, long hair, big breasts, sole female, schoolgirl uniform, x, y, z",
        "male: sole male")
RED = (230, 20, 20)
FIRST_VARIANT = next(iter(skin_class(skin_keys()[0]).variants))


def picture(w=200, h=300):
    s = pygame.Surface((w, h))
    s.fill(RED)
    return s


class PreviewCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((64, 64))

    def paint(self, key, variant, size, view):
        w, h, ppi = size
        surface = pygame.Surface((w, h))
        surface.fill((17, 18, 22))
        p = Painter(surface, make_skin(key, variant), make_metrics(w, h, ppi))
        rect = pygame.Rect(w * 62 // 100, 0, w - w * 62 // 100, h)
        p.skin.paint_preview(p, rect, view)
        return p, surface, rect

    def each(self):
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for size in SIZES:
                    with self.subTest(skin=key, variant=variant, size=size[:2]):
                        yield key, variant, size

    @staticmethod
    def red_box(surface, rect):
        xs, ys = [], []
        for y in range(rect.y, rect.bottom, 2):
            for x in range(rect.x, rect.right, 2):
                r, g, b = surface.get_at((x, y))[:3]
                if r > 200 and g < 60 and b < 60:
                    xs.append(x)
                    ys.append(y)
        return pygame.Rect(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)) if xs else None

    @staticmethod
    def ink_rows(surface, rect, x0=None):
        """The pixel rows of the pane where something other than the background (and the picture) is drawn."""
        rows = []
        for y in range(rect.y, rect.bottom):
            for x in range(rect.x + 2, rect.right - 2, 2):
                r, g, b = surface.get_at((x, y))[:3]
                if (r, g, b) != (17, 18, 22) and not (r > 200 and g < 60 and b < 60):
                    rows.append(y)
                    break
        return rows


class WrapTests(PreviewCase):
    def painter(self):
        return Painter(pygame.Surface((400, 300)), make_skin(skin_keys()[0], FIRST_VARIANT), make_metrics(400, 300, 160))

    def test_lines_fit_and_keep_every_word(self):
        p = self.painter()
        lines = p.wrap(TITLE, "body", 220, bold=True)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(p.text_w(line, "body", True) <= 220 for line in lines))
        self.assertEqual(" ".join(lines).split(), TITLE.split())

    def test_the_last_line_ends_with_an_ellipsis_when_text_remains(self):
        p = self.painter()
        lines = p.wrap(TITLE, "body", 220, 2, bold=True)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…"))
        self.assertTrue(all(p.text_w(line, "body", True) <= 220 for line in lines))

    def test_short_text_is_one_line_and_nothing_gives_no_line(self):
        p = self.painter()
        self.assertEqual(p.wrap("Short", "body", 220, 3), ["Short"])
        self.assertEqual(p.wrap("", "body", 220, 3), [])

    def test_text_without_spaces_is_cut_where_it_overflows(self):
        p = self.painter()
        title = "あいうえお" * 12
        lines = p.wrap(title, "body", 160, 3)
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(p.text_w(line, "body") <= 160 for line in lines))
        self.assertTrue(lines[-1].endswith("…"))


class FilledPreviewTests(PreviewCase):
    def view(self, **kw):
        base = dict(title=TITLE, info=FACTS, text=TAGS, image=picture(), title_lines=2, text_lines=2, fill=True)
        base.update(kw)
        return PreviewView("info", **base)

    def test_the_picture_fills_the_room_between_the_title_and_the_facts_at_the_bottom(self):
        for key, variant, size in self.each():
            p, s, rect = self.paint(key, variant, size, self.view())
            box = self.red_box(s, rect)
            self.assertIsNotNone(box)
            # as large as its aspect allows: it takes the width of the pane or the height that is left
            self.assertTrue(box.w >= (rect.w - 2 * p.m.px(p.skin.margin_u)) * 0.9 or box.h >= rect.h // 4, (box, rect))
            below = [y for y in self.ink_rows(s, rect) if y > box.bottom]
            self.assertTrue(below)                                                   # the facts are under the picture…
            self.assertGreater(max(below), rect.bottom - rect.h // 8)                # …packed against the bottom

    def test_the_title_takes_the_lines_it_is_given(self):
        for key, variant, size in self.each():
            heights = []
            for lines in (1, 3):
                p, s, rect = self.paint(key, variant, size, self.view(title_lines=lines, fill=False, image=None, info=(), text=()))
                rows = self.ink_rows(s, rect)
                heights.append(max(rows) - min(rows))
            self.assertGreater(heights[1], heights[0] * 1.6)                         # three lines against one

    def test_a_short_pane_drops_text_before_the_picture(self):
        p, s, rect = self.paint(skin_keys()[0], FIRST_VARIANT, (800, 480, 160), self.view())
        box = self.red_box(s, rect)
        self.assertGreaterEqual(box.h, rect.h // 4)

    def test_without_a_picture_the_note_is_shown_and_facts_stay_at_the_bottom(self):
        p, s, rect = self.paint(skin_keys()[0], FIRST_VARIANT, (1280, 720, 295),
                                self.view(image=None, note="Loading…"))
        self.assertGreater(max(self.ink_rows(s, rect)), rect.bottom - rect.h // 8)

    def test_the_default_view_is_unchanged_one_line_title_and_no_filling(self):
        v = PreviewView("info", TITLE)
        self.assertEqual((v.title_lines, v.text_lines, v.fill), (1, 1, False))
        for key, variant, size in self.each():
            p, s, rect = self.paint(key, variant, size, PreviewView("info", TITLE, info=FACTS, text=TAGS, image=picture()))
            self.assertIsNotNone(self.red_box(s, rect))


class HiddenTextTests(PreviewCase):
    """Text that is all-or-nothing: shown whole when it fits, else a short hint takes its place and the picture keeps its room."""
    def view(self, text, fill=True, **kw):
        return PreviewView("info", TITLE, info=FACTS, text=text, image=picture(), title_lines=2, fill=fill, text_all=True,
                           text_hint="12 tags  ·  press T", **kw)

    def test_text_that_does_not_fit_is_replaced_by_the_hint_and_the_picture_is_kept(self):
        many = tuple(f"group{i}: " + ", ".join(f"tag{i}{j}" for j in range(8)) for i in range(12))
        for key, variant, size in self.each():
            p, s, rect = self.paint(key, variant, size, self.view(many))
            kept = self.red_box(s, rect)
            p2, s2, rect2 = self.paint(key, variant, size, PreviewView("info", TITLE, info=FACTS, text=many, image=picture(),
                                                                     title_lines=2, fill=True))      # the same, never hidden
            self.assertGreaterEqual(kept.h + 4, self.red_box(s2, rect2).h)        # hiding the text never costs the picture room (±rounding)
            self.assertTrue([y for y in self.ink_rows(s, rect) if y > kept.bottom])      # and the hint, at least, is there

    def test_text_that_fits_is_shown_whole_and_no_hint_is_drawn(self):
        p, s, rect = self.paint(skin_keys()[0], FIRST_VARIANT, (1280, 720, 160), self.view(("female: glasses",)))
        p2, s2, rect2 = self.paint(skin_keys()[0], FIRST_VARIANT, (1280, 720, 160),
                                   PreviewView("info", TITLE, info=FACTS, text=("female: glasses",), image=picture(), title_lines=2, fill=True))
        self.assertEqual(pygame.image.tostring(s, "RGB"), pygame.image.tostring(s2, "RGB"))

    def test_without_the_hint_hidden_text_leaves_nothing(self):
        many = tuple(f"group{i}: x" for i in range(30))
        v = PreviewView("info", TITLE, info=FACTS, text=many, image=picture(), fill=True, text_all=True)
        p, s, rect = self.paint(skin_keys()[0], FIRST_VARIANT, (800, 480, 160), v)
        self.assertIsNotNone(self.red_box(s, rect))


class TailTests(PreviewCase):
    """A last line that is always kept, whatever room the text lines take."""
    def test_the_tail_is_drawn_under_the_text_and_the_text_gives_way_to_it(self):
        many = tuple(f"line {i}" for i in range(30))
        for key, variant, size in self.each():
            v = PreviewView("info", TITLE, info=FACTS, text=many, image=picture(), title_lines=2, fill=True, text_tail="+ 9 more tags  ·  press T")
            p, s, rect = self.paint(key, variant, size, v)
            kept = self.red_box(s, rect)
            self.assertIsNotNone(kept)
            self.assertGreater(max(self.ink_rows(s, rect)), rect.bottom - rect.h // 8)        # the last row of the pane is the tail

    def test_a_tail_alone_is_drawn_when_there_is_no_text(self):
        v = PreviewView("info", TITLE, info=(), text=(), image=picture(), fill=True, text_tail="+ 9 more tags  ·  press T")
        p, s, rect = self.paint(skin_keys()[0], FIRST_VARIANT, (1280, 720, 295), v)
        self.assertGreater(max(self.ink_rows(s, rect)), rect.bottom - rect.h // 8)


class PictureCacheTests(PreviewCase):
    def test_a_scaled_copy_keeps_its_picture_alive_so_its_id_cannot_be_reused(self):
        from kurokkuwa_ui import icons
        img = picture()
        icons.fitted(img, 50, 50)
        self.assertTrue(any(entry[0] is img for entry in icons._scaled.values()))

    def test_fitted_takes_the_whole_rectangle_as_far_as_the_aspect_allows(self):
        from kurokkuwa_ui.icons import fitted, scaled
        tall = fitted(picture(200, 300), 400, 600)
        self.assertEqual(tall.get_size(), (400, 600))
        self.assertEqual(fitted(picture(200, 300), 400, 300).get_size(), (200, 300))     # the height is the limit
        self.assertEqual(scaled(picture(200, 300), 100).get_size(), (67, 100))           # the icon fit is unchanged


if __name__ == "__main__":
    unittest.main()
