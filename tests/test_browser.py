import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from kurokkuwa_explorer.browser import BrowserState, OpenFile
from kurokkuwa_ui.metrics import Viewport
from kurokkuwa_explorer.listing import SortKey


class BrowserTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for d in ("alpha", "beta", "gamma"):
            (self.root / d).mkdir()
        (self.root / "alpha" / "inner.txt").write_text("x")
        (self.root / "alpha" / "deep").mkdir()
        (self.root / "b.png").write_bytes(b"12345")
        (self.root / "a.txt").write_text("hi")
        (self.root / ".hidden").write_text("h")
        self.b = BrowserState(str(self.root))

    def names(self):
        return [e.name for e in self.b.entries]

    def test_initial_listing_and_cursor(self):
        self.assertEqual(self.names(), ["alpha", "beta", "gamma", "a.txt", "b.png"])
        self.assertEqual((self.b.cursor, self.b.current.name), (0, "alpha"))

    def test_moves_clamp_and_pages(self):
        for _ in range(10):
            self.b.handle("nav.down")
        self.assertEqual(self.b.current.name, "b.png")
        self.b.handle("nav.first")
        self.b.handle("nav.page_down", Viewport(rows=2))
        self.assertEqual(self.b.cursor, 2)
        self.b.handle("nav.up")
        self.b.handle("nav.up")
        self.b.handle("nav.up")
        self.assertEqual(self.b.cursor, 0)

    def test_open_folder_and_parent_restores_cursor(self):
        self.b.handle("browser.open")
        self.assertEqual(self.b.path, str(self.root / "alpha"))
        self.assertEqual(self.names(), ["deep", "inner.txt"])
        self.b.handle("nav.down")
        self.b.handle("browser.parent")
        self.assertEqual((self.b.path, self.b.current.name), (str(self.root), "alpha"))

    def test_left_right_in_list_view(self):
        self.b.handle("nav.right")
        self.assertEqual(self.b.path, str(self.root / "alpha"))
        self.b.handle("nav.left")
        self.assertEqual(self.b.path, str(self.root))

    def test_left_right_in_grid_view_move_the_cursor(self):
        self.b.handle("browser.view")
        self.b.handle("nav.right")
        self.assertEqual((self.b.path, self.b.cursor), (str(self.root), 1))
        self.b.handle("nav.down", Viewport(rows=3, columns=2))
        self.assertEqual(self.b.cursor, 3)

    def test_open_file_is_an_effect(self):
        for _ in range(3):
            self.b.handle("nav.down")
        eff = self.b.handle("browser.open")
        self.assertIsInstance(eff, OpenFile)
        self.assertEqual(eff.entry.name, "a.txt")

    def test_history(self):
        self.b.handle("browser.open")
        self.b.handle("browser.parent")
        self.b.handle("browser.back")
        self.assertEqual(self.b.path, str(self.root / "alpha"))
        self.b.handle("browser.back")
        self.assertEqual(self.b.path, str(self.root))
        self.b.handle("browser.forward")
        self.assertEqual(self.b.path, str(self.root / "alpha"))

    def test_cancel_clears_selection_then_goes_up(self):
        self.b.handle("browser.open")
        self.b.handle("select.toggle")
        self.b.handle("nav.cancel")
        self.assertEqual((self.b.selected, self.b.path), (set(), str(self.root / "alpha")))
        self.b.handle("nav.cancel")
        self.assertEqual(self.b.path, str(self.root))

    def test_root_has_no_parent(self):
        b = BrowserState("/")
        b.handle("browser.parent")
        self.assertEqual(b.path, "/")

    def test_toggle_moves_down(self):
        self.b.handle("select.toggle")
        self.assertEqual((len(self.b.selected), self.b.cursor), (1, 1))
        self.b.handle("nav.up")
        self.b.handle("select.toggle")
        self.assertEqual(self.b.selected, set())

    def test_shift_extend_selects_a_range_and_shrinks_back(self):
        self.b.handle("nav.down")
        self.b.handle("select.extend_down")
        self.b.handle("select.extend_down")
        self.assertEqual({os.path.basename(p) for p in self.b.selected}, {"beta", "gamma", "a.txt"})
        self.b.handle("select.extend_up")
        self.assertEqual({os.path.basename(p) for p in self.b.selected}, {"beta", "gamma"})

    def test_all_none_invert(self):
        self.b.handle("select.all")
        self.assertEqual(len(self.b.selected), 5)
        self.b.handle("select.none")
        self.b.handle("select.toggle")
        self.b.handle("select.invert")
        self.assertEqual(len(self.b.selected), 4)

    def test_hidden_toggle_and_sort(self):
        self.b.handle("browser.hidden")
        self.assertIn(".hidden", self.names())
        self.b.set_sort(key=SortKey.SIZE, reverse=True)
        self.assertEqual(self.names()[3], "b.png")
        self.b.set_sort(dirs_first=False)
        self.assertEqual(self.names()[0], "b.png")

    def test_selection_is_kept_across_reload_but_drops_vanished_files(self):
        self.b.handle("select.all")
        (self.root / "a.txt").unlink()
        self.b.handle("browser.refresh")
        self.assertEqual(len(self.b.selected), 4)

    def test_folder_deleted_underneath(self):
        self.b.handle("browser.open")
        os.rmdir(self.root / "alpha" / "deep")
        for f in (self.root / "alpha").iterdir():
            f.unlink()
        os.rmdir(self.root / "alpha")
        self.b.handle("browser.refresh")
        self.assertIsNotNone(self.b.error)
        self.assertEqual(self.b.entries, ())
        self.b.handle("browser.parent")
        self.assertEqual(self.b.path, str(self.root))

    def test_unreadable_target_keeps_us_where_we_are(self):
        self.b.handle("browser.open")
        (self.root / "alpha" / "deep").rmdir()
        self.b.handle("browser.open")  # cursor on "deep", which is gone
        self.assertTrue(self.b.notice)
        self.assertEqual(self.b.path, str(self.root / "alpha"))

    def test_follow_scrolls(self):
        for _ in range(4):
            self.b.handle("nav.down")
        self.b.follow(Viewport(rows=2, columns=1))
        self.assertEqual(self.b.top, 3)


if __name__ == "__main__":
    unittest.main()


class BackgroundGoTests(unittest.TestCase):
    """A folder that lists slowly must not freeze the interface: the move finishes in `poll`."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "slow").mkdir()
        (self.root / "slow" / "a.txt").write_text("x")

    def test_slow_listing_is_finished_by_poll(self):
        import threading
        import kurokkuwa_explorer.browser as br
        gate = threading.Event()
        real = br.list_dir

        def slow(path, **kw):
            if path.endswith("slow"):
                gate.wait(5)
            return real(path, **kw)

        b = br.BrowserState(str(self.root))
        with mock.patch.object(br, "list_dir", slow), mock.patch.object(br, "GO_WAIT", 0.01):
            self.assertTrue(b._go(str(self.root / "slow")))
            self.assertTrue(b.loading)
            self.assertEqual(b.path, str(self.root))  # still the old folder, interface not blocked
            self.assertFalse(b.poll())  # not ready yet
            gate.set()
            for _ in range(200):
                if b.poll():
                    break
                time.sleep(0.01)
        self.assertFalse(b.loading)
        self.assertEqual(b.path, str(self.root / "slow"))
        self.assertEqual([e.name for e in b.entries], ["a.txt"])

    def test_a_newer_move_replaces_the_pending_one(self):
        import kurokkuwa_explorer.browser as br
        b = br.BrowserState(str(self.root))
        with mock.patch.object(br, "GO_WAIT", 5):
            self.assertTrue(b._go(str(self.root / "slow")))
        self.assertFalse(b.loading)
        self.assertEqual(b.path, str(self.root / "slow"))
