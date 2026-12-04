import os
import sys
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_explorer import duplicates


class OrgCase(LayoutCase):
    def type(self, text):
        layer = self.app.layers[-1]
        layer.field.set("", select="end")
        layer.type_text(text)

    def wait_job(self):
        end = time.monotonic() + 8
        while self.app.files.busy and time.monotonic() < end:
            self.app.files.tick()
            time.sleep(0.005)
        self.app.draw()

    def names(self):
        return [e.name for e in self.app.browser.entries]


class FavouriteAndTagTests(OrgCase):
    def test_favourite_toggle_and_the_place(self):
        self.app.browser.focus_name("file01.txt")
        self.press("ctrl+d")
        self.assertTrue(self.app.library.is_favourite(str(self.home / "file01.txt")))
        self.assertIn("added to the favourites", self.app._toast)
        self.press("alt+f")
        self.assertEqual(self.names(), ["file01.txt"])
        self.assertIn("Favourites", self.app.browser.results.title)
        self.press("escape")
        self.app.browser.focus_name("file01.txt")
        self.press("ctrl+d")
        self.assertFalse(self.app.library.is_favourite(str(self.home / "file01.txt")))

    def test_the_places_list_opens_favourites(self):
        self.app.library.add_favourite(str(self.home / "alpha"))
        self.press("ctrl+p")
        rows = [r.label for r in self.app.layers[-1]._rows()]
        self.app.layers[-1].cursor = rows.index("Favourites")
        self.press("enter")
        self.assertEqual(self.names(), ["alpha"])

    def test_tag_with_add_and_remove_then_search_by_tag(self):
        self.app.browser.select_paths([str(self.home / "file01.txt"), str(self.home / "file02.txt")])
        self.press("alt+t")
        self.type("holiday #2026 draft")
        self.press("enter")
        self.assertEqual(self.app.library.tags_of(str(self.home / "file01.txt")), ["2026", "draft", "holiday"])
        self.app.browser.focus_name("file01.txt")
        self.app.browser.selected.clear()
        self.press("alt+t")
        self.assertIn("-name removes", self.app.layers[-1].hint)
        self.type("-draft")
        self.press("enter")
        self.assertEqual(self.app.library.tags_of(str(self.home / "file01.txt")), ["2026", "holiday"])
        self.press("ctrl+f")
        self.type("#holiday")
        self.press("enter")
        self.assertEqual(self.names(), ["file01.txt", "file02.txt"])

    def test_the_tags_list(self):
        self.press("alt+g")
        self.assertIn("No tags", self.app._toast)
        self.app.library.tag([str(self.home / "file03.txt")], ["x"])
        self.press("alt+g")
        self.assertEqual([r.label for r in self.app.layers[-1]._rows()], ["#x"])
        self.press("enter")
        self.assertEqual(self.names(), ["file03.txt"])

    def test_tags_show_in_rows_and_the_setting_hides_them(self):
        p = str(self.home / "file05.txt")
        self.app.library.tag([p], ["shown"])
        self.app.library.add_favourite(p)
        self.assertEqual(self.app._notes([p, str(self.home / "file06.txt")]), {p: "★ #shown"})
        self.app.settings_store.set("organisation.tags_show", "preview")
        self.assertEqual(self.app._notes([p]), {})
        self.app.browser.focus_name("file05.txt")
        self.layout("preview")
        self.settle_preview()
        view = self.app._preview_view(self.app.geometry())
        self.assertEqual(view.info[0], ("Tags", "★ #shown"))
        self.app.settings_store.set("organisation.tags_show", "never")
        self.assertNotIn("Tags", [k for k, _ in self.app._preview_view(self.app.geometry()).info])

    def test_tags_follow_a_rename_a_move_and_an_undo(self):
        p = self.home / "file07.txt"
        self.app.library.tag([str(p)], ["keep"])
        self.app.browser.focus_name("file07.txt")
        self.press("f2")
        self.type("renamed.txt")
        self.press("enter")
        self.assertEqual(self.app.library.paths_with("keep"), [str(self.home / "renamed.txt")])
        self.press("ctrl+z")
        self.assertEqual(self.app.library.paths_with("keep"), [str(p)])

    def test_permanent_delete_forgets(self):
        p = self.home / "file08.txt"
        self.app.library.tag([str(p)], ["gone"])
        self.app.browser.focus_name("file08.txt")
        self.press("shift+delete")
        self.press("down")
        self.press("enter")
        self.wait_job()
        self.assertEqual(self.app.library.all_tags(), [])


class ExcludeAndDataTests(OrgCase):
    def test_excluded_folders_are_not_searched(self):
        self.app.browser._go(str(self.home / "alpha"))
        self.press("alt+x")
        self.assertIn("left out", self.app._toast)
        self.app.browser._go(str(self.home))
        self.press("ctrl+f")
        self.type("inner")
        self.press("enter")
        self.app.browser.results.source.wait()
        self.app.draw()
        self.assertEqual(self.names(), [])
        self.press("escape")
        self.press("alt+x") if False else None
        self.app.library.include(str(self.home / "alpha"))
        self.press("ctrl+f")
        self.type("inner")
        self.press("enter")
        self.app.browser.results.source.wait()
        self.app.draw()
        self.assertEqual(self.names(), ["inner.txt"])

    def test_the_excluded_list_can_restore_a_folder(self):
        self.app.library.exclude(str(self.home / "beta"))
        self.app.run_action("browser.excluded")
        self.assertEqual(len(self.app.layers[-1]._rows()), 1)
        self.press("e")
        self.assertEqual(self.app.library.excluded(), [])

    def test_export_import_and_tidy(self):
        self.app.library.tag([str(self.home / "file01.txt"), "/gone/forever"], ["t"])
        self.app.run_action("library.export")
        out = self.app.shared_dir / "library-export.json"
        self.assertTrue(out.exists())
        self.app.library.forget([str(self.home / "file01.txt")])
        self.app.run_action("library.import")
        self.assertEqual(sorted(self.app.library.paths_with("t")), sorted([str(self.home / "file01.txt"), "/gone/forever"]))
        self.app.run_action("library.tidy")
        self.assertEqual(self.app.library.paths_with("t"), [str(self.home / "file01.txt")])
        self.assertIn("1 missing", self.app._toast)

    def test_import_without_a_file_says_so(self):
        self.app.run_action("library.import")
        self.assertIn("Could not import", self.app._toast)


class DuplicatesAppTests(OrgCase):
    def setUp(self):
        super().setUp()
        for f in self.home.glob("file*.txt"):
            f.unlink()
        for name, mtime in (("a.dat", 1000), ("b.dat", 2000), ("c.dat", 3000)):
            (self.home / name).write_text("same data here")
            os.utime(self.home / name, (mtime, mtime))
        (self.home / "other.dat").write_text("unique")
        self.app.browser.reload()

    def scan(self):
        self.press("ctrl+shift+u")
        self.wait_job()
        return self.app.layers[-1]

    def test_the_screen_lists_groups_and_keep_oldest_trashes_the_rest(self):
        layer = self.scan()
        self.assertEqual(layer.context, "dupes")
        self.assertEqual([r.label for r in layer._rows()], ["a.dat"])
        self.press("o")
        self.wait_job()
        self.assertEqual(sorted(p.name for p in self.home.glob("*.dat")), ["a.dat", "other.dat"])
        self.assertEqual(layer._rows(), [])
        self.press("escape")
        self.press("ctrl+z")                                              # the trashing can be undone
        self.assertEqual(sorted(p.name for p in self.home.glob("*.dat")), ["a.dat", "b.dat", "c.dat", "other.dat"])

    def test_choosing_a_copy_asks_first(self):
        self.scan()
        self.press("enter")                                              # the group
        group = self.app.layers[-1]
        self.assertEqual(len(group._rows()), 3)
        group.cursor = 2
        self.press("enter")
        self.assertEqual(len(self.app.layers), 3)                         # the question
        self.press("escape")
        self.assertEqual(len(list(self.home.glob("*.dat"))), 4)
        self.press("enter")
        self.press("enter")
        self.wait_job()
        self.assertEqual(sorted(p.name for p in self.home.glob("*.dat")), ["c.dat", "other.dat"])

    def test_nothing_to_find(self):
        for n in ("b.dat", "c.dat"):
            (self.home / n).unlink()
        self.press("ctrl+shift+u")
        self.wait_job()
        self.assertIn("No duplicates", self.app._toast)

    def test_name_and_size_mode(self):
        self.app.settings_store.set("organisation.duplicates", "name_size")
        (self.home / "alpha" / "a.dat").write_text("different but 14 b")        # same name; different size from a.dat? 18 vs 14
        s = duplicates.find_duplicates([str(self.home)], by="name_size")
        self.assertEqual(s.groups, [])
        (self.home / "alpha" / "a.dat").write_text("same data here")
        self.assertEqual(len(duplicates.find_duplicates([str(self.home)], by="name_size").groups), 1)


if __name__ == "__main__":
    unittest.main()
