import os
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from test_comics import png
from kurokkuwa_explorer.archive_write import _pictures, default_cbz_name, default_zip_name, make_cbz, make_zip


class MakeZipTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        (self.r / "d" / "sub").mkdir(parents=True)
        (self.r / "d" / "empty").mkdir()
        (self.r / "d" / "a.txt").write_text("alpha" * 100)
        (self.r / "d" / "sub" / "b.txt").write_text("beta")
        (self.r / "solo.txt").write_text("solo")
        os.symlink("a.txt", self.r / "d" / "link")

    def test_a_folder_with_everything_in_it(self):
        out = self.r / "out.zip"
        res = make_zip([self.r / "d"], out)
        self.assertTrue(res.ok)
        with zipfile.ZipFile(out) as z:
            names = z.namelist()
            self.assertEqual(z.read("d/sub/b.txt"), b"beta")
            self.assertIsNone(z.testzip())
        self.assertIn("d/empty/", names)
        self.assertIn("d/link", names)
        self.assertEqual([n for n in os.listdir(self.r) if "kurokkuwa-part" in n], [])

    def test_several_items_and_progress(self):
        seen = []
        res = make_zip([self.r / "solo.txt", self.r / "d"], self.r / "o.zip", progress=seen.append)
        self.assertTrue(res.ok)
        self.assertEqual(seen[-1].done_files, seen[-1].total_files)
        self.assertEqual(zipfile.ZipFile(self.r / "o.zip").read("solo.txt"), b"solo")

    def test_cancel_leaves_nothing(self):
        flag = threading.Event()
        flag.set()
        res = make_zip([self.r / "d"], self.r / "c.zip", cancel=flag)
        self.assertTrue(res.cancelled)
        self.assertFalse((self.r / "c.zip").exists())
        self.assertEqual([n for n in os.listdir(self.r) if n.endswith(".zip") or "part" in n], [])

    def test_names(self):
        self.assertEqual(default_zip_name([Path("/x/Photos")]), "Photos.zip")
        self.assertEqual(default_zip_name([Path("/x/Trip/a"), Path("/x/Trip/b")]), "Trip.zip")


class MakeCbzTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        book = self.r / "Book"
        (book / "sub").mkdir(parents=True)
        for n in ("10.png", "2.png", "1.png"):
            (book / n).write_bytes(png())
        (book / "sub" / "3.png").write_bytes(png())
        (book / "notes.txt").write_text("not a picture")
        (book / ".hidden.png").write_bytes(png())
        other = self.r / "Other"
        other.mkdir()
        (other / "1.png").write_bytes(png())
        (self.r / "loose2.png").write_bytes(png())
        (self.r / "loose10.png").write_bytes(png())
        (self.r / "readme.md").write_text("x")

    def names(self, paths):
        return [n for _, n in _pictures(paths)]

    def test_a_folder_gives_its_pictures_in_reading_order_and_nothing_else(self):
        self.assertEqual(self.names([self.r / "Book"]), ["1.png", "2.png", "10.png", "sub/3.png"])

    def test_several_folders_keep_their_names_so_equal_names_do_not_clash(self):
        names = self.names([self.r / "Book", self.r / "Other"])
        self.assertEqual(names[0], "Book/1.png")
        self.assertIn("Other/1.png", names)
        self.assertEqual(len(set(names)), len(names))

    def test_loose_pictures_are_taken_by_name_and_other_files_skipped(self):
        self.assertEqual(self.names([self.r / "loose10.png", self.r / "readme.md", self.r / "loose2.png"]), ["loose2.png", "loose10.png"])

    def test_the_cbz_is_a_stored_zip_that_the_reader_opens(self):
        out = self.r / "Book.cbz"
        seen = []
        res = make_cbz([self.r / "Book"], out, progress=seen.append)
        self.assertTrue(res.ok)
        with zipfile.ZipFile(out) as z:
            self.assertEqual(z.namelist(), ["1.png", "2.png", "10.png", "sub/3.png"])
            self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))
            self.assertIsNone(z.testzip())
        from kurokkuwa_media.comics import CbzSource
        self.assertEqual(CbzSource(out).count, 4)
        self.assertEqual(seen[-1].done_files, 4)
        self.assertEqual([n for n in os.listdir(self.r) if "part" in n], [])

    def test_no_picture_is_an_error_not_an_empty_comic(self):
        res = make_cbz([self.r / "readme.md"], self.r / "x.cbz")
        self.assertFalse(res.ok)
        self.assertEqual(res.failed[0][1], "no pictures")
        self.assertFalse((self.r / "x.cbz").exists())

    def test_cancel_leaves_nothing(self):
        flag = threading.Event()
        flag.set()
        res = make_cbz([self.r / "Book"], self.r / "c.cbz", cancel=flag)
        self.assertTrue(res.cancelled)
        self.assertEqual([n for n in os.listdir(self.r) if n.endswith(".cbz") or "part" in n], [])

    def test_names(self):
        self.assertEqual(default_cbz_name([self.r / "Book"]), "Book.cbz")                   # a folder: its name
        self.assertEqual(default_cbz_name([self.r / "loose2.png", self.r / "loose10.png"]), self.r.name + ".cbz")   # pictures: their folder


class CbzAppTests(LayoutCase):
    def run_job(self):
        end = __import__("time").monotonic() + 8
        while self.app.files.busy and __import__("time").monotonic() < end:
            self.app.files.tick()
        self.app.draw()

    def test_make_a_cbz_from_a_folder_of_pictures(self):
        book = self.home / "My Book"
        book.mkdir()
        for n in ("02.png", "01.png"):
            (book / n).write_bytes(png())
        self.app.browser.reload()
        self.app.browser.select_paths([str(book)])
        self.press("ctrl+shift+b")
        self.run_job()
        with zipfile.ZipFile(self.home / "My Book.cbz") as z:
            self.assertEqual(z.namelist(), ["01.png", "02.png"])
        self.assertEqual(self.app.browser.current.name, "My Book.cbz")

    def test_a_selection_without_pictures_says_so(self):
        self.app.browser.select_paths([str(self.home / "file01.txt")])
        self.press("ctrl+shift+b")
        self.run_job()
        self.assertFalse([n for n in os.listdir(self.home) if n.endswith(".cbz")])

    def test_an_archive_is_converted_and_the_original_stays(self):
        pack = self.home / "pack.zip"
        with zipfile.ZipFile(pack, "w") as z:
            for n in ("1.png", "2.png"):
                z.writestr(n, png())
        self.app.browser.reload()
        self.app.browser.select_paths([str(pack)])
        self.press("ctrl+shift+b")
        self.run_job()
        self.assertTrue(pack.exists())
        self.assertEqual(zipfile.ZipFile(self.home / "pack.cbz").namelist(), ["1.png", "2.png"])


class ZipAppTests(LayoutCase):
    def test_zip_the_selection(self):
        self.app.browser.select_paths([str(self.home / "alpha"), str(self.home / "file01.txt")])
        self.press("ctrl+shift+z")
        end = __import__("time").monotonic() + 8
        while self.app.files.busy and __import__("time").monotonic() < end:
            self.app.files.tick()
        self.app.draw()
        zips = [n for n in os.listdir(self.home) if n.endswith(".zip")]
        self.assertEqual(len(zips), 1)
        with zipfile.ZipFile(self.home / zips[0]) as z:
            self.assertIn("alpha/inner.txt", z.namelist())
            self.assertIn("file01.txt", z.namelist())
        self.assertEqual(self.app.browser.current.name, zips[0])


if __name__ == "__main__":
    unittest.main()
