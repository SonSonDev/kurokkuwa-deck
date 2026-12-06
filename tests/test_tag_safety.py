"""The safety net around tag changes: copies of the library file before bulk changes, and one step of undo."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kurokkuwa_comics.catalogue import Catalogue
from kurokkuwa_media.library import Library
from kurokkuwa_media.progress import ProgressStore


class Snapshots(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.lib = Library(self.dir / "library.db")
        self.addCleanup(self.lib.close)
        self.lib.tag(["/a.cbz"], ["artist:mimo", "sci-fi"])

    def copies(self):
        return sorted((self.dir / "library-backups").glob("library-*.db"))

    def test_a_copy_holds_the_tags_of_the_moment(self):
        made = self.lib.snapshot()
        self.lib.untag(["/a.cbz"], ["sci-fi"])
        copy = Library(made)
        self.addCleanup(copy.close)
        self.assertEqual(copy.tags_of("/a.cbz"), ["artist:mimo", "sci-fi"])
        self.assertEqual(self.lib.tags_of("/a.cbz"), ["artist:mimo"])

    def test_a_recent_copy_is_enough_for_a_run_of_changes(self):
        self.assertIsNotNone(self.lib.snapshot())
        self.assertIsNone(self.lib.snapshot())
        self.assertEqual(len(self.copies()), 1)

    def test_only_the_newest_copies_are_kept(self):
        folder = self.dir / "library-backups"
        folder.mkdir()
        for stamp in ("20260101-000000", "20260102-000000", "20260103-000000"):
            (folder / f"library-{stamp}.db").write_bytes(b"old")
        old = 1_000_000_000
        for f in folder.glob("*.db"):
            import os
            os.utime(f, (old, old))
        self.lib.snapshot(keep=3)
        names = [f.name for f in self.copies()]
        self.assertEqual(len(names), 3)
        self.assertNotIn("library-20260101-000000.db", names)

    def test_a_library_in_memory_makes_no_copy(self):
        self.assertIsNone(Library().snapshot())


class Undoing(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.lib = Library(self.dir / "library.db")
        self.addCleanup(self.lib.close)
        self.cat = Catalogue(ProgressStore(self.dir / "progress.json"), library=self.lib)
        self.lib.tag(["/a.cbz"], ["sci-fi"])

    def tags(self, path):
        return self.lib.tags_of(path)

    def test_giving_tags_to_several_comics_is_taken_back_exactly(self):
        self.cat.tag(["/a.cbz", "/b.cbz"], ["sci-fi", "artist:mimo"])
        self.assertEqual(self.tags("/b.cbz"), ["artist:mimo", "sci-fi"])
        self.assertTrue(self.cat.undo_tags())
        self.assertEqual(self.tags("/a.cbz"), ["sci-fi"])                       # it had sci-fi before: it keeps it
        self.assertEqual(self.tags("/b.cbz"), [])

    def test_taking_a_tag_off_is_given_back_only_where_it_was(self):
        self.lib.tag(["/b.cbz"], ["other"])
        self.cat.tag(["/a.cbz", "/b.cbz"], [], ["sci-fi"])
        self.assertEqual(self.tags("/a.cbz"), [])
        self.cat.undo_tags()
        self.assertEqual(self.tags("/a.cbz"), ["sci-fi"])
        self.assertEqual(self.tags("/b.cbz"), ["other"])                        # b never had it: nothing appears

    def test_there_is_one_step_and_nothing_after_it(self):
        self.cat.tag(["/b.cbz"], ["x"])
        self.assertTrue(self.cat.undo_tags())
        self.assertFalse(self.cat.undo_tags())

    def test_a_rename_forgets_the_step_whose_names_may_be_gone(self):
        self.cat.tag(["/b.cbz"], ["x"])
        self.cat.rename_tag("x", "y")
        self.assertFalse(self.cat.undo_tags())
        self.assertEqual(self.tags("/b.cbz"), ["y"])

    def test_bulk_changes_and_renames_copy_the_library_first_a_single_tick_does_not(self):
        self.cat.tag(["/a.cbz"], ["one"])
        self.assertFalse((self.dir / "library-backups").exists())
        self.cat.tag(["/a.cbz"], ["two", "three"])
        self.assertEqual(len(list((self.dir / "library-backups").glob("library-*.db"))), 1)

    def test_a_copy_that_fails_never_stops_the_change(self):
        with mock.patch.object(Library, "snapshot", side_effect=OSError("disk full")):
            self.cat.tag(["/a.cbz", "/b.cbz"], ["x", "y"])
        self.assertEqual(self.tags("/b.cbz"), ["x", "y"])


if __name__ == "__main__":
    unittest.main()
