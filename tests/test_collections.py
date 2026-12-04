import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media import collections as col
from kurokkuwa_media.library import Library


class Collections(unittest.TestCase):
    def setUp(self):
        self.lib = Library(":memory:")

    def test_creating_listing_renaming_and_deleting(self):
        a, b = col.create(self.lib, "To read"), col.create(self.lib, "  Summer   2026 ")
        self.assertEqual([(c.name, c.count) for c in col.all_collections(self.lib)], [("To read", 0), ("Summer 2026", 0)])
        self.assertIsNone(col.create(self.lib, "to READ"))                         # the name is taken, whatever the case
        self.assertIsNone(col.create(self.lib, "   "))
        self.assertTrue(col.rename(self.lib, b, "Holidays"))
        self.assertFalse(col.rename(self.lib, b, "to read"))                       # belongs to another
        self.assertFalse(col.rename(self.lib, b, ""))
        self.assertTrue(col.rename(self.lib, a, "TO READ"))                        # a change of case is fine for itself
        col.delete(self.lib, a)
        self.assertEqual([c.name for c in col.all_collections(self.lib)], ["Holidays"])

    def test_the_order_is_the_one_given_and_duplicates_are_skipped(self):
        c = col.create(self.lib, "x")
        self.assertEqual(col.add(self.lib, c, ["/c", "/a", "/b", "/a"]), 3)
        self.assertEqual(col.paths(self.lib, c), ["/c", "/a", "/b"])               # not alphabetical: the owner's order
        self.assertEqual(col.add(self.lib, c, ["/b", "/d"]), 1)
        self.assertEqual(col.paths(self.lib, c), ["/c", "/a", "/b", "/d"])

    def test_moving_a_file_to_a_position_and_removing(self):
        c = col.create(self.lib, "x")
        col.add(self.lib, c, ["/a", "/b", "/c", "/d"])
        col.move(self.lib, c, "/d", 0)
        self.assertEqual(col.paths(self.lib, c), ["/d", "/a", "/b", "/c"])
        col.move(self.lib, c, "/d", 99)                                            # past the end: last
        self.assertEqual(col.paths(self.lib, c), ["/a", "/b", "/c", "/d"])
        col.move(self.lib, c, "/zzz", 0)                                           # not in it: nothing
        col.remove(self.lib, c, ["/b", "/nope"])
        self.assertEqual(col.paths(self.lib, c), ["/a", "/c", "/d"])
        self.assertEqual(col.all_collections(self.lib)[0].count, 3)

    def test_a_file_can_be_in_several_collections(self):
        a, b = col.create(self.lib, "a"), col.create(self.lib, "b")
        col.add(self.lib, a, ["/x"])
        col.add(self.lib, b, ["/x", "/y"])
        self.assertEqual(sorted(col.containing(self.lib, "/x")), sorted([a, b]))
        self.assertEqual(col.containing(self.lib, "/nowhere"), [])

    def test_deleting_a_collection_keeps_nothing_of_its_list(self):
        c = col.create(self.lib, "x")
        col.add(self.lib, c, ["/a"])
        col.delete(self.lib, c)
        self.assertEqual(col.paths(self.lib, c), [])
        self.assertEqual(self.lib.db.execute("SELECT COUNT(*) FROM collection_items").fetchone()[0], 0)

    def test_moving_and_deleting_files_through_the_explorer_is_followed(self):
        c = col.create(self.lib, "x")
        col.add(self.lib, c, ["/old/a.cbz", "/old/b.cbz", "/keep/c.cbz"])
        self.lib.moved([("/old", "/new")])
        self.assertEqual(col.paths(self.lib, c), ["/new/a.cbz", "/new/b.cbz", "/keep/c.cbz"])
        self.lib.forget(["/new/a.cbz"])
        self.assertEqual(col.paths(self.lib, c), ["/new/b.cbz", "/keep/c.cbz"])

    def test_an_old_library_file_gains_the_tables(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "library.db"
            lib = Library(path)
            lib.db.execute("PRAGMA user_version = 2")
            lib.db.execute("DROP TABLE tag_order")
            lib.db.execute("DROP TABLE collection_items")
            lib.db.execute("DROP TABLE collections")
            lib.db.commit()
            lib.close()
            lib = Library(path)
            from kurokkuwa_media.library import MIGRATIONS
            self.assertEqual(lib.version, len(MIGRATIONS))
            c = col.create(lib, "x")
            col.add(lib, c, ["/a"])
            self.assertEqual(col.paths(lib, c), ["/a"])
            lib.close()

    def test_the_export_carries_the_collections_and_the_import_merges_them_by_name(self):
        c = col.create(self.lib, "To read")
        col.add(self.lib, c, ["/b", "/a"])
        data = self.lib.export_data()
        self.assertEqual(data["collections"], [{"name": "To read", "paths": ["/b", "/a"]}])
        other = Library(":memory:")
        d = col.create(other, "to read")                                           # the same name, other case, with one file
        col.add(other, d, ["/z"])
        self.assertEqual(other.import_data(data)[1], "")
        self.assertEqual(col.paths(other, d), ["/z", "/b", "/a"])                  # merged at the end, nothing replaced
        self.assertEqual(len(col.all_collections(other)), 1)
        self.assertEqual(other.import_data({"format": "kurokkuwa-library", "version": 1, "collections": [5, {"name": 3}]})[1], "")



if __name__ == "__main__":
    unittest.main()
