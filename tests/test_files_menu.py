"""The explorer's Actions menu offers only what can be done on what is shown."""
import os
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_files.availability import Facts, available, facts_of
from kurokkuwa_files.browser import BrowserState


class Menu(unittest.TestCase):
    def test_an_empty_folder_offers_nothing_to_act_on(self):
        with tempfile.TemporaryDirectory() as d:
            f = facts_of(BrowserState(d), clipboard=False, undo=False, two_lists=False, music=False)
            for action in ("browser.open", "file.copy", "file.trash", "select.all", "select.none", "file.paste", "file.undo",
                           "browser.back", "pane.switch", "file.extract", "media.stop"):
                self.assertFalse(available(action, f), action)
            for action in ("browser.new_folder", "browser.parent", "browser.search", "browser.sort"):
                self.assertTrue(available(action, f), action)

    def test_a_file_a_clipboard_and_the_history(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "sub").mkdir()
            Path(d, "sub", "a.zip").write_bytes(b"PK\x05\x06" + bytes(18))
            b = BrowserState(d)
            b.handle("browser.open")
            f = facts_of(b, clipboard=True, undo=True, two_lists=False, music=True)
            self.assertEqual(os.path.basename(b.path), "sub")
            for action in ("file.copy", "file.extract", "file.paste", "file.undo", "browser.back", "media.stop", "browser.edit"):
                self.assertTrue(available(action, f), action)

    def test_inside_an_archive_nothing_changes_it(self):
        f = Facts(entries=True, targets=("x.zip!/a",), archive=True, clipboard=True)
        for action in ("file.copy", "file.trash", "file.paste", "browser.new_folder", "browser.duplicates"):
            self.assertFalse(available(action, f), action)
        self.assertTrue(available("file.extract", f))


if __name__ == "__main__":
    unittest.main()
