"""Apps that are never pointed at must not show a mouse pointer."""
import os
import unittest
from unittest import mock

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from kurokkuwa_ui.display import hide_pointer, open_window


class PointerTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        self.addCleanup(pygame.display.quit)

    def test_the_helper_hides_the_pointer(self):
        pygame.mouse.set_visible(True)
        hide_pointer()
        self.assertFalse(pygame.mouse.get_visible())

    def test_the_explorer_window_has_no_pointer(self):
        pygame.mouse.set_visible(True)
        open_window("Test", "kurokkuwa-test", (320, 240))
        self.assertFalse(pygame.mouse.get_visible())

    def test_the_launcher_window_has_no_pointer(self):
        pygame.mouse.set_visible(True)
        open_window("Test", "kurokkuwa-test", fullscreen=True)
        self.assertFalse(pygame.mouse.get_visible())


class OpenWindowTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        self.addCleanup(pygame.display.quit)
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        for var in ("SDL_VIDEO_WAYLAND_WMCLASS", "SDL_VIDEO_X11_WMCLASS"):
            os.environ.pop(var, None)

    def test_the_window_has_the_asked_size_and_title(self):
        screen = open_window("My app", "kurokkuwa-test", (640, 400))
        self.assertEqual(screen.get_size(), (640, 400))
        self.assertEqual(pygame.display.get_caption()[0], "My app")

    def test_the_default_size_is_1280_by_720(self):
        self.assertEqual(open_window("My app", "kurokkuwa-test").get_size(), (1280, 720))

    def test_the_window_class_tells_the_launcher_which_app_it_is(self):
        open_window("My app", "kurokkuwa-test")
        self.assertEqual((os.environ["SDL_VIDEO_WAYLAND_WMCLASS"], os.environ["SDL_VIDEO_X11_WMCLASS"]), ("kurokkuwa-test",) * 2)

    def test_a_window_class_set_from_outside_is_not_overridden(self):
        os.environ["SDL_VIDEO_WAYLAND_WMCLASS"] = "chosen-by-the-caller"
        open_window("My app", "kurokkuwa-test")
        self.assertEqual(os.environ["SDL_VIDEO_WAYLAND_WMCLASS"], "chosen-by-the-caller")

    def test_a_window_is_resizable_and_a_fullscreen_one_is_not_asked_for_a_size(self):
        screen = open_window("My app", "kurokkuwa-test", (320, 200))
        self.assertTrue(pygame.display.get_surface().get_flags() & pygame.RESIZABLE)
        full = open_window("My app", "kurokkuwa-test", (320, 200), fullscreen=True)
        self.assertTrue(full.get_flags() & pygame.FULLSCREEN)


if __name__ == "__main__":
    unittest.main()
