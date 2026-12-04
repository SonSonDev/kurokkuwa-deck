import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_media.gallery_layer import GalleryLayer
from kurokkuwa_media.image_viewer import ImageViewerLayer
from kurokkuwa_ui.skin import skin_class, skin_keys


class GalleryCase(LayoutCase):
    def setUp(self):
        super().setUp()
        for n, d in enumerate(("alpha", "beta")):
            for i in range(3):
                Image.new("RGB", (120 + 10 * i, 80), (40 * i, 100, 200)).save(self.home / d / f"{d}{i}.png")
                # fixed dates, one second apart: "now" would make the order depend on the second the files were made in
                t = time.mktime((2026, 11, 20, 12, 0, 10 * n + i, 0, 0, -1))
                os.utime(self.home / d / f"{d}{i}.png", (t, t))
        for i, (name, day) in enumerate((("old.png", 1), ("new.png", 9))):
            Image.new("RGB", (60, 60), (9, 9, 9)).save(self.home / name)
            t = time.mktime((2026, 3, day, 12, 0, 0, 0, 0, -1))
            os.utime(self.home / name, (t, t))
        self.app.browser.reload()

    def open_gallery(self):
        self.press("ctrl+g")
        g = self.app.layers[-1]
        self.assertIsInstance(g, GalleryLayer)
        g.source.wait()
        self.settle(g)
        return g

    def settle(self, g):
        for _ in range(100):
            self.app.draw()
            if not self.app.thumb_worker().pending():
                break
            self.app.thumb_worker().wait_idle(0.1)
        self.app.draw()


class GalleryRedrawTests(GalleryCase):
    def test_thumbnails_that_arrive_after_a_frame_are_drawn_without_a_key_press(self):
        """The loop redraws only while `live` is true: when the last thumbnail arrives just after a frame was drawn
        with blank tiles, the wall must still ask for one more frame."""
        import unittest.mock as mock
        g = self.open_gallery()                                          # everything loaded and drawn
        worker = self.app.thumb_worker()
        with mock.patch.object(worker, "pending", return_value=True):    # the frame being drawn saw thumbnails missing
            self.app.draw()
        self.assertTrue(g.live, "blank tiles were drawn and the thumbnails are ready: one more frame is needed")
        self.app.draw()
        self.assertFalse(g.live)


class StandaloneGalleryTests(GalleryCase):
    """The launcher's Gallery entry: `kurokkuwa-files --gallery FOLDER` shows the wall and quits when it closes."""
    def test_the_wall_opens_at_once_and_closing_it_quits(self):
        self.app.library_home = str(self.root / "empty-library")        # never the real ~/Pictures
        self.app.library_folders("pictures").add(str(self.home))        # the folders the user chose: the fixture's
        self.app.open_gallery(standalone=True)
        g = self.app.layers[-1]
        self.assertIsInstance(g, GalleryLayer)
        g.source.wait()
        self.settle(g)
        self.assertEqual(len(g.layout), 8)
        self.assertTrue(self.app.running)
        self.press("escape")
        self.assertEqual(self.app.layers, [])
        self.assertFalse(self.app.running)

    def test_in_the_explorer_closing_the_wall_goes_back_to_the_folder(self):
        g = self.open_gallery()                                  # waits for the scan and the thumbnails: no thread left writing
        self.press("escape")
        self.assertEqual(self.app.layers, [])
        self.assertTrue(self.app.running)


class GalleryTests(GalleryCase):
    def test_every_picture_below_the_folder_appears_newest_first(self):
        g = self.open_gallery()
        self.assertEqual(len(g.layout), 8)
        first = g.layout.flat[0]
        self.assertEqual(first.name in ("new.png",) or first.mtime >= g.layout.flat[-1].mtime, True)
        self.assertEqual(g.layout.flat[-1].name, "old.png")

    def test_grouping_cycles_and_is_saved(self):
        g = self.open_gallery()
        titles = lambda: [s.title for s in g.layout.sections]
        self.assertIn("2026-03-09", titles())
        self.press("g")
        self.settle(g)
        self.assertIn("2026-03", titles())
        self.press("g")
        self.settle(g)
        self.assertIn("alpha", titles())
        self.press("g")
        self.settle(g)
        self.assertEqual(titles(), [""])
        self.press("g")
        self.assertEqual(self.app.settings_store.get("gallery.grouping"), "day")

    def test_moving_selecting_and_sections(self):
        g = self.open_gallery()
        self.press("g")                                                   # by month: 2 sections
        self.settle(g)
        start = (g.cursor, [x.title for x in g.layout.sections], len(g.layout))
        self.press("right", "right")
        self.assertEqual(g.cursor, 2, f"started from {start}, thumbnails pending: {self.app.thumb_worker().pending()}")
        self.press("]")
        self.assertEqual(g.layout.section_of(g.cursor), 1)
        self.press("[")
        self.assertEqual(g.cursor, g.layout.section_start(g.cursor, 0))
        self.press("space")
        self.assertEqual(len(g.selected), 1)
        self.press("ctrl+a")
        self.assertEqual(len(g.selected), 8)
        self.press("escape")
        self.assertEqual(g.selected, set())
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_thumbnails_are_made_and_cached(self):
        g = self.open_gallery()
        worker = self.app.thumb_worker()
        self.assertIsNotNone(worker.get(g.layout.flat[0].path))
        self.assertGreater(self.app.thumbs_cache().size(), 0)
        self.assertTrue((self.app.cache_dir / "thumbs").is_dir())

    def test_enter_opens_the_viewer_and_the_cursor_follows_it_back(self):
        g = self.open_gallery()
        self.press("enter")
        v = self.app.layers[-1]
        self.assertIsInstance(v, ImageViewerLayer)
        self.addCleanup(v.loader.stop)
        self.assertEqual(v.source.count, 8)
        v.loader.wait_idle()
        self.press("pagedown", "pagedown")
        self.press("escape")
        self.assertIs(self.app.layers[-1], g)
        self.assertEqual(g.cursor, 2)

    def test_size_keys_and_the_setting(self):
        g = self.open_gallery()
        self.press("+")
        self.assertEqual(self.app.settings_store.get("gallery.size"), "large")
        self.press("-", "-", "-")
        self.assertEqual(self.app.settings_store.get("gallery.size"), "small")
        small = g._columns
        self.press("+", "+")
        self.app.draw()
        self.assertLess(g._columns, small)

    def test_favourite_and_tag_from_the_wall(self):
        g = self.open_gallery()
        path = g.layout.flat[0].path
        self.press("ctrl+d")
        self.assertTrue(self.app.library.is_favourite(path))
        self.press("alt+t")
        self.app.layers[-1].type_text("wall")
        self.press("enter")
        self.assertEqual(self.app.library.tags_of(path), ["wall"])

    def test_copy_and_move_to_a_folder(self):
        g = self.open_gallery()
        (self.home / "dest").mkdir()
        self.app.browser.reload()
        name = g.layout.flat[0].name
        self.press("f5")
        dialog = self.app.layers[-1]
        dialog.field.set(str(self.home / "dest"), select="end")
        self.press("enter")
        end = time.monotonic() + 8
        while self.app.files.busy and time.monotonic() < end:
            self.app.files.tick()
        self.app.draw()
        self.assertTrue((self.home / "dest" / name).exists())
        self.assertEqual(len(g.layout), 8)                                # a copy leaves the wall as it was
        self.press("right")                                               # another picture: the first is already in dest
        self.press("f6")
        dialog = self.app.layers[-1]
        dialog.field.set(str(self.home / "dest"), select="end")
        self.press("enter")
        end = time.monotonic() + 8
        while self.app.files.busy and time.monotonic() < end:
            self.app.files.tick()
        self.app.draw()
        self.assertEqual(len(g.layout), 7)                                # a move takes it off
        self.press("f5")
        dialog = self.app.layers[-1]
        dialog.field.set("/definitely/not/here", select="end")
        dialog.type_text("x")                                              # an edit re-checks the destination
        self.assertNotEqual(dialog.error, "")

    def test_a_folder_without_pictures_says_so(self):
        self.app.browser._go(str(self.home / "gamma"))
        self.press("ctrl+g")
        g = self.app.layers[-1]
        g.source.wait()
        self.app.draw()
        self.assertEqual(len(g.layout), 0)
        self.press("down", "enter", "space", "g")
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_clear_cache_action(self):
        self.open_gallery()
        self.app._settings_action("gallery.clear_cache")
        self.assertIn("deleted", self.app._toast)
        self.assertEqual(self.app.thumbs_cache().size(), 0)

    def test_draws_in_every_skin_size_and_shape(self):
        g = self.open_gallery()
        for shape in ("square", "whole"):
            self.app.settings_store.set("gallery.shape", shape)
            for key in skin_keys():
                for variant in list(skin_class(key).variants)[:1]:
                    self.app._set_look(key, variant)
                    for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (1920, 1080, 96), (320, 240, 96)):
                        self.app.screen = pygame.display.set_mode((w, h))
                        self.app.ppi = ppi
                        self.app._apply_appearance()
                        self.press("end", "home", "pagedown", "pageup", "down", "up")
                        self.press("ctrl+a", "escape")


class _Entry:
    def __init__(self, name, mtime):
        self.path, self.name, self.mtime = f"/pics/{name}", name, mtime


class _GrowingSource:
    """A folder scan that delivers its pictures in waves."""
    def __init__(self):
        self.entries = []
        self.running = True

    def snapshot(self):
        return list(self.entries)


class LoadingIndicatorTests(unittest.TestCase):
    def layer(self, scanning, ready, wanted):
        from types import SimpleNamespace
        source = _GrowingSource()
        source.running = scanning
        worker = SimpleNamespace(progress=lambda: (ready, wanted))
        return GalleryLayer("t", source, SimpleNamespace(settings=lambda key: "day", worker=worker), "/pics")

    def test_searching_comes_first_with_no_total(self):
        self.assertEqual(self.layer(True, 0, 0).loading, ("searching…", None))

    def test_thumbnails_show_how_many_are_in(self):
        text, fraction = self.layer(False, 10, 40).loading
        self.assertEqual((text, fraction), ("loading 10 / 40", 0.25))

    def test_nothing_shows_once_everything_is_in(self):
        self.assertIsNone(self.layer(False, 40, 40).loading)
        self.assertIsNone(self.layer(False, 0, 0).loading)


class CursorWhilePicturesArriveTests(unittest.TestCase):
    def layer(self, grouping="day"):
        from types import SimpleNamespace
        self.source = _GrowingSource()
        sv = SimpleNamespace(settings=lambda key: grouping if key == "gallery.grouping" else None)
        return GalleryLayer("t", self.source, sv, "/pics")

    def test_a_cursor_on_the_first_picture_stays_first_when_newer_ones_arrive(self):
        g = self.layer()
        self.source.entries = [_Entry("a", 100), _Entry("b", 90), _Entry("c", 80)]
        g._refresh(3)
        self.assertEqual(g.cursor, 0)
        self.source.entries += [_Entry("d", 300), _Entry("e", 200)]          # newer: they come in front
        g._refresh(3)
        self.assertEqual((g.cursor, g.layout.flat[0].name), (0, "d"))

    def test_a_cursor_the_user_moved_keeps_its_picture(self):
        g = self.layer()
        self.source.entries = [_Entry("a", 100), _Entry("b", 90), _Entry("c", 80)]
        g._refresh(3)
        g.cursor = 2                                                        # on "c"
        self.source.entries += [_Entry("d", 300)]
        g._refresh(3)
        self.assertEqual(g.layout.flat[g.cursor].name, "c")

    def test_changing_the_grouping_keeps_the_same_picture(self):
        g = self.layer("folder")
        self.source.entries = [_Entry("a", 100), _Entry("b", 90)]
        g._refresh(3)
        self.assertEqual(g.layout.flat[g.cursor].name, "a")
        g.sv.settings = lambda key: "day"
        g._refresh(3)
        self.assertEqual(g.layout.flat[g.cursor].name, "a")


class ChosenFoldersTests(GalleryCase):
    """The Gallery entry shows the folders the user chose, and the menu button (Y, Tab) is where they are changed."""
    def setUp(self):
        super().setUp()
        self.library = self.root / "library"
        for d, n in (("Pictures", 2), ("Downloads", 3), ("Elsewhere", 4)):
            (self.library / d).mkdir(parents=True)
            for i in range(n):
                Image.new("RGB", (40, 40), (i * 20, 50, 90)).save(self.library / d / f"{d}{i}.png")
        self.app.library_home = str(self.library)

    def wall(self):
        self.app.open_gallery(standalone=True)
        g = self.app.layers[-1]
        self.assertIsInstance(g, GalleryLayer)
        g.source.wait()
        self.settle(g)
        return g

    def test_the_wall_shows_the_default_folder_and_nothing_else(self):
        g = self.wall()
        self.assertEqual({os.path.basename(os.path.dirname(i.path)) for i in g.layout.flat}, {"Pictures"})
        self.assertEqual(len(g.layout), 2)

    def test_the_menu_leads_to_the_folder_list_and_checking_a_folder_adds_its_pictures(self):
        g = self.wall()
        self.press("tab", "down", "down", "down", "enter", "enter")        # the menu: Folders, Choose the folders
        layer = self.app.layers[-1]
        self.assertEqual(layer.context, "folders")
        self.assertEqual([(r.label.split("/")[-1], r.checked) for r in layer._rows()[:-1]],
                         [("Pictures", True), ("Downloads", False)])
        self.press("down", "enter")                                        # Downloads
        self.press("escape")                                               # B: close the list, the wall scans again
        self.assertIs(self.app.layers[-1], g)
        g.source.wait()
        self.settle(g)
        self.assertEqual(len(g.layout), 5)                                 # 2 + 3
        self.assertTrue(self.app.running)

    def test_unchecking_every_folder_says_how_to_choose_one(self):
        g = self.wall()
        self.press("f", "enter", "escape")                                 # uncheck Pictures
        g.source.wait()
        self.settle(g)
        self.assertEqual(len(g.layout), 0)
        self.assertEqual(g.source.roots, [])
        self.assertTrue(g.can_choose_folders)                              # and the menu still leads to the list
        self.press("tab", "enter", "enter")                                # with no picture, Folders is alone
        self.assertEqual(self.app.layers[-1].context, "folders")

    def test_the_choice_is_kept_for_the_next_run(self):
        self.wall()
        self.press("f", "down", "enter", "escape")
        self.press("escape")
        again = self.app.library_folders("pictures")
        self.assertEqual([os.path.basename(p) for p in again.chosen()], ["Pictures", "Downloads"])

    def test_adding_a_folder_waits_for_the_picker_and_takes_its_answer(self):
        from kurokkuwa_media.pick import write_result
        started = []

        class Child:
            code = None

            def poll(self):
                return self.code

            def terminate(self):
                pass
        child = Child()
        self.app._popen = lambda cmd, **kw: started.append(cmd) or child
        g = self.wall()
        self.press("f", "down", "down", "enter")                           # the last row: Add a folder…
        waiting = self.app.layers[-1]
        self.assertEqual(type(waiting).__name__, "PickWaitLayer")
        self.assertIn("--pick", started[0])
        self.assertIn("--dirs", started[0])
        write_result(waiting.process.result, [str(self.library / "Elsewhere")])
        child.code = 0
        self.app.draw()                                                    # the layer polls while it is drawn
        self.app._reap_layers()
        layer = self.app.layers[-1]
        self.assertEqual(layer.context, "folders")
        self.assertIn(str(self.library / "Elsewhere"), self.app.library_folders("pictures").chosen())
        self.press("escape")
        g.source.wait()
        self.settle(g)
        self.assertEqual(len(g.layout), 6)                                 # 2 + 4

    def test_in_the_explorer_the_wall_has_its_own_menu_without_the_folders(self):
        self.press("ctrl+g")
        g = self.app.layers[-1]
        self.assertFalse(g.can_choose_folders)
        g.source.wait()
        self.settle(g)
        self.press("tab")
        self.assertNotEqual(self.app.layers[-1].context, "folders")
        self.press("escape", "escape")
        self.assertEqual(self.app.layers, [])


if __name__ == "__main__":
    unittest.main()
