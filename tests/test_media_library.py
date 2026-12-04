import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media import library as lib
from kurokkuwa_media.library import Library, LibraryTooNew, normalize_tag, parse_tag_edits


class TagParsingTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(normalize_tag("  #Holiday 2026 "), "Holiday-2026")
        self.assertEqual(normalize_tag("x" * 100), "x" * 40)
        self.assertEqual(parse_tag_edits("holiday -draft #2026, holiday"), (["holiday", "2026"], ["draft"]))
        self.assertEqual(parse_tag_edits("  -  # "), ([], []))


class LibraryCase(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.lib = Library(self.dir / "sub" / "library.db")
        self.addCleanup(self.lib.close)


class FavouriteTagTests(LibraryCase):
    def test_favourites(self):
        self.assertFalse(self.lib.is_favourite("/a"))
        self.assertTrue(self.lib.toggle_favourite("/a"))
        self.lib.add_favourite("/b")
        self.lib.add_favourite("/a")                                   # twice: still once
        self.assertEqual(self.lib.favourites(), ["/a", "/b"])
        self.assertFalse(self.lib.toggle_favourite("/a"))
        self.assertEqual(self.lib.favourites(), ["/b"])

    def test_tags_are_case_insensitive_and_unused_ones_vanish(self):
        self.lib.tag(["/a", "/b"], ["Holiday", "family"])
        self.lib.tag(["/a"], ["holiday"])                               # same tag
        self.assertEqual(self.lib.tags_of("/a"), ["family", "Holiday"])
        self.assertEqual(self.lib.all_tags(), [("family", 2), ("Holiday", 2)])
        self.assertEqual(self.lib.paths_with("HOLIDAY"), ["/a", "/b"])
        self.lib.untag(["/a", "/b"], ["family"])
        self.assertEqual([n for n, _ in self.lib.all_tags()], ["Holiday"])
        self.assertEqual(self.lib.tags_for(["/a", "/x"]), {"/a": ["Holiday"]})

    def test_rename_and_delete_a_tag(self):
        self.lib.tag(["/a"], ["old", "other"])
        self.assertFalse(self.lib.rename_tag("old", "other"))
        self.assertTrue(self.lib.rename_tag("old", "new"))
        self.assertEqual(self.lib.tags_of("/a"), ["new", "other"])
        self.lib.delete_tag("new")
        self.assertEqual(self.lib.tags_of("/a"), ["other"])

    def test_many_paths_in_one_query_group(self):
        paths = [f"/p/{i}" for i in range(1200)]
        self.lib.tag(paths, ["bulk"])
        self.assertEqual(len(self.lib.tags_for(paths)), 1200)

    def test_excluded_folders(self):
        self.lib.exclude("/data/cache/")
        self.assertEqual(self.lib.excluded(), ["/data/cache"])
        self.assertTrue(self.lib.is_excluded("/data/cache"))
        self.assertTrue(self.lib.is_excluded("/data/cache/x/y.jpg"))
        self.assertFalse(self.lib.is_excluded("/data/cache2/x"))
        self.lib.include("/data/cache")
        self.assertEqual(self.lib.excluded(), [])


class FollowTests(LibraryCase):
    def test_a_moved_folder_takes_its_contents_data_along(self):
        self.lib.add_favourite("/old/dir")
        self.lib.tag(["/old/dir", "/old/dir/a.txt", "/old/dir/sub/b.txt", "/old/dirx/c.txt"], ["t"])
        self.lib.moved([("/old/dir", "/new/place")])
        self.assertEqual(self.lib.favourites(), ["/new/place"])
        self.assertEqual(self.lib.paths_with("t"), ["/new/place", "/new/place/a.txt", "/new/place/sub/b.txt", "/old/dirx/c.txt"])

    def test_percent_and_underscore_in_names_are_literal(self):
        self.lib.tag(["/a_b/x", "/aXb/x"], ["t"])
        self.lib.moved([("/a_b", "/z")])
        self.assertEqual(self.lib.paths_with("t"), ["/aXb/x", "/z/x"])

    def test_moving_onto_an_item_with_the_same_tag_does_not_fail(self):
        self.lib.tag(["/a", "/b"], ["t"])
        self.lib.moved([("/a", "/b")])
        self.assertEqual(self.lib.paths_with("t"), ["/b"])

    def test_forget_removes_everything_inside(self):
        self.lib.tag(["/d", "/d/f", "/e"], ["t", "u"])
        self.lib.add_favourite("/d/f")
        self.lib.forget(["/d"])
        self.assertEqual((self.lib.paths_with("t"), self.lib.favourites()), (["/e"], []))

    def test_prune_missing(self):
        real = self.dir / "real.txt"
        real.write_text("x")
        self.lib.tag([str(real), "/definitely/not/here"], ["t"])
        self.lib.add_favourite("/also/gone")
        self.assertEqual(self.lib.prune_missing(), 2)
        self.assertEqual(self.lib.paths_with("t"), [str(real)])


class ExportTests(LibraryCase):
    def test_round_trip(self):
        self.lib.add_favourite("/f")
        self.lib.tag(["/a"], ["x", "y"])
        self.lib.exclude("/skip")
        out = self.dir / "export.json"
        self.lib.export_json(out)
        data = json.loads(out.read_text())
        self.assertEqual((data["format"], data["version"]), ("kurokkuwa-library", 1))
        other = Library()
        self.addCleanup(other.close)
        self.assertEqual(other.import_json(out), (3, ""))
        self.assertEqual(other.export_data(), self.lib.export_data())
        self.assertEqual(other.import_json(out)[1], "")                    # importing again changes nothing
        self.assertEqual(other.export_data(), self.lib.export_data())

    def test_bad_imports_are_refused_and_change_nothing(self):
        for bad in ([], {"format": "other"}, {"format": "kurokkuwa-library", "version": 99}, {"format": "kurokkuwa-library", "version": "1"}):
            self.assertNotEqual(self.lib.import_data(bad)[1], "")
        (self.dir / "junk.json").write_text("{not json")
        self.assertNotEqual(self.lib.import_json(self.dir / "junk.json")[1], "")
        self.assertNotEqual(self.lib.import_json(self.dir / "absent.json")[1], "")
        self.assertEqual(self.lib.export_data()["tags"], {})

    def test_hostile_entries_are_skipped(self):
        data = {"format": "kurokkuwa-library", "version": 1, "favourites": [1, None, "relative", "/ok"], "tags": {"/a": "notalist", "/b": [3, "good"], "rel": ["x"]},
                "excluded": ["", "/x"]}
        self.assertEqual(self.lib.import_data(data)[1], "")
        self.assertEqual(self.lib.favourites(), ["/ok"])
        self.assertEqual(self.lib.paths_with("good"), ["/b"])


class MigrationTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = Path(t.name) / "l.db"

    def test_a_new_file_gets_the_latest_version(self):
        l = Library(self.path)
        self.assertEqual(l.version, len(lib.MIGRATIONS))
        l.close()

    def test_reopening_keeps_the_data(self):
        l = Library(self.path)
        l.add_favourite("/a")
        l.close()
        l2 = Library(self.path)
        self.addCleanup(l2.close)
        self.assertEqual(l2.favourites(), ["/a"])

    def test_an_old_file_is_upgraded_in_place(self):
        old = lib.MIGRATIONS
        lib.MIGRATIONS = old[:1]
        try:
            l = Library(self.path)
            l.add_favourite("/kept")
            l.close()
            lib.MIGRATIONS = old + ("CREATE TABLE extra (x TEXT);",)
            l2 = Library(self.path)
            self.addCleanup(l2.close)
            self.assertEqual((l2.version, l2.favourites()), (len(old) + 1, ["/kept"]))
            l2.db.execute("SELECT * FROM extra")
        finally:
            lib.MIGRATIONS = old

    def test_a_failing_migration_changes_nothing(self):
        old = lib.MIGRATIONS
        lib.MIGRATIONS = old[:1]
        try:
            Library(self.path).close()
            lib.MIGRATIONS = old[:1] + ("CREATE TABLE ok (x TEXT); CREATE TABLE ok (x TEXT);",)
            with self.assertRaises(sqlite3.Error):
                Library(self.path)
        finally:
            lib.MIGRATIONS = old
        con = sqlite3.connect(self.path)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 1)
        self.assertEqual(con.execute("SELECT name FROM sqlite_master WHERE name = 'ok'").fetchall(), [])

    def test_a_newer_file_is_refused_and_untouched(self):
        con = sqlite3.connect(self.path)
        con.execute("PRAGMA user_version = 99")
        con.close()
        with self.assertRaises(LibraryTooNew):
            Library(self.path)
        con = sqlite3.connect(self.path)
        self.addCleanup(con.close)
        self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 99)


if __name__ == "__main__":
    unittest.main()
