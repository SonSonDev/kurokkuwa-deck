import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media import tagging as t
from kurokkuwa_media.library import Library, normalize_tag, parse_tag_edits


class Names(unittest.TestCase):
    def test_two_levels_are_kept_and_cleaned(self):
        self.assertEqual(normalize_tag("artist:mimo"), "artist:mimo")
        self.assertEqual(normalize_tag("#Artist: Mimo "), "artist:Mimo")           # the namespace in lower case, the value as typed
        self.assertEqual(normalize_tag("artist:"), "artist")                       # a side missing: a plain tag
        self.assertEqual(normalize_tag(":x"), "x")
        self.assertEqual(normalize_tag("holiday 2026"), "holiday-2026")
        self.assertEqual(normalize_tag("a:b:c"), "a:b:c")                          # only the first colon splits
        self.assertEqual(t.split_tag("a:b:c"), ("a", "b:c"))
        self.assertEqual(t.split_tag("sci-fi"), ("", "sci-fi"))

    def test_edits_accept_namespaced_tags(self):
        self.assertEqual(parse_tag_edits("artist:mimo -parody:old sci-fi"), (["artist:mimo", "sci-fi"], ["parody:old"]))

    def test_colours_are_stable_and_the_owner_can_choose(self):
        self.assertEqual(t.namespace_slot("artist"), 0)
        self.assertEqual(t.namespace_slot("Artist"), 0)
        self.assertIsNone(t.namespace_slot(""))
        first = t.namespace_slot("series-x")
        self.assertEqual(first, t.namespace_slot("series-x"))
        self.assertTrue(0 <= first < t.SLOTS)
        self.assertEqual(t.namespace_slot("artist", {"artist": 5}), 5)
        self.assertEqual(t.namespace_slot("artist", {"artist": 13}), 13 % t.SLOTS)


class OnALibrary(unittest.TestCase):
    def setUp(self):
        self.lib = Library(":memory:")
        self.lib.tag(["/a", "/b"], ["artist:mimo", "sci-fi"])
        self.lib.tag(["/a"], ["parody:granblue", "artist:foo"])

    def test_the_two_level_list(self):
        rows = t.namespaces(self.lib)
        self.assertEqual([r.namespace for r in rows], ["artist", "parody", ""])
        self.assertEqual(rows[0].tags, (("artist:foo", 1), ("artist:mimo", 2)))
        self.assertEqual((rows[0].comics, rows[0].values), (2, 2))
        self.assertEqual(rows[2].tags, (("sci-fi", 2),))

    def test_the_tags_of_one_comic_grouped(self):
        self.assertEqual(t.grouped(self.lib.tags_of("/a")),
                         [("artist", ["foo", "mimo"]), ("parody", ["granblue"]), ("", ["sci-fi"])])
        self.assertEqual(t.grouped([]), [])

    def test_a_filter_is_a_tag_or_a_whole_namespace(self):
        self.assertEqual(t.paths_matching(self.lib, "artist:mimo"), {"/a", "/b"})
        self.assertEqual(t.paths_matching(self.lib, "artist:foo"), {"/a"})
        self.assertEqual(t.paths_matching(self.lib, "artist:*"), {"/a", "/b"})
        self.assertEqual(t.paths_matching(self.lib, "parody:*"), {"/a"})
        self.assertEqual(t.paths_matching(self.lib, "nothing:*"), set())

    def test_completion(self):
        c = lambda text: t.complete(text, self.lib)
        self.assertEqual(c("ar"), "artist:")                                       # one namespace: finished with its colon
        self.assertEqual(c("pa"), "parody:")
        self.assertEqual(c("artist:m"), "artist:mimo ")                            # one value: finished with a space
        self.assertEqual(c("artist:"), "artist:")                                  # two values, nothing in common: unchanged
        self.assertEqual(c("sci -ar"), "sci -artist:")                             # the word being typed, the minus kept
        self.assertEqual(c("sc"), "sci-fi ")                                       # a plain tag
        self.assertEqual(c("zz"), "zz")
        self.assertEqual(c("la"), "language:")                                     # a suggested namespace not used yet
        self.assertEqual(c("g"), "g")                                              # genre and group: nothing more in common
        self.assertEqual(c("gr"), "group:")

    def test_the_order_of_a_tag_is_the_one_given_and_follows_moves_and_deletions(self):
        self.assertEqual(t.tag_order(self.lib, "artist:mimo"), [])
        t.set_tag_order(self.lib, "artist:mimo", ["/b", "/a", "/b"])
        self.assertEqual(t.tag_order(self.lib, "Artist:mimo"), ["/b", "/a"])          # duplicates dropped, the tag found whatever the case
        t.set_tag_order(self.lib, "nothing", ["/x"])                                  # no such tag: nothing written
        self.lib.moved([("/a", "/z")])
        self.assertEqual(t.tag_order(self.lib, "artist:mimo"), ["/b", "/z"])
        self.lib.forget(["/b"])
        self.assertEqual(t.tag_order(self.lib, "artist:mimo"), ["/z"])
        self.lib.untag(["/z", "/b"], ["artist:mimo"])                                   # the tag is gone: so is its order
        self.assertEqual(self.lib.db.execute("SELECT COUNT(*) FROM tag_order").fetchone()[0], 0)

    def test_merging_moves_the_comics_and_drops_the_old_tag(self):
        self.assertTrue(t.merge_tag(self.lib, "artist:foo", "artist:mimo"))
        self.assertEqual(sorted(self.lib.paths_with("artist:mimo")), ["/a", "/b"])
        self.assertNotIn("artist:foo", [n for n, _ in self.lib.all_tags()])
        self.assertFalse(t.merge_tag(self.lib, "x", "X"))                          # the same tag
        self.assertFalse(t.merge_tag(self.lib, "", "x"))

    def test_merging_into_a_new_name_renames(self):
        self.assertTrue(t.merge_tag(self.lib, "sci-fi", "genre:sci-fi"))
        self.assertEqual(sorted(self.lib.paths_with("genre:sci-fi")), ["/a", "/b"])
        self.assertEqual(self.lib.paths_with("sci-fi"), [])

    def test_renaming_a_namespace_merges_and_carries_its_colour(self):
        self.lib.tag(["/c"], ["author:mimo"])
        self.lib.set_colour("artist", 6)
        self.assertEqual(t.rename_namespace(self.lib, "artist", "author"), 2)
        self.assertEqual(sorted(self.lib.paths_with("author:mimo")), ["/a", "/b", "/c"])
        self.assertEqual(self.lib.paths_with("artist:mimo"), [])
        self.assertEqual(self.lib.colours(), {"author": 6})
        self.assertEqual(t.rename_namespace(self.lib, "artist", "x"), 0)
        self.assertEqual(t.rename_namespace(self.lib, "author", "author"), 0)

    def test_colours_are_stored_and_reset(self):
        self.assertEqual(self.lib.colours(), {})
        self.lib.set_colour("Artist", 3)
        self.lib.set_colour("artist", 4)
        self.assertEqual(self.lib.colours(), {"artist": 4})
        self.lib.set_colour("artist", None)
        self.assertEqual(self.lib.colours(), {})

    def test_an_old_library_file_gains_the_colours_table(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "library.db"
            import sqlite3
            db = sqlite3.connect(path)
            db.executescript("CREATE TABLE favourites (path TEXT PRIMARY KEY, added REAL NOT NULL);"
                             "CREATE TABLE tags (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE);"
                             "CREATE TABLE file_tags (path TEXT NOT NULL, tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,"
                             " PRIMARY KEY (path, tag_id)); CREATE TABLE excluded (path TEXT PRIMARY KEY);"
                             "INSERT INTO tags(name) VALUES ('old'); PRAGMA user_version = 1;")
            db.commit()
            db.close()
            lib = Library(path)
            from kurokkuwa_media.library import MIGRATIONS
            self.assertEqual((lib.version, [n for n, _ in lib.all_tags()]), (len(MIGRATIONS), []))     # (a tag with no comic is not listed)
            lib.set_colour("artist", 2)
            self.assertEqual(lib.colours(), {"artist": 2})
            lib.close()


if __name__ == "__main__":
    unittest.main()


class LookAlikes(unittest.TestCase):
    def test_tags_that_differ_by_case_or_underscore_or_dash_are_grouped_the_most_used_is_kept(self):
        got = t.look_alikes([("artist:mizuryu_kei", 2), ("artist:mizuryu-kei", 5), ("artist:santa", 1), ("Holiday", 1), ("holiday", 1)])
        self.assertEqual(got, [("artist:mizuryu-kei", ["artist:mizuryu_kei"]), ("holiday", ["Holiday"])])

    def test_a_tie_keeps_the_dashed_spelling_and_distinct_tags_are_left_alone(self):
        self.assertEqual(t.look_alikes([("a_b", 1), ("a-b", 1)]), [("a-b", ["a_b"])])
        self.assertEqual(t.look_alikes([("a", 1), ("b", 1), ("a-b", 1)]), [])
