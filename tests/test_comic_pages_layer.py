import os
import tempfile
import time
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
from PIL import Image

from kurokkuwa_media import comic_edit as edit
from kurokkuwa_media.comic_pages_layer import PageGridLayer, PageGridServices
from kurokkuwa_media.comics import CbzSource
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys


def png(n: int) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (60, 90), (n * 20 % 256, 80, 160)).save(buf, "PNG")
    return buf.getvalue()


class Host:
    def __init__(self):
        self.pushed = []

    def push(self, layer):
        self.pushed.append(layer)


class GridCase(unittest.TestCase):
    PAGES = 8

    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.addCleanup(self._t.cleanup)
        self.path = self.r / "book.cbz"
        with zipfile.ZipFile(self.path, "w") as z:
            for i in range(1, self.PAGES + 1):
                z.writestr(f"p{i:02d}.png", png(i))
        self.settings = {"comics_library.confirm": True, "comics_library.backup": False}
        self.host, self.notes, self.went, self.removed = Host(), [], [], []
        pygame.display.set_mode((64, 64))
        self.layer = self.make()

    def make(self, current=0):
        book = CbzSource(self.path)
        layer = PageGridLayer(book, current, PageGridServices(
            self.settings.get, self.settings.__setitem__, self.notes.append, self.host, self.went.append, lambda res, page: self.removed.append((res, page))))
        self.addCleanup(layer._release)
        return layer

    def press(self, *actions):
        return [self.layer.handle(a) for a in actions][-1]

    def confirm(self, index):
        """Answer the confirmation dialog the grid pushed: 0 cancels, 1 removes."""
        dialog = self.host.pushed.pop()
        dialog.cursor = index
        dialog.handle("ui.confirm")

    def settle(self, timeout=5.0):
        painter = Painter(pygame.Surface((800, 480)), make_skin(skin_keys()[0], None), make_metrics(800, 480, 160))
        end = time.time() + timeout
        while not self.layer.closed and time.time() < end:
            self.layer.draw(painter)
            time.sleep(0.01)


class Selecting(GridCase):
    def test_space_selects_and_moves_on(self):
        self.press("pages.select", "pages.select")
        self.assertEqual((self.layer.selected, self.layer.cursor), ({0, 1}, 2))
        self.layer.cursor = 0
        self.press("pages.select")
        self.assertEqual(self.layer.selected, {1})

    def test_all_invert_and_to_the_end(self):
        self.press("pages.select_all")
        self.assertEqual(len(self.layer.selected), self.PAGES)
        self.press("pages.invert")
        self.assertEqual(self.layer.selected, set())
        self.layer.cursor = 5
        self.press("pages.to_end")
        self.assertEqual(self.layer.selected, {5, 6, 7})

    def test_escape_clears_the_selection_first_then_closes(self):
        self.press("pages.select")
        self.assertIsNone(self.press("nav.cancel"))
        self.assertEqual(self.layer.selected, set())
        self.assertEqual(self.press("nav.cancel"), CLOSE)

    def test_enter_shows_that_page(self):
        self.layer.cursor = 4
        self.assertEqual(self.press("pages.open"), CLOSE)
        self.assertEqual(self.went, [4])

    def test_the_cursor_stays_inside_the_book(self):
        self.press("nav.last", "nav.right", "nav.down")
        self.assertEqual(self.layer.cursor, self.PAGES - 1)
        self.press("nav.first", "nav.left", "nav.up")
        self.assertEqual(self.layer.cursor, 0)


class Sizing(GridCase):
    def test_plus_and_minus_change_the_setting_within_its_limits(self):
        self.settings["comics.grid_size"] = "medium"
        self.press("pages.bigger", "pages.bigger")
        self.assertEqual(self.settings["comics.grid_size"], "large")
        self.press("pages.smaller", "pages.smaller", "pages.smaller")
        self.assertEqual(self.settings["comics.grid_size"], "small")

    def test_the_three_sizes_are_in_increasing_order_in_every_skin(self):
        for key in skin_keys():
            p = Painter(pygame.Surface((800, 480)), make_skin(key, None), make_metrics(800, 480, 160))
            sizes = []
            for name in ("small", "medium", "large"):
                self.settings["comics.grid_size"] = name
                sizes.append(self.layer._tile_px(p))
            self.assertLess(sizes[0], sizes[1], key)
            self.assertLessEqual(sizes[1], sizes[2], key)


class Removing(GridCase):
    def names(self):
        with zipfile.ZipFile(self.path) as z:
            return z.namelist()

    def test_it_asks_first_and_cancelling_changes_nothing(self):
        self.press("pages.select", "pages.select", "pages.remove")
        self.assertEqual(len(self.host.pushed), 1)
        self.confirm(0)
        self.settle(0.1)
        self.assertEqual(len(self.names()), self.PAGES)
        self.assertEqual(self.removed, [])

    def test_the_selected_pages_are_removed_by_name(self):
        self.press("pages.select", "nav.right", "pages.select", "pages.remove")     # pages 1 and 3 (indices 0 and 2)
        self.confirm(1)
        self.settle()
        self.assertTrue(self.layer.closed)
        self.assertEqual(self.names(), [f"p{i:02d}.png" for i in (2, 4, 5, 6, 7, 8)])
        result, page = self.removed[0]
        self.assertEqual(result.removed, ("p01.png", "p03.png"))
        self.assertEqual(page, 0)                                                   # reading page 1, which is gone: the first left

    def test_the_reader_carries_on_from_the_page_it_was_on_not_from_the_cursor(self):
        self.layer = self.make(current=5)
        self.layer.cursor = 0
        self.press("pages.select", "pages.remove")
        self.confirm(1)
        self.settle()
        self.assertEqual(self.removed[0][1], 4)

    def test_without_selection_the_page_under_the_cursor_goes(self):
        self.layer = self.make(current=3)
        self.press("pages.remove")
        self.confirm(1)
        self.settle()
        self.assertNotIn("p04.png", self.names())
        self.assertEqual(self.removed[0][1], 2)                                     # the page being read is gone: the one before

    def test_no_question_when_the_setting_says_so(self):
        self.settings["comics_library.confirm"] = False
        self.press("pages.remove")
        self.assertEqual(self.host.pushed, [])
        self.settle()
        self.assertEqual(len(self.names()), self.PAGES - 1)

    def test_a_copy_is_kept_when_asked(self):
        self.settings["comics_library.backup"] = True
        folder = self.r / "bak"
        from unittest import mock
        with mock.patch.object(edit, "backup_folder", return_value=folder):
            self.settings["comics_library.confirm"] = False
            self.press("pages.remove")
            self.settle()
        self.assertEqual([p.name for p in folder.iterdir()], ["book.cbz"])

    def test_every_page_cannot_go(self):
        self.press("pages.select_all", "pages.remove")
        self.assertEqual(self.host.pushed, [])
        self.assertEqual(self.notes, [edit.reason_text(edit.NO_PAGE_LEFT)])

    def test_a_comic_that_is_not_a_zip_says_why(self):
        self.layer.book.path = self.r / "other.cbr"
        self.press("pages.remove")
        self.assertEqual(self.host.pushed, [])
        self.assertEqual(self.notes, [edit.reason_text(edit.NOT_ZIP)])

    def test_a_failure_is_reported_and_the_grid_stays(self):
        from unittest import mock
        self.settings["comics_library.confirm"] = False
        with mock.patch.object(edit, "remove_pages", return_value=edit.RemovalResult(False, edit.NO_SPACE)):
            self.press("pages.remove")
            self.settle(0.3)
        self.assertFalse(self.layer.closed)
        self.assertEqual(self.notes, [edit.reason_text(edit.NO_SPACE)])
        self.assertEqual(self.removed, [])

    def test_keys_are_ignored_while_the_file_is_being_rewritten(self):
        self.layer._busy = True
        self.press("pages.select")
        self.assertEqual(self.layer.selected, set())


class Drawing(GridCase):
    PAGES = 300

    def test_it_draws_in_every_skin_and_size_and_scrolls_with_the_cursor(self):
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for w, h, ppi in ((1280, 720, 295), (800, 480, 160), (720, 1280, 295), (1920, 1080, 96)):
                    with self.subTest(skin=key, variant=variant, size=(w, h)):
                        layer = self.make()
                        p = Painter(pygame.Surface((w, h)), make_skin(key, variant), make_metrics(w, h, ppi))
                        layer.draw(p)
                        layer.selected = {1, 3}
                        layer.cursor = self.PAGES - 1
                        layer.draw(p)
                        if ppi > 100:                                    # (at 96 ppi hundreds of small thumbnails fit at once)
                            self.assertGreater(layer.top, 0)
                        layer.cursor = 0
                        layer.draw(p)
                        self.assertEqual(layer.top, 0)

    def test_thumbnails_arrive_and_the_screen_stops_asking_for_frames(self):
        p = Painter(pygame.Surface((800, 480)), make_skin(skin_keys()[0], None), make_metrics(800, 480, 160))
        end = time.time() + 5
        while time.time() < end:
            self.layer.draw(p)
            if not self.layer.live:
                break
            time.sleep(0.01)
        self.assertFalse(self.layer.live)
        self.assertTrue(self.layer._surfaces)


class AfterRemoval(unittest.TestCase):
    def test_the_page_to_read_on_from(self):
        pages = ["a", "b", "c", "d", "e"]
        self.assertEqual(edit.page_after_removal(pages, ["a"], 2), 1)       # stays on c, which is now second
        self.assertEqual(edit.page_after_removal(pages, ["c"], 2), 1)       # c is gone: the page before it
        self.assertEqual(edit.page_after_removal(pages, ["a", "b", "c"], 2), 0)
        self.assertEqual(edit.page_after_removal(pages, ["a"], 0), 0)
        self.assertEqual(edit.page_after_removal(pages, ["e"], 4), 3)
        self.assertEqual(edit.page_after_removal(pages, ["a"], 99), 0)


if __name__ == "__main__":
    unittest.main()
