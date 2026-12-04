"""The shared media index: migrations, roots, items, progress, two apps at once. Temporary files only."""
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from kurokkuwa_media.index import KINDS, MIGRATIONS, IndexTooNew, Item, MediaIndex


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        self.now += 1
        return self.now


def item(path, kind="comics", root="/lib", **kw):
    return Item(path, kind, root, kw.pop("size", 10), kw.pop("mtime", 5.0), **kw)


class Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "data" / "media.db"
        self.clock = Clock()

    def open(self, path=None):
        index = MediaIndex(path or self.file, self.clock)
        self.addCleanup(index.close)
        return index


class MigrationTests(Tmp):
    def test_a_new_file_gets_the_latest_version_in_wal_mode(self):
        index = self.open()
        self.assertEqual(index.version, len(MIGRATIONS))
        self.assertEqual(index.db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        self.assertTrue(self.file.exists())                        # the folder was created too

    def test_reopening_keeps_the_data_and_the_version(self):
        self.open().add_root("comics", "/lib")
        again = self.open()
        self.assertEqual(again.version, len(MIGRATIONS))
        self.assertEqual(again.roots("comics"), ["/lib"])

    def test_a_newer_file_is_refused_and_left_alone(self):
        self.file.parent.mkdir(parents=True)
        db = sqlite3.connect(self.file)
        db.execute(f"PRAGMA user_version = {len(MIGRATIONS) + 1}")
        db.execute("CREATE TABLE x (a)")
        db.commit()
        db.close()
        with self.assertRaises(IndexTooNew):
            MediaIndex(self.file)
        check = sqlite3.connect(self.file)
        self.addCleanup(check.close)
        self.assertEqual(check.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS) + 1)
        self.assertEqual(check.execute("SELECT name FROM sqlite_master WHERE name = 'roots'").fetchall(), [])

    def test_in_memory_works_without_a_file(self):
        index = MediaIndex(":memory:")
        self.addCleanup(index.close)
        index.add_root("music", "/m")
        self.assertEqual(index.roots("music"), ["/m"])


class RootAndItemTests(Tmp):
    def test_roots_are_per_kind_without_duplicates(self):
        index = self.open()
        index.add_root("comics", "/lib/")
        index.add_root("comics", "/lib")
        index.add_root("music", "/lib")
        self.assertEqual(index.roots("comics"), ["/lib"])
        self.assertEqual(index.roots("music"), ["/lib"])
        self.assertEqual(index.roots("videos"), [])

    def test_removing_a_root_forgets_its_items_only(self):
        index = self.open()
        index.add_root("comics", "/a")
        index.add_root("comics", "/b")
        index.upsert([item("/a/1.cbz", root="/a"), item("/b/2.cbz", root="/b")])
        index.remove_root("comics", "/a")
        self.assertEqual(index.roots("comics"), ["/b"])
        self.assertEqual([i.path for i in index.items("comics")], ["/b/2.cbz"])

    def test_an_item_round_trips_with_its_facts(self):
        index = self.open()
        index.upsert([item("/lib/x.cbz", title="X", series="S", number=2.5, duration=None, width=800, height=1200,
                           meta={"pages": 30, "é": "ü"})])
        got = index.item("/lib/x.cbz")
        self.assertEqual((got.title, got.series, got.number, got.width, got.meta), ("X", "S", 2.5, 800, {"pages": 30, "é": "ü"}))
        self.assertIsNone(index.item("/nope"))

    def test_refreshing_keeps_the_date_added(self):
        index = self.open()
        index.upsert([item("/lib/x.cbz", title="old")])
        added = index.item("/lib/x.cbz").added
        index.upsert([item("/lib/x.cbz", title="new", size=99)])
        got = index.item("/lib/x.cbz")
        self.assertEqual((got.title, got.size, got.added), ("new", 99, added))

    def test_orders(self):
        index = self.open()
        index.upsert([item("/lib/b.cbz", title="beta", series="S", number=2, mtime=3.0),
                      item("/lib/a.cbz", title="Alpha", series="S", number=10, mtime=1.0),
                      item("/lib/c.cbz", title="gamma", series="R", number=1, mtime=2.0)])
        names = lambda order: [i.title for i in index.items("comics", order=order)]
        self.assertEqual(names("title"), ["Alpha", "beta", "gamma"])        # case ignored
        self.assertEqual(names("recent"), ["beta", "gamma", "Alpha"])
        self.assertEqual(names("series"), ["gamma", "beta", "Alpha"])       # R, then S by number (2 before 10)
        self.assertEqual(names("unknown order"), ["Alpha", "beta", "gamma"])  # never injects anything
        self.assertEqual(len(index.items("comics", limit=2)), 2)
        self.assertEqual(index.count("comics"), 3)

    def test_known_lists_what_the_scanner_can_skip(self):
        index = self.open()
        index.upsert([item("/lib/a.cbz", size=1, mtime=2.0), item("/other/b.cbz", root="/other"), item("/lib/m.mp3", kind="music")])
        self.assertEqual(index.known("comics", "/lib"), {"/lib/a.cbz": (1, 2.0)})

    def test_removing_items_also_forgets_their_place(self):
        index = self.open()
        index.upsert([item("/lib/a.cbz")])
        index.set_progress("/lib/a.cbz", 5, 30)
        index.remove(["/lib/a.cbz", "/lib/never.cbz"])
        self.assertIsNone(index.item("/lib/a.cbz"))
        self.assertIsNone(index.progress("/lib/a.cbz"))

    def test_moving_a_folder_follows_every_item_and_place(self):
        index = self.open()
        index.upsert([item("/lib/100%_sure/a.cbz", root="/lib"), item("/lib/100%_sure/sub/b.cbz", root="/lib"),
                      item("/lib/100xsure/c.cbz", root="/lib")])         # a lookalike the % and _ must not match
        index.set_progress("/lib/100%_sure/a.cbz", 3, 30)
        index.moved("/lib/100%_sure", "/lib/renamed")
        paths = sorted(i.path for i in index.items("comics"))
        self.assertEqual(paths, ["/lib/100xsure/c.cbz", "/lib/renamed/a.cbz", "/lib/renamed/sub/b.cbz"])
        self.assertEqual(index.progress("/lib/renamed/a.cbz").position, 3)
        self.assertIsNone(index.progress("/lib/100%_sure/a.cbz"))

    def test_moving_one_file(self):
        index = self.open()
        index.upsert([item("/lib/a.cbz"), item("/lib/a.cbz.bak")])
        index.moved("/lib/a.cbz", "/lib/z.cbz")
        self.assertEqual(sorted(i.path for i in index.items("comics")), ["/lib/a.cbz.bak", "/lib/z.cbz"])

    def test_the_kinds_are_the_four_media(self):
        self.assertEqual(KINDS, ("comics", "pictures", "music", "videos"))


class ProgressTests(Tmp):
    def test_set_get_and_overwrite(self):
        index = self.open()
        self.assertIsNone(index.progress("/lib/a.cbz"))
        index.set_progress("/lib/a.cbz", 5, 30)
        index.set_progress("/lib/a.cbz", 8, 30)
        got = index.progress("/lib/a.cbz")
        self.assertEqual((got.position, got.total, got.finished), (8, 30, False))
        index.forget_progress("/lib/a.cbz")
        self.assertIsNone(index.progress("/lib/a.cbz"))

    def test_continuing_lists_the_started_unfinished_most_recent_first(self):
        index = self.open()
        index.upsert([item("/lib/a.cbz", title="a"), item("/lib/b.cbz", title="b"), item("/lib/c.cbz", title="c"),
                      item("/lib/m.mp3", kind="music", title="m")])
        index.set_progress("/lib/a.cbz", 5, 30)
        index.set_progress("/lib/b.cbz", 30, 30, finished=True)
        index.set_progress("/lib/c.cbz", 2, 20)                          # left most recently
        index.set_progress("/lib/m.mp3", 60, 300)
        index.set_progress("/lib/not-indexed.cbz", 1, 9)
        rows = index.continuing("comics")
        self.assertEqual([(i.title, p.position) for i, p in rows], [("c", 2), ("a", 5)])
        self.assertEqual(len(index.continuing("comics", limit=1)), 1)


class TwoAppsTests(Tmp):
    def test_one_reads_while_another_writes(self):
        writer, reader = self.open(), self.open()
        writer.upsert([item(f"/lib/{i}.cbz", title=str(i)) for i in range(50)])
        self.assertEqual(reader.count("comics"), 50)                   # seen at once by the other connection
        writer.db.execute("BEGIN")
        writer.db.execute("INSERT INTO roots(kind, path, added) VALUES ('comics', '/pending', 1)")
        self.assertEqual(reader.roots("comics"), [])                   # an open write does not block, nor leak, to a reader
        writer.db.execute("COMMIT")
        self.assertEqual(reader.roots("comics"), ["/pending"])

    def test_two_apps_starting_together_both_migrate_safely(self):
        errors, versions = [], []

        def start():                                                  # opened and closed in its own thread, like an app
            try:
                index = MediaIndex(self.file)
                versions.append(index.version)
                index.close()
            except Exception as exc:                                  # noqa: BLE001 - the test reports anything
                errors.append(exc)
        threads = [threading.Thread(target=start) for _ in range(6)]
        [t.start() for t in threads]
        [t.join(30) for t in threads]
        self.assertEqual(errors, [])
        self.assertEqual(versions, [len(MIGRATIONS)] * 6)


if __name__ == "__main__":
    unittest.main()
