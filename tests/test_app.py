import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_files.app import App
from kurokkuwa_ui.layers import HelpLayer, KeymapLayer, MenuLayer


class AppRoutingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        (self.home / "one").mkdir(parents=True)
        (self.home / "two").mkdir()
        (self.home / "f.txt").write_text("x")
        self.cfg = self.root / "cfg"
        self.screen = pygame.display.set_mode((1280, 720))
        self.app = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295)

    def press(self, *chords):
        for c in chords:
            self.app.on_chord(c)
        self.app.draw()  # every state must also render

    def test_navigation_through_the_keymap(self):
        self.press("down", "enter")
        self.assertEqual(self.app.browser.path, str(self.home / "two"))
        self.press("backspace")
        self.assertEqual(self.app.browser.path, str(self.home))

    def test_help_opens_and_closes_with_the_same_key_or_escape(self):
        self.press("shift+/")
        self.assertIsInstance(self.app.layers[-1], HelpLayer)
        self.press("shift+/")
        self.assertEqual(self.app.layers, [])
        self.press("f1", "escape")
        self.assertEqual(self.app.layers, [])

    def test_keys_do_not_leak_to_the_browser_behind_a_layer(self):
        self.press("tab")
        self.assertIsInstance(self.app.layers[-1], MenuLayer)
        self.press("down", "down")
        self.assertEqual(self.app.browser.cursor, 0)
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def open_section(self, title):
        self.press("tab")
        menu = self.app.layers[-1]
        menu.cursor = [i.label for i in menu.items].index(title)
        self.press("enter")
        return self.app.layers[-1]

    def test_actions_menu_opens_on_sections_then_runs_an_action(self):
        self.press("tab")
        self.assertLess(len(self.app.layers[-1].items), 14)             # a short list of sections, not every action
        self.press("escape")
        section = self.open_section("View")
        idx = [i.label for i in section.items].index("List / grid")
        section.cursor = idx
        self.press("enter")
        self.assertEqual((self.app.layers, self.app.browser.view), ([], "grid"))

    def test_escape_in_a_section_goes_back_to_the_sections(self):
        section = self.open_section("Select")
        self.assertEqual(section.title, "Select")
        self.press("escape")
        self.assertEqual(self.app.layers[-1].key, "actions")
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_every_menu_action_has_a_section(self):
        from kurokkuwa_files.action_groups import IN_SETTINGS, grouped
        sections = grouped([a for a in self.app._available_actions() if a not in IN_SETTINGS])
        self.assertTrue(set(IN_SETTINGS) <= set(self.app.settings_actions()))     # what is not in the menu runs from the settings
        self.assertNotIn("more", [key for key, _title, _ids in sections])

    def test_view_and_hidden_choices_are_saved(self):
        self.press("v", "ctrl+h")
        saved = json.loads((self.cfg / "shared" / "settings.json").read_text())["values"]
        self.assertEqual((saved["explorer.view"], saved["explorer.show_hidden"]), ("grid", True))

    def test_rebinding_a_key_in_the_editor_changes_behaviour_and_is_saved(self):
        self.press("ctrl+k")
        editor = self.app.layers[-1]
        self.assertIsInstance(editor, KeymapLayer)
        ids = [a.id for a in editor.editor.actions]
        editor.editor.cursor = ids.index("select.all")
        self.press("enter")            # keymap.rebind: starts capturing
        self.assertTrue(editor.wants_raw_keys)
        self.press("f9")               # read raw, not resolved
        self.press("escape")           # leave the editor
        self.assertEqual(self.app.layers, [])
        self.press("f9")
        self.assertEqual(len(self.app.browser.selected), 3)
        self.press("ctrl+a")           # the old key no longer does it
        saved = json.loads((self.cfg / "keymap.json").read_text())
        self.assertEqual(saved["bindings"]["select.all"], ["f9"])

    def test_saved_keymap_is_loaded_at_start(self):
        self.cfg.mkdir(exist_ok=True)
        (self.cfg / "keymap.json").write_text('{"version": 1, "bindings": {"select.all": ["f9"]}}')
        app = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295)
        app.on_chord("f9")
        self.assertEqual(len(app.browser.selected), 3)

    def test_default_keys_flag_ignores_and_never_overwrites_the_file(self):
        self.cfg.mkdir(exist_ok=True)
        (self.cfg / "keymap.json").write_text('{"version": 1, "bindings": {"select.all": ["f9"]}}')
        app = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295, use_default_keys=True)
        app.on_chord("f9")
        self.assertEqual(len(app.browser.selected), 0)
        app.on_chord("ctrl+k")
        app.layers[-1].editor.clear()
        self.assertIn("f9", (self.cfg / "keymap.json").read_text())

    def test_unimplemented_action_says_so(self):
        self.app.run_action("viewer.next")
        self.assertIn("not available yet", self.app._toast)

    def test_colours_and_scale_keys_are_saved_in_the_shared_appearance(self):
        before = self.app.skin.variant
        self.press("ctrl+shift+t")
        self.assertNotEqual(self.app.skin.variant, before)
        u = self.app.metrics.u
        self.press("ctrl+=")
        self.assertGreater(self.app.metrics.u, u)
        saved = json.loads((self.cfg / "shared" / "appearance.json").read_text())
        self.assertEqual((saved["variant"], saved["ui_scale"]), (self.app.skin.variant, 1.1))

    def test_appearance_menu_switches_skin(self):
        self.press("ctrl+t")
        menu = self.app.layers[-1]
        self.assertIsInstance(menu, MenuLayer)
        target = next(i for i, it in enumerate(menu.items) if it.label.startswith("Swiss · dark"))
        menu.cursor = target
        self.press("enter")
        self.assertEqual((self.app.skin.key, self.app.skin.variant), ("swiss", "dark"))
        self.assertEqual(self.app.layers, [])
        self.press("v")  # still fully usable after the swap
        self.assertEqual(self.app.browser.view, "grid")

    def test_every_skin_runs_the_whole_app(self):
        from kurokkuwa_ui.skin import skin_class, skin_keys
        for key in skin_keys():
            for variant in skin_class(key).variants:
                app = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg / f"{key}{variant}",
                          shared_dir=self.cfg / f"{key}{variant}" / "s", ppi=295)
                app._set_look(key, variant)
                for chords in (["shift+/"], ["escape", "tab"], ["escape", "ctrl+t"], ["escape", "ctrl+k"], ["escape", "v"], ["s"]):
                    for c in chords:
                        app.on_chord(c)
                    app.draw()
                    app.layers.clear()

    def test_renders_at_every_size_and_every_layer(self):
        for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (800, 480, 160), (1920, 1080, 96), (320, 240, 96)):
            screen = pygame.display.set_mode((w, h))
            app = App(screen, start_dir=str(self.home), cfg_dir=self.cfg / f"c{w}", shared_dir=self.cfg / f"c{w}" / "shared", ppi=ppi)
            for chords in (["shift+/"], ["escape", "tab"], ["escape", "ctrl+k"], ["escape", "v"], ["s"]):
                for c in chords:
                    app.on_chord(c)
                app.draw()

    def test_empty_and_unreadable_folders_render(self):
        empty = self.home / "one"
        app = App(self.screen, start_dir=str(empty), cfg_dir=self.cfg / "e", shared_dir=self.cfg / "e" / "shared", ppi=295)
        app.draw()
        os.rmdir(empty)
        app.on_chord("f5")
        app.draw()
        self.assertIsNotNone(app.browser.error)


if __name__ == "__main__":
    unittest.main()


class ViewSettingsTests(unittest.TestCase):
    """The folder view (view, hidden files, sort) lives in the shared settings registry."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        (self.home / "a.txt").write_text("x")
        (self.home / ".hid").write_text("x")
        self.cfg = self.root / "cfg"
        self.screen = pygame.display.set_mode((1280, 720))

    def make(self):
        return App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295)

    def test_the_old_explorer_file_is_taken_over_once(self):
        self.cfg.mkdir()
        (self.cfg / "settings.json").write_text('{"view": "grid", "show_hidden": true, "sort_key": "size", "sort_reverse": true}')
        app = self.make()
        self.assertEqual((app.browser.view, app.browser.show_hidden, app.browser.sort.key.value, app.browser.sort.reverse),
                         ("grid", True, "size", True))
        self.assertFalse((self.cfg / "settings.json").exists())
        self.assertTrue((self.cfg / "settings.json.migrated").exists())
        again = self.make()  # next launch reads the shared settings, the old file is gone
        self.assertEqual((again.browser.view, again.browser.sort.key.value), ("grid", "size"))

    def test_an_unreadable_old_file_is_left_alone(self):
        self.cfg.mkdir()
        (self.cfg / "settings.json").write_text("{")
        app = self.make()
        self.assertEqual(app.browser.view, "list")
        self.assertTrue((self.cfg / "settings.json").exists())

    def test_what_the_user_does_in_the_explorer_is_remembered(self):
        app = self.make()
        app.on_chord("v")
        self.assertEqual(app.settings_store.get("explorer.view"), "grid")
        self.assertEqual(self.make().browser.view, "grid")

    def test_the_settings_screen_changes_every_list(self):
        app = self.make()
        self.assertNotIn(".hid", [e.name for e in app.browser.entries])
        app.settings_store.set("explorer.show_hidden", True)
        app.settings_store.set("explorer.sort_reverse", True)
        for b in app.browsers:
            self.assertTrue(b.show_hidden and b.sort.reverse)
        self.assertIn(".hid", [e.name for e in app.browser.entries])
