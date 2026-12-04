import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_files.navigation import check_path, complete_path, resolve_path


class PathHelperTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name).resolve()
        for d in ("Documents", "Downloads", "Music", ".config"):
            (self.r / d).mkdir()
        (self.r / "Documents" / "report.txt").write_text("x")
        (self.r / "Documents" / "reply.txt").write_text("x")

    def test_resolve(self):
        self.assertEqual(resolve_path("..", str(self.r / "Music")), self.r)
        self.assertEqual(resolve_path("~", "/x"), Path(os.path.expanduser("~")))
        self.assertEqual(resolve_path("/a/./b/../c", "/x"), Path("/a/c"))
        self.assertEqual(resolve_path("Music", str(self.r)), self.r / "Music")

    def test_check(self):
        base = str(self.r)
        self.assertEqual(check_path("Music", base), "")
        self.assertEqual(check_path("Documents/report.txt", base), "")
        self.assertEqual(check_path("nope", base), "missing")
        self.assertEqual(check_path("", base), "missing")

    def test_complete(self):
        base = str(self.r)
        self.assertEqual(complete_path("Mu", base), "Music/")                       # a single folder gets its slash
        self.assertEqual(complete_path("Do", base), "Do")                           # ambiguous, no common longer start
        self.assertEqual(complete_path("Documents/re", base), "Documents/rep")      # report.txt and reply.txt share "rep"
        self.assertEqual(complete_path("Documents/rep", base), "Documents/rep")     # no longer common start
        self.assertEqual(complete_path("Documents/repo", base), "Documents/report.txt")
        self.assertEqual(complete_path(str(self.r) + "/Mus", base), str(self.r) + "/Music/")
        self.assertEqual(complete_path("zzz", base), "zzz")
        self.assertEqual(complete_path("", base), "")
        self.assertEqual(complete_path("Do", base).startswith("."), False)
        self.assertEqual(complete_path(".c", base), ".config/")                     # hidden only when asked for by the dot


class NavigationAppTests(LayoutCase):
    def type(self, text):
        layer = self.app.layers[-1]
        layer.field.set("", select="end")
        layer.type_text(text)

    def test_goto_a_folder_and_a_file(self):
        self.press("ctrl+l")
        self.type(str(self.home / "beta"))
        self.press("enter")
        self.app.draw()
        self.assertEqual(self.app.browser.path, str(self.home / "beta"))
        self.press("ctrl+l")
        self.type(str(self.home / "file05.txt"))
        self.press("enter")
        self.app.draw()
        self.assertEqual((self.app.browser.path, self.app.browser.current.name), (str(self.home), "file05.txt"))

    def test_goto_refuses_a_missing_path_and_stays_open(self):
        self.press("ctrl+l")
        self.type("/definitely/not/here")
        layer = self.app.layers[-1]
        self.assertNotEqual(layer.error, "")
        layer.raw_chord("enter")
        self.assertFalse(layer.closed)
        self.assertEqual(self.app.browser.path, str(self.home))

    def test_tab_completes(self):
        self.press("ctrl+l")
        self.type(str(self.home / "al"))
        self.press("tab")
        self.assertEqual(self.app.layers[-1].field.value, str(self.home / "alpha") + "/")

    def test_search_shows_results_that_open_and_escape_returns(self):
        self.press("ctrl+f")
        self.type("inner")
        self.press("enter")
        b = self.app.browser
        self.assertTrue(b.results.source.wait())
        self.app.draw()
        self.assertEqual([e.name for e in b.entries], ["inner.txt"])
        self.assertIn("Search", b.results.title)
        self.press("escape")
        self.assertIsNone(b.results)
        self.assertEqual(b.path, str(self.home))

    def test_search_with_no_match_says_so_and_wildcards_work(self):
        self.press("ctrl+f")
        self.type("zzzz")
        self.press("enter")
        self.app.browser.results.source.wait()
        self.app.draw()
        self.assertEqual(self.app.browser.entries, ())
        self.press("escape")
        self.press("ctrl+f")
        self.type("file0?.txt")
        self.press("enter")
        self.app.browser.results.source.wait()
        self.app.draw()
        self.assertEqual(len(self.app.browser.entries), 10)

    def search(self, text, *keys):
        self.press("ctrl+f")
        self.type(text)
        for key in keys:
            self.press(key)
        self.press("enter")
        results = self.app.browser.results
        self.assertTrue(results.source.wait())
        self.app.draw()
        return results

    def test_where_to_search_is_chosen_in_the_window_and_starts_as_set(self):
        self.search("inner", "up")                                                  # this folder only: nothing here
        self.assertEqual(self.app.browser.entries, ())
        self.press("escape")
        self.app.settings_store.set("search.scope", "here")
        results = self.search("inner")
        self.assertEqual(self.app.browser.entries, ())
        self.assertIn("This folder only", results.title)
        self.press("escape")
        self.search("inner", "down")
        self.assertEqual([e.name for e in self.app.browser.entries], ["inner.txt"])

    def test_the_search_settings_apply(self):
        (self.home / ".dot-file00.txt").write_text("x")
        self.app.settings_store.set("search.hidden", "always")
        self.app.settings_store.set("search.case", "smart")
        self.search("dot")
        self.assertEqual([e.name for e in self.app.browser.entries], [".dot-file00.txt"])
        self.press("escape")
        self.search("DOT")
        self.assertEqual(self.app.browser.entries, ())
        self.press("escape")
        self.press("ctrl+shift+f")
        self.type("File0")
        self.assertEqual(self.app.browser.entries, ())

    def test_filter_is_live_kept_with_enter_and_undone_with_escape(self):
        self.press("ctrl+shift+f")
        self.type("file1")
        self.assertEqual(len(self.app.browser.entries), 10)                       # live
        self.press("escape")
        self.assertEqual(self.app.browser.filter, "")                              # restored
        self.press("ctrl+shift+f")
        self.type("file2")
        self.press("enter")
        self.app.draw()
        self.assertEqual((self.app.browser.filter, len(self.app.browser.entries)), ("file2", 10))
        self.press("escape")                                                       # clears the filter first
        self.assertEqual(self.app.browser.filter, "")

    def test_search_and_filter_draw_at_every_layout(self):
        self.press("ctrl+f")
        self.type("file")
        self.press("enter")
        for name in ("single", "preview", "columns", "dual"):
            self.layout(name)
            self.press("ctrl+shift+f")
            self.type("1")
            self.app.draw()
            self.press("escape")
            self.app.draw()


if __name__ == "__main__":
    unittest.main()
