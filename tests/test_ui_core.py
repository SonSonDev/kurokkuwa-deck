import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core.formatting import format_date, format_size
from kurokkuwa_core.appearance import Appearance, load_appearance
from kurokkuwa_core.paths import app_config_dir, migrate_config, shared_config_dir
from kurokkuwa_explorer.settings import Settings, load_settings
from kurokkuwa_ui.display import parse_wlr_randr
from kurokkuwa_ui.input import chord_from_event
from kurokkuwa_ui.metrics import make_metrics, scroll_to


def key(k, mod=0):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod, unicode="")


class MetricsTests(unittest.TestCase):
    def test_unit_follows_density(self):
        self.assertAlmostEqual(make_metrics(1280, 720, 160).u, 1.0)
        self.assertAlmostEqual(make_metrics(1280, 720, 295).u, 295 / 160)
        self.assertAlmostEqual(make_metrics(1280, 720, 160, 1.5).u, 1.5)

    def test_size_classes(self):
        self.assertEqual(make_metrics(1280, 720, 295).size_class, "medium")   # the uConsole in landscape
        self.assertEqual(make_metrics(720, 1280, 295).size_class, "compact")  # rotated
        self.assertEqual(make_metrics(1920, 1080, 96).size_class, "expanded")
        self.assertTrue(make_metrics(1280, 720).landscape)
        self.assertFalse(make_metrics(720, 1280).landscape)

    def test_bad_density_falls_back(self):
        self.assertAlmostEqual(make_metrics(100, 100, 0).u, 1.0)

    def test_px_is_at_least_one(self):
        self.assertEqual(make_metrics(100, 100, 40).px(1), 1)

    def test_scroll_to(self):
        self.assertEqual(scroll_to(0, 5, 3, 10), 3)
        self.assertEqual(scroll_to(5, 4, 3, 10), 4)
        self.assertEqual(scroll_to(5, 6, 3, 10), 5)
        self.assertEqual(scroll_to(9, 9, 3, 10), 7)   # never past the end
        self.assertEqual(scroll_to(3, 0, 5, 2), 0)


class DisplayTests(unittest.TestCase):
    def test_parse_wlr_randr(self):
        text = '''DSI-1 "(null) (null) (DSI-1)"
  Physical size: 62x110 mm
  Enabled: yes
  Modes:
    720x1280 px, 59.901001 Hz (preferred, current)
'''
        self.assertAlmostEqual(parse_wlr_randr(text), 1280 / 110 * 25.4, places=3)

    def test_parse_garbage(self):
        self.assertIsNone(parse_wlr_randr("nothing"))


class InputTests(unittest.TestCase):
    def test_chords(self):
        self.assertEqual(chord_from_event(key(pygame.K_RETURN)), "enter")
        self.assertEqual(chord_from_event(key(pygame.K_c, pygame.KMOD_LCTRL)), "ctrl+c")
        self.assertEqual(chord_from_event(key(pygame.K_c, pygame.KMOD_CTRL | pygame.KMOD_SHIFT)), "ctrl+shift+c")
        self.assertEqual(chord_from_event(key(pygame.K_SLASH, pygame.KMOD_LSHIFT)), "shift+/")
        self.assertEqual(chord_from_event(key(pygame.K_F5)), "f5")
        self.assertEqual(chord_from_event(key(pygame.K_KP_ENTER)), "enter")
        self.assertEqual(chord_from_event(key(pygame.K_KP1)), "1")
        self.assertEqual(chord_from_event(key(pygame.K_EQUALS, pygame.KMOD_CTRL)), "ctrl+=")

    def test_plus_key(self):
        self.assertEqual(chord_from_event(key(pygame.K_KP_PLUS)), "+")
        self.assertEqual(chord_from_event(key(pygame.K_KP_PLUS, pygame.KMOD_CTRL)), "ctrl++")

    def test_ignored_events(self):
        self.assertIsNone(chord_from_event(key(pygame.K_LSHIFT, pygame.KMOD_SHIFT)))
        self.assertIsNone(chord_from_event(pygame.event.Event(pygame.KEYUP, key=pygame.K_a, mod=0)))
        self.assertIsNone(chord_from_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(0, 0))))


class FormattingTests(unittest.TestCase):
    def test_size(self):
        self.assertEqual(format_size(0), "0 B")
        self.assertEqual(format_size(999), "999 B")
        self.assertEqual(format_size(1500), "1.5 kB")
        self.assertEqual(format_size(34_000_000), "34 MB")
        self.assertEqual(format_size(2_500_000_000), "2.5 GB")

    def test_date(self):
        self.assertEqual(format_date(0), "")
        self.assertEqual(len(format_date(1_700_000_000)), 16)
        self.assertEqual(len(format_date(1_700_000_000, short=True)), 10)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "cfg" / "settings.json"

    def test_defaults_when_missing(self):
        self.assertEqual(load_settings(self.path), Settings())

    def test_round_trip(self):
        s = Settings(view="grid", show_hidden=True, sort_key="size", sort_reverse=True, dirs_first=False)
        s.save(self.path)
        self.assertEqual(load_settings(self.path), s)

    def test_invalid_values_are_replaced(self):
        self.path.parent.mkdir()
        self.path.write_text('{"view": "tree", "show_hidden": "yes", "sort_key": 3, "dirs_first": false}')
        s = load_settings(self.path)
        self.assertEqual((s.view, s.show_hidden, s.sort_key, s.dirs_first), ("list", False, "name", False))

    def test_damaged_file(self):
        self.path.parent.mkdir()
        self.path.write_text("{")
        s = load_settings(self.path)
        self.assertEqual(s, Settings())
        self.assertEqual(len(s.problems), 1)


class AppearanceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "shared" / "appearance.json"

    def test_defaults_and_round_trip(self):
        self.assertEqual(load_appearance(self.path), Appearance())
        a = Appearance(skin="swiss", variant="dark", ui_scale=1.3)
        a.save(self.path)
        self.assertEqual(load_appearance(self.path), a)

    def test_invalid_values(self):
        self.path.parent.mkdir()
        self.path.write_text('{"skin": 5, "variant": null, "ui_scale": 99}')
        a = load_appearance(self.path)
        self.assertEqual((a.skin, a.variant, a.ui_scale), (Appearance().skin, "", 2.0))

    def test_damaged_file(self):
        self.path.parent.mkdir()
        self.path.write_text("[1,")
        a = load_appearance(self.path)
        self.assertEqual((a.skin, len(a.problems)), (Appearance().skin, 1))


class PathsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old_env = os.environ.get("KUROKKUWA_CONFIG_ROOT")
        os.environ["KUROKKUWA_CONFIG_ROOT"] = tmp.name
        self.addCleanup(lambda: os.environ.pop("KUROKKUWA_CONFIG_ROOT") if self.old_env is None else os.environ.update(KUROKKUWA_CONFIG_ROOT=self.old_env))
        self.root = Path(tmp.name)

    def test_folders(self):
        self.assertEqual(shared_config_dir(), self.root / "kurokkuwa")
        self.assertEqual(app_config_dir("kurokkuwa-explorer"), self.root / "kurokkuwa-explorer")

    def test_a_renamed_apps_config_is_moved_once(self):
        (self.root / "old-name").mkdir()
        (self.root / "old-name" / "keymap.json").write_text("{}")
        self.assertTrue(migrate_config("old-name", "new-name"))
        self.assertTrue((self.root / "new-name" / "keymap.json").exists())
        self.assertFalse((self.root / "old-name").exists())
        self.assertFalse(migrate_config("old-name", "new-name"))          # nothing left to move

    def test_an_existing_new_config_is_never_overwritten(self):
        (self.root / "old-name").mkdir()
        (self.root / "new-name").mkdir()
        (self.root / "new-name" / "keymap.json").write_text("mine")
        self.assertFalse(migrate_config("old-name", "new-name"))
        self.assertEqual((self.root / "new-name" / "keymap.json").read_text(), "mine")
        self.assertTrue((self.root / "old-name").exists())


if __name__ == "__main__":
    unittest.main()
