"""The read-only page grid: numbers, no editing, retry, and a close that never waits for the network."""
import os
import threading
import time
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core import settings_defs  # noqa: F401 - registers the settings
from kurokkuwa_core.shared import COMMON_ACTIONS, COMMON_CONTEXTS, Keymap
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_media.actions import MEDIA_ACTIONS, MEDIA_CONTEXTS
from kurokkuwa_media.shared import Loaded, PageBrowserLayer, PageSource
from kurokkuwa_ui.layers import CLOSE, HelpLayer
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_keys


class Thumbs(PageSource):
    def __init__(self, count=100):
        self.count, self.asked, self.broken, self.retried = count, set(), set(), 0
        self.gate = threading.Event()
        self.gate.set()

    def load(self, i, max_side):
        self.asked.add(i)
        self.gate.wait(5)
        if i in self.broken:
            return Loaded((1, 1), (), error="down")
        return Loaded((2, 3), (bytes(18),))

    def retry(self):
        self.retried += 1
        self.broken.clear()


class BrowserTests(unittest.TestCase):
    def setUp(self):
        pygame.init()
        pygame.display.set_mode((1280, 720))
        self.went = []

    def grid(self, source, current=0):
        store = SettingsStore(None)
        grid = PageBrowserLayer(source, "A title", current, self.went.append, store.get, store.set)
        self.addCleanup(grid._stop_loader)
        return grid

    def draw(self, grid):
        grid.draw(Painter(pygame.Surface((1280, 720)), make_skin(skin_keys()[0]), make_metrics(1280, 720)))

    def settle(self, grid):
        self.draw(grid)
        self.assertTrue(grid._loader.wait_idle())
        self.draw(grid)

    def test_it_opens_on_the_page_read_and_asks_only_for_what_is_around(self):
        source = Thumbs(1000)
        grid = self.grid(source, current=500)
        self.settle(grid)
        self.assertIn(500, source.asked)
        around = grid._columns * (grid._rows + 4)                      # what shows, two rows ahead and two before
        self.assertLessEqual(len(source.asked), around)
        self.assertLess(around, 400)

    def test_enter_reads_the_focused_page(self):
        grid = self.grid(Thumbs(), current=7)
        self.settle(grid)
        grid.handle("nav.right")
        self.assertEqual(grid.handle("pages.open"), CLOSE)
        self.assertEqual(self.went, [8])

    def test_nothing_can_be_selected_or_removed_and_the_help_says_nothing_of_it(self):
        grid = self.grid(Thumbs())
        for action in ("pages.select", "pages.select_all", "pages.invert", "pages.to_end", "pages.remove"):
            self.assertIsNone(grid.handle(action))
        self.assertEqual((grid.selected, grid.cursor), (set(), 0))
        keymap = Keymap(COMMON_ACTIONS + MEDIA_ACTIONS, {**COMMON_CONTEXTS, **MEDIA_CONTEXTS})
        listed = {row.label for row in HelpLayer(keymap, "pages", grid.unavailable_actions).rows}
        self.assertIn(keymap.actions["pages.open"].title, listed)
        self.assertNotIn(keymap.actions["pages.remove"].title, listed)
        offered = [a for _, ids in grid.menu_sections() for a in ids]
        self.assertFalse(set(offered) & set(grid.unavailable_actions))

    def test_failed_thumbnails_are_offered_again(self):
        source = Thumbs(10)
        source.broken = {2}
        grid = self.grid(source)
        self.settle(grid)
        self.assertIn("pages.retry", grid.menu_sections()[0][1])
        grid.handle("pages.retry")
        self.settle(grid)
        self.assertEqual((source.retried, grid.failed_pages()), (1, []))

    def test_closing_does_not_wait_for_a_slow_source(self):
        source = Thumbs()
        source.gate.clear()
        self.addCleanup(source.gate.set)
        grid = self.grid(source)
        self.draw(grid)
        start = time.monotonic()
        self.assertEqual(grid.handle("nav.cancel"), CLOSE)
        self.assertLess(time.monotonic() - start, 0.5)


if __name__ == "__main__":
    unittest.main()
