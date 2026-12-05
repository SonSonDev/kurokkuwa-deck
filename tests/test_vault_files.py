"""The explorer and the vault: what its rules hold is not listed, previewed or completed while it is closed."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from kurokkuwa_files.app import App
from kurokkuwa_files.navigation import check_path, complete_path
from kurokkuwa_files.preview import PreviewLimits, build_preview
from kurokkuwa_files.text_editor import TextEditorLayer
from kurokkuwa_media.progress import close_stores

CODE = ["up", "up", "down", "down", "left", "right"]


class FilesVaultTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        (self.home / "secret" / "deeper").mkdir(parents=True)
        (self.home / "secret" / "a.cbz").write_text("x")
        (self.home / "open").mkdir()
        (self.home / "note.txt").write_text("x")
        os.symlink(self.home / "secret", self.home / "way-in")
        self.cfg = self.root / "cfg"
        self.screen = pygame.display.set_mode((1280, 720))
        self.app = self.make()
        self.app.vault.set_code(CODE)
        self.app.watch_vault(force=True)

    def make(self, start=None):
        app = App(self.screen, start_dir=str(start or self.home), cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295,
                  use_default_keys=True, cache_dir=self.root / "cache")
        self.addCleanup(close_stores)
        self.addCleanup(app.shutdown)
        return app

    def press(self, *chords):
        for chord in chords:
            self.app.on_chord(chord)
            self.app.layers.reap()
        self.app.draw()

    def names(self):
        return sorted(e.name for e in self.app.browser.entries)

    def put(self, name):
        self.app.browser.focus_name(name)
        self.press("alt+v", "enter")

    def lock(self):
        self.press("ctrl+alt+v")

    def open_vault(self):
        self.press("ctrl+alt+v", *CODE, "enter")

    def test_a_folder_put_from_the_explorer_disappears_when_locked_and_comes_back(self):
        self.put("secret")
        self.assertIn("secret", self.names())
        self.lock()
        self.assertEqual(self.names(), ["note.txt", "open"])          # the link into it goes too
        self.open_vault()
        self.assertEqual(self.names(), ["note.txt", "open", "secret", "way-in"])

    def test_it_stays_hidden_in_a_new_window(self):
        self.put("secret")
        self.lock()
        self.app = self.make(start=self.home / "secret" / "deeper")
        self.assertEqual(self.app.browser.path, str(self.home))
        self.assertNotIn("secret", self.names())

    def test_locking_inside_leaves_the_folder_and_forgets_the_way_back(self):
        self.put("secret")
        self.app.browser._go(str(self.home / "secret"))
        self.app.browser._go(str(self.home / "secret" / "deeper"))
        self.lock()
        self.assertEqual(self.app.browser.path, str(self.home))
        for chord in ("alt+left", "alt+left"):
            self.press(chord)
        self.assertNotIn("secret", self.app.browser.path)
        self.assertFalse(self.app.browser._go(str(self.home / "secret")))
        self.assertFalse(self.app.browser._go(str(self.home / "way-in")))

    def test_completion_go_to_and_folder_preview_say_nothing(self):
        self.put("secret")
        self.lock()
        shown, base = self.app.browser.shown, str(self.home)
        self.assertEqual(complete_path("sec", base, shown=shown), "sec")
        self.assertEqual(check_path("secret/a.cbz", base, shown), "missing")
        preview = build_preview(self.home, PreviewLimits(shown=shown))
        self.assertFalse([line for line in preview.text if line.startswith(("secret", "way-in"))])

    def test_a_closed_vault_does_not_offer_the_action(self):
        self.put("secret")
        self.lock()
        self.assertNotIn("browser.vault", self.app._available_actions())
        self.press("alt+v")
        self.assertFalse(self.app.layers)

    def test_a_held_folder_stays_held_after_a_rename(self):
        self.put("secret")
        os.rename(self.home / "secret", self.home / "other")
        self.app.files._follow([(self.home / "secret", self.home / "other")])
        self.app.browser.reload()
        self.lock()
        self.assertNotIn("other", self.names())

    def test_the_folder_being_shown_can_be_put_in_and_taken_out(self):
        self.app.browser._go(str(self.home / "open"))
        self.press("alt+v", "enter")                      # empty folder: only "this folder" is offered
        self.lock()
        self.assertEqual(self.app.browser.path, str(self.home))
        self.assertNotIn("open", self.names())
        self.open_vault()
        self.app.browser._go(str(self.home / "open"))
        self.press("alt+v", "enter")
        self.lock()
        self.assertEqual(self.app.browser.path, str(self.home / "open"))

    def test_unsaved_work_is_kept_behind_the_prompt(self):
        self.put("secret")
        editor = TextEditorLayer.__new__(TextEditorLayer)
        self.app.layers.append(editor)
        self.app.vault.lock()
        self.app.watch_vault(force=True)
        self.assertIsNotNone(self.app.door)
        self.assertIn(editor, self.app.layers)
        self.app.vault.unlock(CODE, None)
        self.app.watch_vault(force=True)
        self.assertIsNone(self.app.door)


if __name__ == "__main__":
    unittest.main()
