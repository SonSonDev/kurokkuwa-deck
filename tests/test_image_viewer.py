import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_media.image_viewer import ImageViewerLayer
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys
from kurokkuwa_ui.metrics import make_metrics


class ViewerCase(LayoutCase):
    def setUp(self):
        super().setUp()
        for i, size in enumerate(((800, 400), (300, 600), (4000, 2000))):
            Image.new("RGB", size, (40 * i + 20, 100, 200)).save(self.home / f"pic{i}.png")
        self.app.browser.reload()
        self.app.browser.focus_name("pic0.png")

    def open_viewer(self):
        self.press("enter")
        layer = self.app.layers[-1]
        self.assertIsInstance(layer, ImageViewerLayer)
        self.addCleanup(layer.loader.stop)
        layer.loader.wait_idle()
        self.app.draw()
        return layer


class ImageViewerTests(ViewerCase):
    def test_a_picture_that_arrives_after_the_loading_screen_is_drawn_without_a_key_press(self):
        """The loop redraws only while `live` is true. The picture may finish loading just after "Loading…" was drawn:
        the viewer must then still ask for one more frame, or the message stays on screen until a key is pressed."""
        import unittest.mock as mock
        self.press("enter")
        v = self.app.layers[-1]
        self.addCleanup(v.loader.stop)
        v.loader.wait_idle()                                        # the picture is ready...
        with mock.patch.object(v.loader, "get", return_value=None):  # ...but the frame being drawn saw it as not loaded yet
            self.app.draw()
        self.assertTrue(v.live, "the screen shows Loading… and the picture is ready: one more frame is needed")
        self.app.draw()                                             # that frame
        self.assertFalse(v.live)

    def test_enter_opens_the_picture_among_its_neighbours(self):
        v = self.open_viewer()
        self.assertEqual((v.index, v.source.count), (0, 3))
        self.assertEqual(v.source.name(0), "pic0.png")

    def test_next_previous_and_the_ends(self):
        v = self.open_viewer()
        self.press("pagedown")
        self.assertEqual(v.index, 1)
        self.press("pageup", "pageup")
        self.assertEqual(v.index, 0)
        self.press("space", "space", "space")
        self.assertEqual(v.index, 2)

    def test_arrows_flip_at_fit_size_and_pan_when_zoomed(self):
        v = self.open_viewer()
        self.press("right")
        self.assertEqual(v.index, 1)                                  # nothing to move at fit size: next picture
        self.press("left")
        v.loader.wait_idle()
        self.app.draw()
        self.press("+", "+", "+")
        self.app.draw()
        self.assertTrue(v.state.zoomed(*v._geometry()[:4]))
        before = v.state.ox
        self.press("right")
        self.assertEqual(v.index, 0)
        self.assertLess(v.state.ox, before)                           # moved the picture, did not change page

    def test_the_setting_can_stop_the_flipping(self):
        self.app.settings_store.set("pictures.ball", "pan")
        v = self.open_viewer()
        self.press("right")
        self.assertEqual(v.index, 0)

    def test_zoom_modes_rotate_and_details(self):
        v = self.open_viewer()
        self.press("1")
        self.assertEqual(v.state.mode, "actual")
        self.press("w")
        self.assertEqual(v.state.mode, "width")
        self.press("0", "r")
        self.assertEqual((v.state.mode, v.state.rotation), ("fit", 90))
        self.press("i", "f")
        self.assertTrue(v.show_info)
        self.assertFalse(v.bars)
        self.app.draw()

    def test_zoom_keys_and_wheel(self):
        v = self.open_viewer()
        self.press("=")
        s1 = v.state.scale
        self.assertGreater(s1, 0)
        self.app.on_chord("ctrl+wheel+down")
        self.assertLess(v.state.scale, s1)

    def test_escape_and_backspace_close(self):
        self.open_viewer()
        self.press("escape")
        self.assertEqual(self.app.layers, [])
        self.open_viewer()
        self.press("backspace")
        self.assertEqual(self.app.layers, [])

    def test_the_system_viewer_can_be_chosen_instead(self):
        started = []
        self.app.nav.spawn = started.append
        self.app.settings_store.set("explorer.builtin_viewers", False)
        self.press("enter")
        self.assertEqual(self.app.layers, [])
        self.assertEqual(started[0][0], "xdg-open")

    def test_a_broken_picture_says_so(self):
        (self.home / "broken.png").write_bytes(b"nope")
        self.app.browser.reload()
        self.app.browser.focus_name("broken.png")
        v = self.open_viewer()
        self.assertNotEqual(v.loader.get(v.index).error, "")
        self.app.draw()

    def test_the_ball_moves_a_zoomed_picture(self):
        self.app.browser.focus_name("pic2.png")
        v = self.open_viewer()
        self.press("1", "+")
        self.app.draw()
        before = (v.state.ox, v.state.oy)
        self.app.on_chord("ball+down")
        self.app.on_chord("ball+left")
        self.assertNotEqual((v.state.ox, v.state.oy), before)

    def test_every_viewer_state_draws_in_every_skin_and_size(self):
        self.app.browser.focus_name("pic1.png")
        v = self.open_viewer()
        for key in skin_keys():
            for variant in list(skin_class(key).variants)[:1]:
                self.app._set_look(key, variant)
                for w, h, ppi in ((1280, 720, 295), (320, 240, 96)):
                    self.app.screen = pygame.display.set_mode((w, h))
                    self.app.ppi = ppi
                    self.app._apply_appearance()
                    for keys in (("0",), ("1", "right", "down"), ("w",), ("r",), ("i",), ("f",), ("pagedown",), ("pageup",)):
                        self.press(*keys)
                        v.loader.wait_idle(0.5)
                        self.app.draw()


class PdfViewerTests(ViewerCase):
    def setUp(self):
        super().setUp()
        import shutil
        if not shutil.which("pdftoppm"):
            self.skipTest("poppler is not installed")
        pages = [Image.new("RGB", (400, 800), (255, 255 - 70 * i, 255)) for i in range(3)]
        pages[0].save(self.home / "doc.pdf", save_all=True, append_images=pages[1:])
        self.app.browser.reload()
        self.app.browser.focus_name("doc.pdf")

    def test_pages_start_fitted_to_the_width_and_flow_into_each_other(self):
        v = self.open_viewer()
        self.assertEqual((v.state.mode, v.source.count), ("width", 3))
        iw, ih, vw, vh, e = v._geometry()
        self.assertTrue(v.state.zoomed(iw, ih, vw, vh, e))
        for _ in range(60):
            self.press("down")
            v.loader.wait_idle(0.5)
            if v.index == 1:
                break
        self.assertEqual(v.index, 1)
        self.assertGreater(v.state.oy, 0)                             # arrived at the top of the next page
        self.press("pageup")
        self.assertEqual(v.index, 0)


if __name__ == "__main__":
    unittest.main()
