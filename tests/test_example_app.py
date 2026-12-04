"""The example app (examples/hello) is the proof that the toolbox is enough to write an app, so it must keep working and must
build on the shared names only."""
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "examples"))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from hello.app import App
from kurokkuwa_ui.layers import HelpLayer, KeymapLayer, MenuLayer
from kurokkuwa_ui.skin import skin_keys

SIZES = ((1280, 720), (720, 1280), (800, 480), (1920, 1080))


def key(code):
    return pygame.event.Event(pygame.KEYDOWN, key=code, mod=0)


class ExampleAppTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        pygame.display.init()
        self.addCleanup(pygame.display.quit)
        self.app = self.make((1280, 720))

    def make(self, size):
        return App(pygame.display.set_mode(size), cfg_dir=self.dir / "c", shared_dir=self.dir / "s", ppi=160)

    def test_it_uses_the_toolbox_only_through_its_shared_names(self):
        for path in (ROOT / "examples" / "hello").glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.ImportFrom) and node.module and not node.level and node.module.startswith("kurokkuwa_"):
                    self.assertTrue(node.module.endswith(".shared"), f"{path.name} imports {node.module}")

    def test_it_draws_at_every_window_size_in_every_skin(self):
        for size in SIZES:
            app = self.make(size)
            for skin in skin_keys():
                app.appearance.skin = skin
                app._apply_appearance()
                app.draw()

    def test_enter_counts_and_the_notice_says_so_and_backspace_starts_again(self):
        self.app.handle_event(key(pygame.K_RETURN))
        self.app.handle_event(key(pygame.K_RETURN))
        self.assertEqual(self.app.count, 2)
        self.assertEqual(self.app.current_toast(), "Counted 2")
        self.app.handle_event(key(pygame.K_BACKSPACE))
        self.assertEqual(self.app.count, 0)

    def test_the_actions_menu_the_help_and_the_shortcut_editor_come_with_the_shell(self):
        self.app.run_action("app.menu")
        self.assertIsInstance(self.app.layers.top, MenuLayer)
        self.app.draw()
        self.app.run_action("app.menu")
        self.assertEqual(self.app.layers, [])
        self.app.run_action("app.help")
        self.assertIsInstance(self.app.layers.top, HelpLayer)
        self.app.layers.clear()
        self.app.run_action("app.keymap")
        self.assertIsInstance(self.app.layers.top, KeymapLayer)

    def test_an_open_menu_gets_the_keys_instead_of_the_counter(self):
        self.app.run_action("app.menu")
        self.app.handle_event(key(pygame.K_ESCAPE))
        self.assertEqual((self.app.layers, self.app.count), ([], 0))

    def test_the_look_and_the_size_are_remembered_for_the_next_start(self):
        self.app.run_action("app.scale_up")
        self.app.run_action("app.theme")
        again = self.make((1280, 720))
        self.assertEqual(again.appearance.ui_scale, self.app.appearance.ui_scale)
        self.assertEqual(again.appearance.variant, self.app.appearance.variant)

    def test_quit_stops_the_loop(self):
        self.app.run_action("app.quit")
        self.assertFalse(self.app.running)


if __name__ == "__main__":
    unittest.main()
