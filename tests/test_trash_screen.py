import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_explorer.trash_screen import apply_retention, expired


class TrashScreenTests(LayoutCase):
    def trash_some(self, *names):
        for n in names:
            self.app.trash.trash(self.home / n)
        self.app.browser.reload()

    def test_the_list_shows_items_and_restore_puts_them_back(self):
        self.trash_some("file01.txt", "file02.txt")
        self.press("ctrl+shift+delete")
        layer = self.app.layers[-1]
        self.assertEqual(layer.context, "trash")
        self.assertEqual(len(layer._rows()), 2)
        self.press("enter")
        self.assertEqual(len(layer._rows()), 1)
        self.assertEqual(sum((self.home / n).exists() for n in ("file01.txt", "file02.txt")), 1)
        self.assertIn("Restored", self.app._toast)
        self.assertIn("file01.txt", [e.name for e in self.app.browser.entries]) if (self.home / "file01.txt").exists() else None

    def test_delete_for_good_asks_first(self):
        self.trash_some("file03.txt")
        self.press("ctrl+shift+delete")
        self.press("delete")
        self.assertEqual(len(self.app.layers), 2)                      # the question
        self.press("escape")
        self.assertEqual(len(self.app.layers[0]._rows()), 1)
        self.press("delete")
        self.press("down")
        self.press("enter")
        self.assertEqual(self.app.layers[0]._rows(), [])
        self.assertEqual(self.app.trash.entries(), [])

    def test_empty_with_and_without_confirmation(self):
        self.trash_some("file04.txt", "file05.txt")
        self.press("ctrl+shift+delete")
        self.press("shift+delete")
        self.press("down")
        self.press("enter")
        self.assertEqual(self.app.trash.entries(), [])
        self.press("escape")
        self.trash_some("file06.txt")
        self.app.settings_store.set("files.confirm_empty", False)
        self.press("ctrl+shift+delete")
        self.press("shift+delete")
        self.assertEqual(self.app.trash.entries(), [])
        self.press("shift+delete")
        self.assertIn("empty", self.app._toast)

    def test_the_trash_place_opens_the_screen(self):
        self.press("ctrl+p")
        rows = [r.label for r in self.app.layers[-1]._rows()]
        self.app.layers[-1].cursor = rows.index("Trash")
        self.press("enter")
        self.assertEqual(self.app.layers[-1].context, "trash")

    def test_retention(self):
        self.trash_some("file07.txt", "file08.txt")
        entries = self.app.trash.entries()
        now = time.time()
        self.assertEqual(expired(entries, 0, now + 10**8), [])
        self.assertEqual(len(expired(entries, 30, now + 31 * 86400)), 2)
        self.assertEqual(expired(entries, 30, now + 5 * 86400), [])
        self.assertEqual(apply_retention(self.app.trash, 30, now + 40 * 86400), 2)
        self.assertEqual(self.app.trash.entries(), [])

    def test_opening_the_screen_cleans_old_items_only_if_asked(self):
        self.trash_some("file09.txt")
        self.app.settings_store.set("files.trash_retention", "never")
        self.press("ctrl+shift+delete")
        self.assertEqual(len(self.app.trash.entries()), 1)


if __name__ == "__main__":
    unittest.main()
