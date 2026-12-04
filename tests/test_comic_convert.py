import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from test_comics import png
from kurokkuwa_media import comic_convert as cv
from kurokkuwa_media.comics import CbzSource


class Convert(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.addCleanup(self._t.cleanup)

    def zip(self, name="book.zip", pages=("p1.png", "p2.png", "p10.png"), extra=()):
        path = self.r / name
        with zipfile.ZipFile(path, "w") as z:
            for n in pages:
                z.writestr(n, png())
            for n, data in extra:
                z.writestr(n, data)
        return path

    def test_a_zip_becomes_a_cbz_beside_it_and_the_original_stays(self):
        src = self.zip(extra=[("ComicInfo.xml", b"<ComicInfo><Series>X</Series></ComicInfo>")])
        res = cv.convert_to_cbz(src)
        self.assertTrue(res.ok)
        self.assertEqual((res.target, res.original), (self.r / "book.cbz", None))
        self.assertTrue(src.exists())
        self.assertEqual(res.target.read_bytes(), src.read_bytes())                 # copied as it is: nothing lost
        self.assertEqual(CbzSource(res.target).count, 3)

    def test_the_original_can_be_moved_to_a_folder_of_copies(self):
        src = self.zip()
        folder = self.r / "copies"
        (folder).mkdir()
        (folder / "book.zip").write_bytes(b"older copy")
        res = cv.convert_to_cbz(src, folder)
        self.assertEqual((res.ok, res.original), (True, folder / "book (2).zip"))      # a taken name gets a number
        self.assertFalse(src.exists())
        self.assertEqual((folder / "book.zip").read_bytes(), b"older copy")

    def test_a_name_that_exists_is_never_overwritten(self):
        src = self.zip()
        (self.r / "book.cbz").write_bytes(b"mine")
        res = cv.convert_to_cbz(src)
        self.assertEqual(res.target, self.r / "book (2).cbz")
        self.assertEqual((self.r / "book.cbz").read_bytes(), b"mine")

    def test_a_rar_is_read_page_by_page_and_written_as_a_zip_in_the_same_order(self):
        rar = self.r / "book.cbr"
        rar.write_bytes(b"Rar!\x1a\x07\x00 not really")
        pages = ["10.png", "2.png", "1.png", "sub/3.png"]

        class Fake:
            count = len(pages)
            pages_ = pages

            def __init__(self, path):
                self.pages = ["1.png", "2.png", "10.png", "sub/3.png"]                 # reading order, as CbzSource gives it
                self.count = 4

            def _read(self, member):
                return png((len(member), 0, 0))

        res = cv.convert_to_cbz(rar, book=Fake)
        self.assertTrue(res.ok, res)
        with zipfile.ZipFile(res.target) as z:
            self.assertEqual(z.namelist(), ["1.png", "2.png", "10.png", "sub/3.png"])
            self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))      # not recompressed
            self.assertIsNone(z.testzip())
        self.assertEqual(CbzSource(res.target).count, 4)
        self.assertTrue(rar.exists())

    @unittest.skipUnless(shutil.which("7z"), "7z is not installed")
    def test_a_real_7z_archive_is_converted_through_7z(self):
        folder = self.r / "pages"
        folder.mkdir()
        for n in ("01.png", "02.png", "10.png"):
            (folder / n).write_bytes(png())
        archive = self.r / "book.7z"
        subprocess.run(["7z", "a", "-bd", str(archive), str(folder / "*")], check=True, capture_output=True)
        res = cv.convert_to_cbz(archive)
        self.assertTrue(res.ok, res)
        with zipfile.ZipFile(res.target) as z:
            self.assertEqual(z.namelist(), ["01.png", "02.png", "10.png"])
            self.assertEqual(z.read("02.png"), png())

    def test_names_that_try_to_climb_out_are_made_harmless(self):
        self.assertEqual(cv._safe("../../etc/passwd"), "etc/passwd")
        self.assertEqual(cv._safe("/abs/x.png"), "abs/x.png")
        self.assertEqual(cv._safe("a\\b\\c.png"), "a/b/c.png")
        self.assertEqual(cv._safe("../.."), "")

    def test_refusals_change_nothing(self):
        cbz = self.zip("done.cbz")
        txt = self.r / "note.txt"
        txt.write_text("x")
        empty = self.r / "empty.zip"
        with zipfile.ZipFile(empty, "w") as z:
            z.writestr("readme.txt", "no pages")
        for path, why in ((cbz, cv.NOT_CONVERTIBLE), (txt, cv.NOT_CONVERTIBLE), (self.r / "missing.zip", cv.NOT_CONVERTIBLE), (empty, cv.NO_PAGES)):
            res = cv.convert_to_cbz(path)
            self.assertEqual((res.ok, res.reason), (False, why), path.name)
        self.assertEqual(sorted(p.name for p in self.r.iterdir()), ["done.cbz", "empty.zip", "note.txt"])

    def test_a_failure_in_the_middle_leaves_no_file_and_keeps_the_original(self):
        src = self.zip()
        with mock.patch("os.replace", side_effect=OSError("boom")):
            res = cv.convert_to_cbz(src)
        self.assertEqual((res.ok, res.reason), (False, cv.FAILED))
        self.assertEqual([p.name for p in self.r.iterdir()], ["book.zip"])

    def test_not_enough_space(self):
        src = self.zip()
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=10)):
            self.assertEqual(cv.convert_to_cbz(src).reason, cv.NO_SPACE)

    def test_can_convert(self):
        for name in ("a.zip", "a.RAR", "a.7z", "a.cbr", "a.cb7"):
            self.assertTrue(cv.can_convert(name), name)
        for name in ("a.cbz", "a.tar", "a.pdf"):
            self.assertFalse(cv.can_convert(name), name)


if __name__ == "__main__":
    unittest.main()
