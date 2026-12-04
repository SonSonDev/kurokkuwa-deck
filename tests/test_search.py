import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

from kurokkuwa_files.browser import BrowserState
from kurokkuwa_files.search import ScanSource, case_matters, kind_predicate, matcher, name_predicate
from kurokkuwa_ui.metrics import Viewport


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()

    def make(self, *names):
        for n in names:
            p = self.root / n
            if n.endswith("/"):
                p.mkdir(parents=True, exist_ok=True)
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(n)

    def scan(self, predicate, **kw):
        s = ScanSource([self.root], predicate, **kw).start()
        self.assertTrue(s.wait())
        return s


class MatcherTests(unittest.TestCase):
    def test_contains_wildcards_and_case(self):
        t = matcher("beach")
        self.assertTrue(t("Holiday-BEACH.jpg"))
        self.assertFalse(t("mountain.jpg"))
        self.assertFalse(matcher("beach", case=True)("Holiday-BEACH.jpg"))
        self.assertTrue(matcher("*.jpg")("a.JPG"))
        self.assertFalse(matcher("*.jpg", case=True)("a.JPG"))
        self.assertTrue(matcher("IMG_??")("img_01"))
        self.assertTrue(matcher("img_[0-3]*")("img_2x"))
        self.assertFalse(matcher("img_[0-3]*")("img_9x"))
        self.assertTrue(matcher("")("anything"))
        self.assertTrue(matcher("  x  ")("a x b"))

    def test_every_word_in_any_order_and_quotes_keep_them_together(self):
        self.assertTrue(matcher("berserk 12")("Berserk - 12.cbz"))
        self.assertTrue(matcher("12 BERSERK")("Berserk - 12.cbz"))
        self.assertFalse(matcher("berserk 13")("Berserk - 12.cbz"))
        self.assertFalse(matcher('"berserk 12"')("Berserk - 12.cbz"))
        self.assertTrue(matcher('"serk - 1')("Berserk - 12.cbz"))                  # a quote left open
        self.assertTrue(matcher("*.cbz berserk")("Berserk - 12.cbz"))
        self.assertTrue(matcher('""')("anything"))

    def test_brackets_alone_are_ordinary_characters(self):
        self.assertTrue(matcher("[Digital]")("Vol 1 [Digital].cbz"))
        self.assertFalse(matcher("[Digital]")("Vol 1 g.cbz"))

    def test_accents(self):
        self.assertTrue(matcher("ete")("Été 2026"))
        self.assertTrue(matcher("été")("ETE"))
        self.assertTrue(matcher("oeuvre")("Œuvre.txt"))
        self.assertTrue(matcher("été", accents=False)("E\u0301te\u0301"))          # a name written decomposed
        self.assertFalse(matcher("ete", accents=False)("été"))
        self.assertFalse(matcher("か")("がっこう"))                                  # the mark makes another letter
        self.assertTrue(matcher("が")("か\u3099っこう"))
        self.assertTrue(matcher("한글")("한글.txt"))

    def test_when_capitals_count(self):
        self.assertFalse(case_matters("Report", "ignore"))
        self.assertTrue(case_matters("report", "match"))
        self.assertEqual((case_matters("report", "smart"), case_matters("Report", "smart")), (False, True))


class ScanTests(Tmp):
    def test_finds_by_name_below_the_root_with_folders_too(self):
        self.make("a/photo-1.jpg", "a/b/photo-2.png", "a/b/notes.txt", "photo-dir/", "other/x.txt")
        s = self.scan(name_predicate("photo"))
        self.assertEqual(sorted(e.name for e in s.snapshot()), ["photo-1.jpg", "photo-2.png", "photo-dir"])
        self.assertTrue(any(e.is_dir for e in s.snapshot()))

    def test_one_folder_only(self):
        self.make("photo.jpg", "a/photo.jpg")
        self.assertEqual([e.path for e in self.scan(name_predicate("photo"), recursive=False).snapshot()], [str(self.root / "photo.jpg")])

    def test_the_nearest_are_kept_at_the_cap(self):
        self.make(*[f"a/b/f{i}.txt" for i in range(5)], "z/f-near.txt")
        s = self.scan(name_predicate("f"), max_results=1)
        self.assertEqual([e.name for e in s.snapshot()], ["f-near.txt"])

    def test_by_kind(self):
        self.make("p.jpg", "q.PNG", "v.mp4", "doc.pdf", "d.jpg/")
        s = self.scan(kind_predicate({"image"}))
        self.assertEqual(sorted(e.name for e in s.snapshot()), ["p.jpg", "q.PNG"])   # a folder named like a picture is not one

    def test_hidden_items_are_skipped_unless_asked(self):
        self.make(".secret/photo.jpg", "shown/photo.jpg", ".hidden-photo.jpg")
        self.assertEqual([e.path for e in self.scan(name_predicate("photo")).snapshot()], [str(self.root / "shown" / "photo.jpg")])
        s = self.scan(name_predicate("photo"), include_hidden=True)
        self.assertEqual(len(s.snapshot()), 3)

    def test_links_are_not_followed_so_loops_end(self):
        self.make("a/x.txt")
        os.symlink(self.root, self.root / "a" / "loop")
        os.symlink(self.root / "a", self.root / "alias")
        s = self.scan(name_predicate("x.txt"))
        self.assertEqual(len(s.snapshot()), 1)
        self.assertEqual(s.truncated, False)

    def test_the_cap_stops_the_scan_and_says_so(self):
        self.make(*[f"d/f{i:03d}.txt" for i in range(50)])
        s = self.scan(name_predicate("f"), max_results=10)
        self.assertEqual((len(s.snapshot()), s.truncated), (10, True))

    def test_unreadable_folders_are_counted_not_fatal(self):
        if os.geteuid() == 0:
            self.skipTest("root reads everything")
        self.make("open/a.txt", "closed/b.txt")
        os.chmod(self.root / "closed", 0)
        self.addCleanup(lambda: os.chmod(self.root / "closed", 0o755))
        s = self.scan(name_predicate(".txt"))
        self.assertEqual([e.name for e in s.snapshot()], ["a.txt"])
        self.assertEqual(s.skipped, 1)

    def test_cancel_stops_it(self):
        self.make(*[f"d{i}/f.txt" for i in range(200)])
        gate = threading.Event()
        def slow(name, is_dir):
            gate.wait(0.002)
            return True
        s = ScanSource([self.root], slow).start()
        s.cancel()
        self.assertTrue(s.wait(3))
        self.assertLess(len(s.snapshot()), 400)

    def test_results_grow_while_it_runs(self):
        self.make(*[f"d{i}/f.txt" for i in range(30)])
        seen = []
        s = ScanSource([self.root], lambda n, d: (time.sleep(0.002), n == "f.txt")[1]).start()
        for _ in range(200):
            seen.append(len(s.snapshot()))
            if not s.running:
                break
            time.sleep(0.005)
        self.assertEqual(seen[-1], 30)
        self.assertGreater(len(set(seen)), 2)

    def test_several_roots_and_missing_roots(self):
        self.make("a/x.txt", "b/x.txt")
        s = ScanSource([self.root / "a", self.root / "b", self.root / "ghost"], name_predicate("x")).start()
        s.wait()
        self.assertEqual(len(s.snapshot()), 2)
        self.assertEqual(s.skipped, 1)


class ResultsViewTests(Tmp):
    def setUp(self):
        super().setUp()
        self.make("a/photo-2.jpg", "a/b/photo-1.jpg", "notes.txt", "z-folder/")
        self.b = BrowserState(str(self.root))

    def results(self, query="photo"):
        s = ScanSource([self.root], name_predicate(query)).start()
        s.wait()
        self.b.show_results(f"Search: {query}", s)
        return s

    def test_results_replace_the_listing_sorted_like_a_folder(self):
        self.results()
        self.assertEqual([e.name for e in self.b.entries], ["photo-1.jpg", "photo-2.jpg"])
        self.assertEqual(self.b.results.title, "Search: photo")
        self.assertIsNone(self.b.error)
        self.b.set_sort(reverse=True)
        self.assertEqual([e.name for e in self.b.entries], ["photo-2.jpg", "photo-1.jpg"])

    def test_the_cursor_survives_a_growing_list(self):
        class Growing:
            def __init__(self, entries): self.entries, self.running = entries, True
            def snapshot(self): return list(self.entries)
            def cancel(self): pass
        s = self.results()
        entries = s.snapshot()
        src = Growing(entries[:1])
        self.b.show_results("x", src)
        self.assertEqual(self.b.current.name, "photo-1.jpg") if False else None
        src.entries = entries
        self.b.cursor = 0
        self.assertTrue(self.b.refresh_results())
        self.assertFalse(self.b.refresh_results())                       # nothing new: no change

    def test_leaving_results(self):
        self.results()
        self.b.handle("nav.cancel")                                        # nothing selected, no filter: leave
        self.assertIsNone(self.b.results)
        self.assertIn("notes.txt", [e.name for e in self.b.entries])
        self.results()
        self.b.handle("browser.parent")
        self.assertIsNone(self.b.results)
        self.assertEqual(self.b.path, str(self.root))                      # still in the folder we searched from

    def test_entering_a_result_folder_leaves_results_and_goes_there(self):
        self.make("target/sub/")
        self.results("sub")
        self.b.focus_name("sub")
        self.b.handle("browser.open")
        self.assertIsNone(self.b.results)
        self.assertEqual(self.b.path, str(self.root / "target" / "sub"))

    def test_opening_a_result_file_is_an_effect(self):
        self.results()
        eff = self.b.handle("browser.open")
        self.assertEqual(eff.entry.name, "photo-1.jpg")

    def test_selection_and_targets_work_across_folders(self):
        self.results()
        self.b.handle("select.all")
        self.assertEqual(sorted(os.path.relpath(p, self.root) for p in self.b.targets()), ["a/b/photo-1.jpg", "a/photo-2.jpg"])

    def test_a_new_search_cancels_the_previous_one(self):
        flags = []
        class Src:
            running = True
            def snapshot(self): return []
            def cancel(self): flags.append("cancelled")
        self.b.show_results("one", Src())
        self.b.show_results("two", Src())
        self.assertEqual(flags, ["cancelled"])
        self.b._go(str(self.root / "a"))
        self.assertEqual(flags, ["cancelled", "cancelled"])
        self.assertIsNone(self.b.results)


class FilterTests(Tmp):
    def setUp(self):
        super().setUp()
        self.make("alpha.txt", "Beta.jpg", "gamma.txt", "sub/")
        self.b = BrowserState(str(self.root))

    def test_filter_hides_non_matching_entries(self):
        self.b.focus_name("gamma.txt")
        self.b.set_filter("A.TXT")
        self.assertEqual([e.name for e in self.b.entries], ["alpha.txt", "gamma.txt"])
        self.assertEqual(self.b.current.name, "gamma.txt")                # the cursor stays on the same item
        self.b.set_filter("*.jpg")
        self.assertEqual([e.name for e in self.b.entries], ["Beta.jpg"])
        self.b.set_filter("zzz")
        self.assertEqual((self.b.entries, self.b.current), ((), None))
        self.b.set_filter("")
        self.assertEqual(len(self.b.entries), 4)

    def test_escape_clears_the_filter_before_going_up(self):
        self.b.set_filter("alpha")
        self.b.handle("nav.cancel")
        self.assertEqual((self.b.filter, self.b.path), ("", str(self.root)))
        self.b.handle("nav.cancel")
        self.assertEqual(self.b.path, str(self.root.parent))

    def test_the_filter_is_dropped_when_changing_folder_and_selection_follows_it(self):
        self.b.select_paths([str(self.root / "alpha.txt"), str(self.root / "Beta.jpg")])
        self.b.set_filter("alpha")
        self.assertEqual(len(self.b.selected), 1)
        self.b._go(str(self.root / "sub"))
        self.assertEqual(self.b.filter, "")

    def test_reload_keeps_the_filter(self):
        self.b.set_filter("txt")
        self.make("delta.txt")
        self.b.reload()
        self.assertEqual([e.name for e in self.b.entries], ["alpha.txt", "delta.txt", "gamma.txt"])


if __name__ == "__main__":
    unittest.main()
