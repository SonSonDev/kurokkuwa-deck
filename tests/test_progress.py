"""The progress store (places of books and films in the shared index) and the one-time import of the old JSON files."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media import progress as pr
from kurokkuwa_media.index import MediaIndex
from kurokkuwa_media.progress import MIGRATED, ProgressStore, migrate_json_progress, store_for


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name)
        self.addCleanup(pr.close_stores)
        self.clock = Clock()

    def index(self, name="media.db"):
        index = MediaIndex(self.r / name)
        self.addCleanup(index.close)
        return index


class StoreTests(Tmp):
    def test_the_first_place_is_written_at_once_then_writes_are_spaced(self):
        index = self.index()
        store = ProgressStore(index, self.clock, flush_seconds=10)
        store.put("/a", 1, 9)
        self.assertEqual(index.progress("/a").position, 1)
        self.clock.now += 3
        store.put("/a", 2, 9)
        self.assertEqual(index.progress("/a").position, 1)          # too soon: kept in memory
        self.assertEqual(store.get("/a").position, 2)               # but read back from memory first
        self.clock.now += 10
        store.put("/a", 3, 9)
        self.assertEqual(index.progress("/a").position, 3)

    def test_flush_writes_everything_pending(self):
        index = self.index()
        store = ProgressStore(index, self.clock)
        store.put("/a", 1, 9)
        self.clock.now += 1
        store.put("/b", 4, 9)
        store.put("/c", 5, 9)
        store.flush()
        self.assertEqual([index.progress(p).position for p in ("/a", "/b", "/c")], [1, 4, 5])

    def test_forgetting_is_buffered_too(self):
        index = self.index()
        store = ProgressStore(index, self.clock)
        store.put("/a", 1, 9)
        self.clock.now += 1
        store.forget("/a")
        self.assertIsNone(store.get("/a"))
        self.assertIsNotNone(index.progress("/a"))                  # not written yet
        store.flush()
        self.assertIsNone(index.progress("/a"))

    def test_a_failing_disk_loses_nothing_and_never_raises(self):
        index = self.index()
        store = ProgressStore(index, self.clock)
        original = index.set_progress

        def broken(*a, **k):
            raise OSError("disk full")
        index.set_progress = broken
        store.put("/a", 1, 9)                                       # must not raise
        self.assertEqual(store.get("/a").position, 1)
        index.set_progress = original
        self.clock.now += 20
        store.flush()
        self.assertEqual(index.progress("/a").position, 1)          # written when the disk works again

    def test_a_busy_database_loses_nothing_and_never_raises(self):
        index = self.index()
        store = ProgressStore(index, self.clock)
        original = index.set_progress

        def busy(*a, **k):
            raise sqlite3.OperationalError("database is locked")      # another app is writing the shared index
        index.set_progress = busy
        store.put("/a", 1, 9)                                       # must not raise
        index.set_progress = original
        self.clock.now += 20
        store.flush()
        self.assertEqual(index.progress("/a").position, 1)


class MigrationTests(Tmp):
    def files(self, reading=None, playback=None):
        if reading is not None:
            (self.r / "reading-progress.json").write_text(reading if isinstance(reading, str) else json.dumps(reading))
        if playback is not None:
            (self.r / "playback-progress.json").write_text(playback if isinstance(playback, str) else json.dumps(playback))
        return self.r / "reading-progress.json", self.r / "playback-progress.json"

    def test_both_files_are_imported_once_and_left_untouched(self):
        reading, playback = self.files({"/b.cbz": {"page": 4, "count": 10, "at": 500.0}, "/done.cbz": {"page": 9, "count": 10, "at": 600.0}},
                                       {"/f.mp4": {"at": 300.5, "duration": 900.0, "seen": 700.0}})
        before = (reading.read_text(), playback.read_text())
        index = self.index()
        self.assertEqual(migrate_json_progress(index, reading, playback), 3)
        b = index.progress("/b.cbz")
        self.assertEqual((b.position, b.total, b.finished, b.updated), (4, 10, False, 500.0))
        self.assertTrue(index.progress("/done.cbz").finished)       # the last page: finished
        f = index.progress("/f.mp4")
        self.assertEqual((f.position, f.total, f.updated), (300.5, 900.0, 700.0))
        self.assertEqual((reading.read_text(), playback.read_text()), before)
        self.assertEqual(index.meta_get(MIGRATED), "1")
        index.set_progress("/b.cbz", 6, 10)                         # a later place is not overwritten by a second import
        self.assertEqual(migrate_json_progress(index, reading, playback), 0)
        self.assertEqual(index.progress("/b.cbz").position, 6)

    def test_missing_damaged_and_odd_files_import_nothing_and_do_not_raise(self):
        index = self.index()
        reading, playback = self.files("{oops", {"/a": {"at": "x"}, "/b": 3, "/c": {"at": 5}, "/d": {"at": 50, "duration": 600}})
        self.assertEqual(migrate_json_progress(index, reading, playback), 1)    # only /d is complete
        empty = self.index("other.db")
        self.assertEqual(migrate_json_progress(empty, self.r / "none.json", self.r / "none2.json"), 0)   # no file at all

    def test_an_entry_missing_its_count_is_skipped(self):
        index = self.index()
        reading, playback = self.files({"/a": {"page": 2}, "/b": {"page": 2, "count": 0}, "/c": {"page": "x", "count": 5}}, {})
        self.assertEqual(migrate_json_progress(index, reading, playback), 0)


class StoreForTests(Tmp):
    def test_one_store_per_data_folder_and_the_old_files_are_found_in_the_config_folder(self):
        config = self.r / "cfg"
        config.mkdir()
        (config / "reading-progress.json").write_text(json.dumps({"/b.cbz": {"page": 2, "count": 8, "at": 1.0}}))
        a = store_for(self.r / "data-a", config)
        self.assertIs(a, store_for(self.r / "data-a", config))
        self.assertIsNot(a, store_for(self.r / "data-b", config))
        self.assertEqual(a.get("/b.cbz").position, 2)
        self.assertTrue((self.r / "data-a" / "media.db").exists())

    def test_a_broken_migration_never_keeps_the_app_from_starting(self):
        config = self.r / "cfg"
        config.mkdir()
        (config / "reading-progress.json").write_text("not json at all")
        self.assertIsNone(store_for(self.r / "d", config).get("/x"))

    def test_close_stores_flushes_and_forgets(self):
        s = store_for(self.r / "d", self.r)
        s.put("/a", 1, 5)
        s.put("/a", 2, 5)                                           # pending (too soon after the first write)
        pr.close_stores()
        again = store_for(self.r / "d", self.r)
        self.assertIsNot(again, s)
        self.assertEqual(again.get("/a").position, 2)


class AppTests(unittest.TestCase):
    """The explorer keeps the places of books in its own data folder (never the owner's real one in a test)."""
    def test_reading_a_book_writes_its_place_under_the_apps_data_folder(self):
        import io
        import os
        import sys
        import zipfile
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from PIL import Image
        from test_layouts import LayoutCase

        class Case(LayoutCase):
            def runTest(self):
                pass
        case = Case()
        case.setUp()
        self.addCleanup(case.tearDown)
        self.addCleanup(pr.close_stores)
        book = case.home / "book.cbz"
        with zipfile.ZipFile(book, "w") as z:
            for i in range(1, 7):
                buf = io.BytesIO()
                Image.new("RGB", (40, 60), (i * 30, 90, 160)).save(buf, "PNG")
                z.writestr(f"{i:02d}.png", buf.getvalue())
        case.app.open_path(str(book))
        case.press("pagedown", "pagedown")
        case.press("escape")
        db = case.root / "s" / "data" / "media.db"
        self.assertTrue(db.exists(), "the place goes under the app's own shared folder")
        self.assertGreaterEqual(case.app.progress_store().get(str(book)).position, 1)


if __name__ == "__main__":
    unittest.main()
