"""The settings page: two columns when wide, the running app's groups first, action rows only where they can run."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core import settings_defs, settings_defs_comics  # noqa: F401 - registers the toolkit's settings
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.settings_layer import SettingsLayer
from kurokkuwa_ui.skin import make_skin, skin_keys


def layer(**kw) -> SettingsLayer:
    return SettingsLayer(SettingsStore(None), own=("silentfill",), own_title="Silent Fill", **kw)


class Order(unittest.TestCase):
    def test_own_groups_come_first_then_the_shared_ones_then_the_others(self):
        rows = [(row.kind, row.label) for row, _, _ in layer()._entries()]
        self.assertEqual(rows[:3], [("header", "Silent Fill"), ("action", "Silent Fill"), ("header", "General")])
        headings = [label for kind, label in rows if kind == "header"]
        self.assertEqual(headings, ["Silent Fill", "General", "Controls", "Other apps"])


class Rows(unittest.TestCase):
    def test_an_action_the_app_cannot_run_is_not_shown(self):
        keys = [s.key for _, s, _ in layer(can_run=lambda a: a == "items.server")._group_entries("silentfill") if s]
        self.assertIn("silentfill.server", keys)
        self.assertNotIn("silentfill.logout", keys)


class Columns(unittest.TestCase):
    def test_right_goes_into_the_column_and_cancel_comes_back(self):
        sl = layer()
        sl.handle("nav.right")
        self.assertEqual(sl.group, "silentfill")
        sl.handle("nav.cancel")
        self.assertIsNone(sl.group)

    def test_both_shapes_draw_in_every_theme(self):
        pygame.display.init()
        pygame.font.init()
        for key in skin_keys():
            for size in ((1280, 720), (720, 1280), (480, 320)):
                p = Painter(pygame.Surface(size), make_skin(key, None), make_metrics(*size, 295))
                sl = layer()
                sl.draw(p)
                sl.handle("settings.activate")
                for _ in range(12):
                    sl.handle("nav.down")
                    sl.draw(p)


if __name__ == "__main__":
    unittest.main()
