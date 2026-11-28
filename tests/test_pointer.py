"""Apps that are never pointed at must not show a mouse pointer."""
import os
import unittest

os.environ["SDL_VIDEODRIVER"] = "dummy"
import pygame

from zettai_explorer.app import open_window as explorer_window
from zettai_launcher.app import open_window as launcher_window
from zettai_ui.display import hide_pointer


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
        explorer_window((320, 240))
        self.assertFalse(pygame.mouse.get_visible())

    def test_the_launcher_window_has_no_pointer(self):
        pygame.mouse.set_visible(True)
        launcher_window()
        self.assertFalse(pygame.mouse.get_visible())


if __name__ == "__main__":
    unittest.main()
