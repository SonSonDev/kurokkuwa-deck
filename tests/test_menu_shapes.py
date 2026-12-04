"""The Actions menu and the settings do not look alike: a drawer at one side, the screen visible beside it, against a page."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_ui import skins  # noqa: F401  (registers the themes)
from kurokkuwa_ui.metrics import Metrics
from kurokkuwa_ui.skin import _REGISTRY


class Drawer(unittest.TestCase):
    def test_it_leaves_part_of_the_screen_on_the_chosen_side(self):
        pygame.display.init()
        for size in ((1280, 720), (720, 1280), (800, 480)):
            m = Metrics(size[0], size[1], 295 / 160)
            for cls in _REGISTRY.values():
                skin = cls()
                right = skin.drawer_rect(m)
                self.assertEqual((right.right, right.h), size, (size, cls.key))
                self.assertLess(right.w, size[0], (size, cls.key))
                skin.menu_side = "left"
                self.assertEqual(skin.drawer_rect(m).x, 0)


if __name__ == "__main__":
    unittest.main()
