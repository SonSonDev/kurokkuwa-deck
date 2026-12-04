"""The index scanner: what the names say (describe), the incremental walk, vanished files, an unplugged drive."""
import os
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media.index import MediaIndex
from kurokkuwa_media.scanner import Scanner, describe


class DescribeTests(unittest.TestCase):
    def d(self, kind, relative, root="/lib"):
        return describe(kind, f"{root}/{relative}", root, 10, 1.0)

    def test_comics_series_and_number_from_the_name(self):
        for name, series, number in (("Berserk 12.cbz", "Berserk", 12.0), ("Berserk v03.cbz", "Berserk", 3.0),
                                     ("Berserk #5.cbz", "Berserk", 5.0), ("Berserk_Vol.7.cbz", "Berserk", 7.0),
                                     ("[Group] Some Title 03 (Digital).cbz", "Some Title", 3.0)):
            it = self.d("comics", name)
            self.assertEqual((it.series, it.number), (series, number), name)

    def test_comics_without_a_number_take_their_folder_as_series(self):
        it = self.d("comics", "Berserk/One Shot.cbz")
        self.assertEqual((it.series, it.number, it.title), ("Berserk", None, "One Shot"))
        self.assertEqual(self.d("comics", "Standalone.cbz").series, "")

    def test_a_year_is_not_a_volume(self):
        it = self.d("comics", "Almanac 2026.cbz")
        self.assertEqual(it.number, 2026.0)                    # four digits are allowed: an issue number
        self.assertEqual(it.series, "Almanac")

    def test_episodes(self):
        it = self.d("videos", "Show Name S02E05 The Title.mkv")
        self.assertEqual((it.series, it.number, it.meta["season"], it.title), ("Show Name", 5.0, 2, "The Title"))
        it = self.d("videos", "show.name.s01e10.mkv")
        self.assertEqual((it.series, it.number), ("show name", 10.0))
        it = self.d("videos", "Series/Film.mkv")
        self.assertEqual((it.series, it.number), ("Series", None))

    def test_music_album_artist_and_track(self):
        it = self.d("music", "Artist/Album/03 - Song Name.mp3")
        self.assertEqual((it.series, it.meta.get("artist"), it.number, it.title), ("Album", "Artist", 3.0, "Song Name"))
        it = self.d("music", "Single.mp3")
        self.assertEqual((it.series, it.number, it.title), ("", None, "Single"))

    def test_pictures_take_their_folder_as_album(self):
        self.assertEqual(self.d("pictures", "Holidays/2026/img1.jpg").series, "2026")
        self.assertEqual(self.d("pictures", "img1.jpg").series, "")

    def test_a_name_made_only_of_punctuation_still_has_a_title(self):
        self.assertTrue(self.d("comics", "___.cbz").title)

    def test_what_is_between_brackets_is_left_out_of_a_comic_title_whatever_the_kind_and_nesting(self):
        for name, title in (("[Group (x)] Title 03 (Digital).cbz", "Title 03"), ("{Scan} [A] Berserk (2020) {v2}.cbz", "Berserk"),
                            ("] Title.cbz", "Title"), ("Title (part.cbz", "Title part"), ("Naruto [FR] 12.cbz", "Naruto 12"),
                            ("a [b [c] d] e.cbz", "a e"), ("[Only].cbz", "Only"), ("(Only) [Brackets].cbz", "Only Brackets")):
            self.assertEqual(self.d("comics", name).title, title, name)
        self.assertFalse(set(self.d("comics", "[A] ]x[ (b) {c}.cbz").title) & set("[](){}"))

    def test_other_media_keep_their_brackets(self):
        self.assertEqual(self.d("music", "Artist/Album/01 - Song [Live].mp3").title, "Song [Live]")


class Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name)
        self.lib = self.r / "lib"
        self.lib.mkdir()
        self.db = self.r / "media.db"
        self.index = MediaIndex(self.db)
        self.addCleanup(self.index.close)

    def touch(self, relative, size=3, mtime=None):
        p = self.lib / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)
        if mtime:
            os.utime(p, (mtime, mtime))
        return p

    def scan(self, kind="comics", **kw):
        s = Scanner(self.db, kind, [str(self.lib)], **kw).start()
        self.assertTrue(s.wait(), "the scan did not end")
        return s

    def paths(self, kind="comics"):
        return sorted(os.path.relpath(i.path, self.lib) for i in self.index.items(kind))


class ScannerTests(Tmp):
    def test_finds_the_media_of_its_kind_below_the_root(self):
        for n in ("a/one.cbz", "a/b/two.cbz", "top.cbz", "pic.jpg", "song.mp3", "notes.txt"):
            self.touch(n)
        s = self.scan()
        self.assertEqual(self.paths(), ["a/b/two.cbz", "a/one.cbz", "top.cbz"])
        self.assertEqual((s.seen, s.added, s.updated, s.removed, s.error), (3, 3, 0, 0, ""))
        self.scan("music")
        self.assertEqual(self.paths("music"), ["song.mp3"])

    def test_the_second_walk_reads_only_what_changed(self):
        for n in ("a.cbz", "b.cbz", "c.cbz"):
            self.touch(n, mtime=100)
        self.scan()
        self.touch("b.cbz", size=9, mtime=200)                   # changed
        self.touch("d.cbz", mtime=100)                           # new
        s = self.scan()
        self.assertEqual((s.seen, s.added, s.updated, s.removed), (4, 1, 1, 0))
        self.assertEqual(self.index.item(str(self.lib / "b.cbz")).size, 9)

    def test_what_vanished_is_forgotten_with_its_place(self):
        a, b = self.touch("a.cbz"), self.touch("b.cbz")
        self.scan()
        self.index.set_progress(str(a), 3, 10)
        a.unlink()
        s = self.scan()
        self.assertEqual((s.removed, self.paths()), (1, ["b.cbz"]))
        self.assertIsNone(self.index.progress(str(a)))

    def test_titles_made_with_older_rules_are_made_again_once_and_keep_what_was_read_from_the_files(self):
        p = self.touch("[Group (x)] Title (Digital).cbz")
        self.scan()
        it = self.index.item(str(p))
        it.title, it.meta = "] Title", {"pages": 24}                       # what an older scan stored, and a page count read since
        self.index.upsert([it])
        self.index.meta_set("describe-comics", "1")
        self.scan()
        again = self.index.item(str(p))
        self.assertEqual((again.title, again.meta), ("Title", {"pages": 24}))
        self.assertEqual(self.index.meta_get("describe-comics"), "2")
        again.title = "kept"                                              # the second scan does not redo what is up to date
        self.index.upsert([again])
        self.scan()
        self.assertEqual(self.index.item(str(p)).title, "kept")

    def test_a_file_moved_or_renamed_keeps_its_place_and_is_reported(self):
        a = self.touch("a/one.cbz", size=11, mtime=500)
        self.touch("other.cbz", size=5, mtime=600)
        self.scan()
        self.index.set_progress(str(a), 4, 10, False, 77.0)
        new = self.lib / "b" / "renamed.cbz"
        new.parent.mkdir()
        os.rename(a, new)                                                  # mv keeps size and modification time
        s = self.scan()
        self.assertEqual(s.moves, [(str(a), str(new))])
        self.assertEqual(self.paths(), ["b/renamed.cbz", "other.cbz"])
        place = self.index.progress(str(new))
        self.assertEqual((place.position, place.total, place.updated), (4, 10, 77.0))
        self.assertIsNone(self.index.progress(str(a)))

    def test_a_file_that_changed_or_has_a_twin_is_not_taken_for_a_move(self):
        a = self.touch("a.cbz", size=11, mtime=500)
        b, c = self.touch("b.cbz", size=7, mtime=500), self.touch("c.cbz", size=7, mtime=500)    # b and c look the same
        self.scan()
        self.index.set_progress(str(a), 4, 10)
        a.unlink()
        self.touch("a2.cbz", size=11, mtime=999)                           # same size, another date: another file
        b.unlink()
        c.unlink()
        self.touch("d.cbz", size=7, mtime=500)                             # one new file for two vanished twins: unsure
        s = self.scan()
        self.assertEqual(s.moves, [])
        self.assertIsNone(self.index.progress(str(self.lib / "a2.cbz")))

    def test_a_file_moved_from_one_folder_of_the_library_to_another_root_is_found_too(self):
        other = self.r / "second"
        other.mkdir()
        a = self.touch("a.cbz", size=9, mtime=300)
        self.index.add_root("comics", str(self.lib))
        self.index.add_root("comics", str(other))
        s = Scanner(self.db, "comics").start()
        self.assertTrue(s.wait())
        os.rename(a, other / "a.cbz")
        s = Scanner(self.db, "comics").start()
        self.assertTrue(s.wait())
        self.assertEqual(s.moves, [(str(a), str(other / "a.cbz"))])

    def test_an_unreadable_or_unplugged_root_keeps_its_items(self):
        self.touch("a.cbz")
        self.scan()
        gone = self.r / "elsewhere"
        self.lib.rename(gone)                                    # the drive is unplugged
        s = self.scan()
        self.assertEqual(self.paths(), ["a.cbz"])
        self.assertEqual((s.removed, s.unreadable), (0, [str(self.lib)]))

    def test_hidden_and_excluded_folders_are_skipped(self):
        for n in (".hidden/a.cbz", "skip/b.cbz", "keep/c.cbz", ".dot.cbz"):
            self.touch(n)
        self.scan(is_excluded=lambda path: path.endswith("/skip"))
        self.assertEqual(self.paths(), ["keep/c.cbz"])
        self.scan(include_hidden=True)
        self.assertEqual(self.paths(), [".dot.cbz", ".hidden/a.cbz", "keep/c.cbz", "skip/b.cbz"])

    def test_the_roots_of_the_index_are_used_by_default(self):
        self.touch("a.cbz")
        self.index.add_root("comics", str(self.lib))
        s = Scanner(self.db, "comics").start()
        self.assertTrue(s.wait())
        self.assertEqual(self.paths(), ["a.cbz"])

    def test_many_files_are_written_in_batches(self):
        for i in range(250):
            self.touch(f"s/book {i:03d}.cbz")
        s = self.scan()
        self.assertEqual((s.added, self.index.count("comics")), (250, 250))
        series = {i.series for i in self.index.items("comics")}
        self.assertEqual(series, {"book"})

    def test_cancel_stops_early_and_forgets_nothing(self):
        for i in range(30):
            self.touch(f"b{i:02d}.cbz")
        self.scan()
        s = Scanner(self.db, "comics", [str(self.lib)])
        s.cancel()
        s.start()
        self.assertTrue(s.wait())
        self.assertEqual(self.index.count("comics"), 30)         # a cancelled walk never removes

    def test_a_bad_kind_is_refused_and_a_broken_index_is_reported_not_raised(self):
        with self.assertRaises(ValueError):
            Scanner(self.db, "books")
        s = Scanner("/proc/nope/x.db", "comics", ["/x"]).start()           # a place where no file can be created
        self.assertTrue(s.wait())
        self.assertTrue(s.error)


if __name__ == "__main__":
    unittest.main()
