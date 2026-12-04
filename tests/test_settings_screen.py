"""The settings screen: groups under their category, settings under their section, headings never selectable."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core import settings_defs  # noqa: F401 - registers the toolkit's settings
from kurokkuwa_core.settings_schema import REGISTRY
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.settings_layer import SettingsLayer
from kurokkuwa_ui.skin import make_skin, skin_keys


def layer() -> SettingsLayer:
    return SettingsLayer(SettingsStore(None))


def labels(sl: SettingsLayer, kind: str) -> list[str]:
    return [row.label for row, _, _ in sl._entries() if row.kind == kind]


def enter(sl: SettingsLayer, group_title: str) -> None:
    """Move onto a group by its title and open it, with the keys a user would press."""
    for _ in range(40):
        row = sl._entries()[sl._current()[0]][0]
        if row.label == group_title:
            sl.handle("settings.activate")
            return
        sl.handle("nav.down")
    raise AssertionError(f"{group_title!r} not reachable")


class GroupListTests(unittest.TestCase):
    def test_groups_are_listed_under_their_category_heading(self):
        sl = layer()
        rows = [(row.kind, row.label) for row, _, _ in sl._entries()]
        self.assertEqual(rows[0], ("header", "General"))
        headers = [label for kind, label in rows if kind == "header"]
        self.assertEqual(headers, ["General", "Controls", "Files", "Media", "Apps"])
        files = rows.index(("header", "Files"))
        self.assertEqual([label for kind, label in rows[files + 1:files + 5]], ["Browsing", "Search", "File operations", "Organisation"])

    def test_headings_are_never_selectable_and_the_cursor_starts_on_a_group(self):
        sl = layer()
        entries = sl._entries()
        for i in sl._selectable():
            self.assertEqual(entries[i][0].kind, "action")
        first = entries[sl._current()[0]][0]
        self.assertEqual((first.kind, first.label), ("action", "Interface"))

    def test_the_cursor_walks_every_group_and_only_groups(self):
        sl = layer()
        seen = []
        for _ in range(len(sl._selectable()) + 3):
            seen.append(sl._entries()[sl._current()[0]][0].label)
            sl.handle("nav.down")
        self.assertEqual(seen[:len(sl._selectable())], [g.title for g in REGISTRY.ordered_groups()])
        self.assertEqual(seen[-1], seen[-2])   # stops at the last group

    def test_changed_settings_are_counted_on_their_group(self):
        sl = layer()
        sl.store.set("trackball.invert", True)
        row = next(row for row, _, g in sl._entries() if g == "trackball")
        self.assertEqual((row.keys, row.customized), ("1 changed", True))


class GroupScreenTests(unittest.TestCase):
    def test_a_divided_group_shows_section_headings_then_advanced_ones(self):
        sl = layer()
        enter(sl, "Comics")
        self.assertEqual(labels(sl, "header"), ["Pages", "Strips", "Motion", "Advanced · Pages", "Advanced · Strips"])
        entries = sl._entries()
        self.assertEqual(entries[0][0].kind, "header")                    # the screen opens on a heading,
        self.assertEqual(entries[sl._current()[0]][0].label, "Page layout")  # the cursor on the first setting
        self.assertEqual(len(sl._selectable()), 14)

    def test_dependent_settings_share_a_section(self):
        sl = layer()
        enter(sl, "Comics")
        rows = [(row.kind, row.label) for row, _, _ in sl._entries()]
        strips = rows.index(("header", "Strips"))
        self.assertEqual([label for _, label in rows[strips + 1:strips + 2]], ["Strip step based on"])
        adv = rows.index(("header", "Advanced · Strips"))
        self.assertEqual([label for _, label in rows[adv + 1:adv + 3]], ["Strip scroll step", "Strip Page Down step"])

    def test_a_small_group_has_no_section_headings_only_advanced(self):
        sl = layer()
        enter(sl, "Pictures")
        self.assertEqual(labels(sl, "header"), ["Advanced"])
        sl2 = layer()
        enter(sl2, "Launcher")
        self.assertEqual(labels(sl2, "header"), [])

    def test_the_cursor_crosses_sections_and_the_advanced_block(self):
        sl = layer()
        enter(sl, "Browsing")
        seen = []
        for _ in range(len(sl._selectable())):
            seen.append(sl._entries()[sl._current()[0]][0].label)
            sl.handle("nav.down")
        self.assertEqual(seen[0], "Show files as")
        self.assertEqual(seen[-1], "Largest picture previewed")
        self.assertEqual(len(seen), len(set(seen)))

    def test_escape_goes_back_to_the_groups_then_closes(self):
        sl = layer()
        enter(sl, "Comics")
        self.assertIsNone(sl.handle("nav.cancel"))
        self.assertIsNone(sl.group)
        self.assertEqual(sl.handle("nav.cancel"), "close")

    def test_changing_a_value_and_restoring_the_whole_group(self):
        sl = layer()
        enter(sl, "Comics")
        sl.handle("nav.right")                       # Page layout: single -> double
        self.assertEqual(sl.store.get("comics.layout"), "double")
        sl.handle("settings.reset_group")
        self.assertEqual(sl.store.get("comics.layout"), "single")


class DrawingTests(unittest.TestCase):
    def painter(self, w, h, skin="silkscreen"):
        pygame.display.init()
        pygame.font.init()
        return Painter(pygame.Surface((w, h)), make_skin(skin, None), make_metrics(w, h, 295 if w > 900 else 160))

    def test_every_screen_draws_in_every_skin_and_size(self):
        for skin in skin_keys():
            for w, h in ((1280, 720), (720, 1280), (800, 480)):
                p = self.painter(w, h, skin)
                sl = layer()
                sl.draw(p)
                for group in [g.title for g in REGISTRY.ordered_groups()]:
                    sl.group = None
                    enter(sl, group)
                    sl.draw(p)
                    for _ in range(len(sl._selectable())):
                        sl.handle("nav.down")
                        sl.draw(p)

    def test_the_heading_of_a_section_scrolls_into_view_with_its_first_setting(self):
        p = self.painter(800, 480)
        sl = layer()
        enter(sl, "Browsing")
        sl.draw(p)
        for _ in range(len(sl._selectable())):      # to the end...
            sl.handle("nav.down")
        sl.draw(p)
        for _ in range(len(sl._selectable())):      # ...and all the way back up
            sl.handle("nav.up")
            sl.draw(p)
        self.assertEqual(sl.top, 0)                  # the first heading is on screen again, not cut off above the first setting

    def test_each_first_setting_of_a_section_shows_its_heading(self):
        p = self.painter(800, 480)
        sl = layer()
        enter(sl, "Browsing")
        visible = None
        for _ in range(len(sl._selectable())):
            sl.draw(p)
            entries = sl._entries()
            row = sl._current()[0]
            if row > 0 and entries[row - 1][0].kind == "header":
                visible = range(sl.top, sl.top + 40)
                self.assertIn(row - 1, visible)
                self.assertGreaterEqual(row - 1, sl.top, "the heading is above the screen")
            sl.handle("nav.down")


if __name__ == "__main__":
    unittest.main()
