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
from kurokkuwa_explorer.image_editor import ImageEditorLayer, TOOLS
from kurokkuwa_media.image_viewer import ImageViewerLayer
from kurokkuwa_ui.skin import skin_class, skin_keys


class EditorCase(LayoutCase):
    def setUp(self):
        super().setUp()
        im = Image.new("RGB", (200, 100), (30, 120, 200))
        exif = Image.Exif()
        exif[0x010F] = "Cam"
        exif[0x8825] = {1: "N", 2: (1.0, 2.0, 3.0)}
        im.save(self.home / "photo.jpg", exif=exif)
        self.app.browser.reload()
        self.app.browser.focus_name("photo.jpg")

    def open_editor(self):
        self.press("f4")
        ed = self.app.layers[-1]
        self.assertIsInstance(ed, ImageEditorLayer)
        return ed

    def tool(self, ed, name):
        ed.cursor = [t for t, _ in TOOLS].index(name)

    def wait_job(self):
        end = time.monotonic() + 8
        while self.app.files.busy and time.monotonic() < end:
            self.app.files.tick()
            time.sleep(0.005)
        self.app.draw()

    def saved_names(self):
        return sorted(n for n in os.listdir(self.home) if n.startswith("photo-"))


class ToolTests(EditorCase):
    def test_f4_on_a_picture_opens_the_editor_and_e_does_from_the_viewer(self):
        self.open_editor()
        self.press("escape")
        self.assertEqual(self.app.layers, [])
        self.press("enter")
        viewer = self.app.layers[-1]
        self.assertIsInstance(viewer, ImageViewerLayer)
        self.addCleanup(viewer.loader.stop)
        viewer.loader.wait_idle()
        self.press("e")
        self.assertIsInstance(self.app.layers[-1], ImageEditorLayer)
        self.press("escape")
        self.assertIs(self.app.layers[-1], viewer)

    def test_rotate_flip_undo_redo(self):
        ed = self.open_editor()
        self.tool(ed, "rotate_right")
        self.press("enter")
        self.assertEqual(ed.session.size_now(), (100, 200))
        self.tool(ed, "flip_h")
        self.press("enter")
        self.press("ctrl+z", "ctrl+z")
        self.assertEqual(ed.session.size_now(), (200, 100))
        self.press("ctrl+z")
        self.assertIn("Nothing to undo", self.app._toast)
        self.press("ctrl+y")
        self.assertEqual(ed.session.size_now(), (100, 200))
        self.press("ctrl+y", "ctrl+y")
        self.assertIn("Nothing to redo", self.app._toast)

    def test_sliders_coalesce_and_show_their_value(self):
        ed = self.open_editor()
        self.tool(ed, "brightness")
        self.press("right", "right", "right")
        self.assertEqual(ed._value("brightness"), "+15")
        self.assertEqual(len(ed.session.ops), 1)
        self.press("left", "left", "left", "left")
        self.assertEqual(ed._value("brightness"), "-5")
        self.press("ctrl+z")
        self.assertEqual(ed._value("brightness"), "0")

    def test_resize_and_filter_choose_with_arrows_and_apply_with_enter(self):
        ed = self.open_editor()
        self.tool(ed, "resize")
        self.assertEqual(ed._value("resize"), "50 %  →  100 × 50")
        self.press("left")
        self.press("enter")
        self.assertEqual(ed.session.size_now(), (50, 25))
        self.tool(ed, "filter")
        self.press("right", "enter")
        self.assertEqual(ed.session.current_filter(), "sepia")
        self.press("right", "enter")                                    # a new filter replaces the previous one
        self.assertEqual(ed.session.current_filter(), "blur")
        self.assertEqual(sum(1 for o in ed.session.applied if o.kind == "filter"), 1)

    def test_crop_window(self):
        ed = self.open_editor()
        self.tool(ed, "crop")
        self.press("enter")
        self.assertIsNotNone(ed.region)
        self.press("a")                                                  # free → square
        self.assertEqual(ed.region["aspect"], "square")
        self.press("-", "-")
        for _ in range(3):
            self.press("right")
        self.app.draw()
        l, t, r, b = ed._box()
        self.assertAlmostEqual((r - l) * 200, (b - t) * 100, delta=1)     # square in pixels
        self.assertGreater(l, 0)
        self.press("enter")
        self.assertIsNone(ed.region)
        w, h = ed.session.size_now()
        self.assertAlmostEqual(w, h, delta=1)

    def test_escape_cancels_a_region_first(self):
        ed = self.open_editor()
        self.tool(ed, "hide")
        self.press("enter", "a")
        self.assertEqual(ed.region["mode"], "black")
        self.press("escape")
        self.assertIsNone(ed.region)
        self.assertEqual(len(self.app.layers), 1)
        self.assertEqual(ed.session.ops, [])

    def test_hide_a_zone(self):
        ed = self.open_editor()
        self.tool(ed, "hide")
        self.press("enter", "a", "enter")
        op = ed.session.applied[-1]
        self.assertEqual((op.kind, op.mode), ("hide", "black"))

    def test_the_window_never_leaves_the_picture(self):
        ed = self.open_editor()
        self.tool(ed, "hide")
        self.press("enter")
        for _ in range(60):
            self.press("right", "down")
        l, t, r, b = ed._box()
        self.assertLessEqual(r, 1.0001)
        self.assertLessEqual(b, 1.0001)
        for _ in range(120):
            self.press("left", "up")
        l, t, r, b = ed._box()
        self.assertGreaterEqual(l, -0.0001)
        self.assertGreaterEqual(t, -0.0001)


class SaveTests(EditorCase):
    def test_save_makes_a_copy_with_a_descriptive_name_and_keeps_the_original(self):
        ed = self.open_editor()
        original = (self.home / "photo.jpg").read_bytes()
        self.tool(ed, "rotate_right")
        self.press("enter")
        self.tool(ed, "save")
        self.press("enter")
        self.wait_job()
        self.assertEqual(self.saved_names(), ["photo-rotated.jpg"])
        self.assertEqual((self.home / "photo.jpg").read_bytes(), original)
        with Image.open(self.home / "photo-rotated.jpg") as im:
            self.assertEqual(im.size, (100, 200))
            self.assertTrue(dict(im.getexif().get_ifd(0x8825)))             # the location is kept unless asked
        self.assertIn("Saved as", self.app._toast)
        self.assertEqual(self.app.browser.current.name, "photo-rotated.jpg")
        self.press("escape")                                                # saved: no question
        self.assertEqual(self.app.layers, [])

    def test_remove_the_location(self):
        ed = self.open_editor()
        self.tool(ed, "location")
        self.press("enter")
        self.assertEqual(ed._value("location"), "removed")
        self.press("ctrl+s")
        self.wait_job()
        (name,) = self.saved_names()
        self.assertIn("no-location", name)
        with Image.open(self.home / name) as im:
            self.assertFalse(dict(im.getexif().get_ifd(0x8825)))
            self.assertEqual(im.getexif().get(0x010F), "Cam")

    def test_nothing_to_save_and_leaving_asks_when_unsaved(self):
        ed = self.open_editor()
        self.press("ctrl+s")
        self.assertIn("Nothing to save", self.app._toast)
        self.tool(ed, "flip_v")
        self.press("enter")
        self.press("escape")
        self.assertEqual(len(self.app.layers), 2)                           # the question
        self.press("escape")                                                # default: keep editing
        self.assertEqual(self.app.layers, [ed])
        self.press("escape")                                                # asked again
        self.press("up", "enter")                                           # the first option, "Leave"
        self.assertEqual(self.app.layers, [])

    def test_a_broken_picture_opens_a_message_not_a_crash(self):
        (self.home / "broken.png").write_bytes(b"nope")
        self.app.browser.reload()
        self.app.browser.focus_name("broken.png")
        self.press("f4")
        ed = self.app.layers[-1]
        self.assertIsNone(ed.session)
        self.app.draw()
        self.press("escape")
        self.assertEqual(self.app.layers, [])


class DrawTests(EditorCase):
    def test_every_state_draws_in_every_skin_and_size(self):
        ed = self.open_editor()
        for key in skin_keys():
            self.app._set_look(key, list(skin_class(key).variants)[0])
            for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (320, 240, 96), (1920, 1080, 96)):
                self.app.screen = pygame.display.set_mode((w, h))
                self.app.ppi = ppi
                self.app._apply_appearance()
                self.tool(ed, "crop")
                self.press("enter", "a", "-", "right")
                self.app.draw()
                self.press("escape")
                self.tool(ed, "hide")
                self.press("enter", "a")
                self.app.draw()
                self.press("escape")
                self.press("end", "home", "down", "down", "up")
                self.app.draw()


if __name__ == "__main__":
    unittest.main()
