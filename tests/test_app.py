import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from zettai_explorer.app import App
from zettai_explorer.ui.overlays import HelpOverlay, KeymapOverlay, MenuOverlay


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
        self.app = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, ppi=295)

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
        self.assertIsInstance(self.app.overlays[-1], HelpOverlay)
        self.press("shift+/")
        self.assertEqual(self.app.overlays, [])
        self.press("f1", "escape")
        self.assertEqual(self.app.overlays, [])

    def test_keys_do_not_leak_to_the_browser_behind_a_layer(self):
        self.press("tab")
        self.assertIsInstance(self.app.overlays[-1], MenuOverlay)
        self.press("down", "down")
        self.assertEqual(self.app.browser.cursor, 0)
        self.press("escape")
        self.assertEqual(self.app.overlays, [])

    def test_actions_menu_runs_an_action(self):
        self.press("tab")
        menu = self.app.overlays[-1]
        idx = [i.label for i in menu.items].index("List / grid")
        menu.cursor = idx
        self.press("enter")
        self.assertEqual((self.app.overlays, self.app.browser.view), ([], "grid"))

    def test_view_and_hidden_choices_are_saved(self):
        self.press("v", "ctrl+h")
        saved = json.loads((self.cfg / "settings.json").read_text())
        self.assertEqual((saved["view"], saved["show_hidden"]), ("grid", True))

    def test_rebinding_a_key_in_the_editor_changes_behaviour_and_is_saved(self):
        self.press("ctrl+k")
        editor = self.app.overlays[-1]
        self.assertIsInstance(editor, KeymapOverlay)
        ids = [a.id for a in editor.editor.actions]
        editor.editor.cursor = ids.index("select.all")
        self.press("enter")            # keymap.rebind: starts capturing
        self.assertTrue(editor.wants_raw_keys)
        self.press("f9")               # read raw, not resolved
        self.press("escape")           # leave the editor
        self.assertEqual(self.app.overlays, [])
        self.press("f9")
        self.assertEqual(len(self.app.browser.selected), 3)
        self.press("ctrl+a")           # the old key no longer does it
        saved = json.loads((self.cfg / "keymap.json").read_text())
        self.assertEqual(saved["bindings"]["select.all"], ["f9"])

    def test_saved_keymap_is_loaded_at_start(self):
        self.cfg.mkdir(exist_ok=True)
        (self.cfg / "keymap.json").write_text('{"version": 1, "bindings": {"select.all": ["f9"]}}')
        app = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, ppi=295)
        app.on_chord("f9")
        self.assertEqual(len(app.browser.selected), 3)

    def test_default_keys_flag_ignores_and_never_overwrites_the_file(self):
        self.cfg.mkdir(exist_ok=True)
        (self.cfg / "keymap.json").write_text('{"version": 1, "bindings": {"select.all": ["f9"]}}')
        app = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, ppi=295, use_default_keys=True)
        app.on_chord("f9")
        self.assertEqual(len(app.browser.selected), 0)
        app.on_chord("ctrl+k")
        app.overlays[-1].editor.clear()
        self.assertIn("f9", (self.cfg / "keymap.json").read_text())

    def test_unimplemented_action_says_so(self):
        self.press("f2")
        self.assertIn("not available yet", self.app._toast)

    def test_theme_and_scale_keys(self):
        before = self.app.theme.key
        self.press("ctrl+t")
        self.assertNotEqual(self.app.theme.key, before)
        u = self.app.metrics.u
        self.press("ctrl+=")
        self.assertGreater(self.app.metrics.u, u)

    def test_renders_at_every_size_and_every_layer(self):
        for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (800, 480, 160), (1920, 1080, 96), (320, 240, 96)):
            screen = pygame.display.set_mode((w, h))
            app = App(screen, start_dir=str(self.home), cfg_dir=self.cfg / f"c{w}", ppi=ppi)
            for chords in (["shift+/"], ["escape", "tab"], ["escape", "ctrl+k"], ["escape", "v"], ["s"]):
                for c in chords:
                    app.on_chord(c)
                app.draw()

    def test_empty_and_unreadable_folders_render(self):
        empty = self.home / "one"
        app = App(self.screen, start_dir=str(empty), cfg_dir=self.cfg / "e", ppi=295)
        app.draw()
        os.rmdir(empty)
        app.on_chord("f5")
        app.draw()
        self.assertIsNotNone(app.browser.error)


if __name__ == "__main__":
    unittest.main()
