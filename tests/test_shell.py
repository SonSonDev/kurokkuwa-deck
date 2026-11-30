"""What the apps share through AppShell, tested on a bare subclass (no window of any app)."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from zettai_core.appearance import Appearance
from zettai_core.keymap import Keymap
from zettai_ui.layers import MenuLayer
from zettai_ui.shell import SCALE_MAX, SCALE_MIN, AppShell
from zettai_ui.skin import skin_class, skin_keys


class Bare(AppShell):
    def __init__(self, folder: Path):
        pygame.display.init()
        self.screen = pygame.display.set_mode((800, 480))
        self.ppi = 160
        self.appearance = Appearance()
        self.shared_dir = folder
        self.keymap_path = folder / "keymap.json"
        self.use_default_keys = False
        self._apply_appearance()


class ShellTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.app = Bare(self.dir)

    def test_the_skin_and_the_metrics_follow_the_appearance_and_the_window(self):
        before = self.app.metrics
        self.app.appearance.ui_scale = 1.5
        self.app._apply_appearance()
        self.assertNotEqual(self.app.metrics, before)
        self.assertEqual(self.app.skin.key, self.app.appearance.skin)

    def test_choosing_a_look_applies_saves_and_announces_it(self):
        keys = skin_keys()
        other = keys[-1] if keys[-1] != self.app.skin.key else keys[0]
        variant = next(iter(skin_class(other).variants))
        self.app._set_look(other, variant)
        self.assertEqual((self.app.skin.key, self.app.skin.variant), (other, variant))
        self.assertTrue((self.dir / "appearance.json").exists())
        self.assertIn(self.app.skin.label, self.app.current_toast())

    def test_a_failed_save_says_so_instead_of_raising(self):
        with mock.patch.object(Appearance, "save", side_effect=OSError("read-only")):
            self.app._save_appearance()
        self.assertIn("read-only", self.app.current_toast())

    def test_the_look_menu_lists_every_variant_with_the_current_one_checked_and_under_the_cursor(self):
        menu = self.app._look_menu()
        self.assertIsInstance(menu, MenuLayer)
        self.assertEqual(menu.key, "look")
        checked = [i for i, item in enumerate(menu.items) if item.checked]
        self.assertEqual(checked, [menu.cursor])

    def test_the_interface_size_steps_stays_in_bounds_and_is_saved(self):
        self.app.appearance.ui_scale = 1.0
        self.app.scale_ui("app.scale_up")
        self.assertEqual(self.app.appearance.ui_scale, 1.1)
        for _ in range(40):
            self.app.scale_ui("app.scale_up")
        self.assertEqual(self.app.appearance.ui_scale, SCALE_MAX)
        for _ in range(60):
            self.app.scale_ui("app.scale_down")
        self.assertEqual(self.app.appearance.ui_scale, SCALE_MIN)
        self.assertTrue((self.dir / "appearance.json").exists())

    def test_a_notice_lasts_its_time_then_goes(self):
        self.app.toast("hello")
        self.assertEqual(self.app.current_toast(), "hello")
        with mock.patch("zettai_ui.shell.time.monotonic", return_value=time.monotonic() + self.app.TOAST_SECONDS + 1):
            self.assertEqual(self.app.current_toast(), "")

    def test_an_app_can_keep_a_notice_longer(self):
        class Slow(Bare):
            TOAST_SECONDS = 15
        app = Slow(self.dir)
        app.toast("x")
        self.assertGreater(app._toast_until - time.monotonic(), 14)

    def test_shortcuts_are_saved_except_in_a_default_keys_recovery_run(self):
        km = mock.Mock(spec=Keymap)
        self.app._save_keymap(km)
        km.save.assert_called_once_with(self.dir / "keymap.json")
        km.reset_mock()
        self.app.use_default_keys = True
        self.app._save_keymap(km)
        km.save.assert_not_called()


if __name__ == "__main__":
    unittest.main()
