import os
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from test_comics import png
from kurokkuwa_media import comic_edit as e

NAMES = tuple(f"p{i:02d}.png" for i in range(1, 11))
INFO = b"<ComicInfo><Series>X</Series><PageCount>10</PageCount></ComicInfo>"


class RemovePages(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.addCleanup(self._t.cleanup)
        self.path = self.r / "book.cbz"
        with zipfile.ZipFile(self.path, "w", zipfile.ZIP_STORED) as z:
            for n in NAMES:
                z.writestr(n, png((int(n[1:3]) * 20, 0, 0)))
            z.writestr("ComicInfo.xml", INFO, compress_type=zipfile.ZIP_DEFLATED)

    def members(self):
        with zipfile.ZipFile(self.path) as z:
            return z.namelist()

    def test_removes_the_chosen_pages_and_updates_the_count(self):
        before = zipfile.ZipFile(self.path).read("p05.png")
        res = e.remove_pages(self.path, ["p02.png", "p03.png", "p09.png"])
        self.assertTrue(res.ok)
        self.assertEqual(res.removed, ("p02.png", "p03.png", "p09.png"))
        self.assertEqual(len(res.kept), 7)
        self.assertEqual(len(self.members()), 8)
        with zipfile.ZipFile(self.path) as z:
            self.assertEqual(z.read("p05.png"), before)
            self.assertIn(b"<PageCount>7</PageCount>", z.read("ComicInfo.xml"))
            self.assertIsNone(z.testzip())
        self.assertEqual([p.name for p in self.r.iterdir()], ["book.cbz"])      # no temporary file left

    def test_other_members_keep_their_compression(self):
        e.remove_pages(self.path, ["p01.png"])
        with zipfile.ZipFile(self.path) as z:
            self.assertEqual(z.getinfo("p02.png").compress_type, zipfile.ZIP_STORED)
            self.assertEqual(z.getinfo("ComicInfo.xml").compress_type, zipfile.ZIP_DEFLATED)

    def test_backup_is_a_copy_of_the_original_and_never_overwritten(self):
        original = self.path.read_bytes()
        folder = self.r / "bak"
        a = e.remove_pages(self.path, ["p01.png"], folder)
        self.assertEqual(a.backup.read_bytes(), original)
        b = e.remove_pages(self.path, ["p02.png"], folder)
        self.assertNotEqual(a.backup, b.backup)
        self.assertEqual(a.backup.read_bytes(), original)

    def test_no_backup_when_no_folder(self):
        self.assertIsNone(e.remove_pages(self.path, ["p01.png"]).backup)

    def test_refusals_leave_the_book_untouched(self):
        original = self.path.read_bytes()
        for members, why in ((["nope.png"], e.NO_SUCH_PAGE), ([], e.NO_SUCH_PAGE),
                             (["ComicInfo.xml"], e.NO_SUCH_PAGE), (list(NAMES), e.NO_PAGE_LEFT)):
            res = e.remove_pages(self.path, members)
            self.assertEqual((res.ok, res.reason), (False, why))
        self.assertEqual(self.path.read_bytes(), original)

    def test_not_a_zip(self):
        rar = self.r / "a.cbr"
        rar.write_bytes(b"Rar!\x1a\x07\x00 not a zip")
        self.assertEqual(e.can_edit(rar), e.NOT_ZIP)
        self.assertEqual(e.remove_pages(rar, ["x"]).reason, e.NOT_ZIP)
        self.assertEqual(e.can_edit(self.r / "missing.cbz"), e.NOT_ZIP)

    def test_read_only_folder(self):
        with mock.patch("os.access", return_value=False):
            self.assertEqual(e.can_edit(self.path), e.NOT_WRITABLE)

    def test_not_enough_space(self):
        with mock.patch("shutil.disk_usage", return_value=mock.Mock(free=10)):
            self.assertEqual(e.remove_pages(self.path, ["p01.png"]).reason, e.NO_SPACE)

    def test_failure_in_the_middle_keeps_the_original_and_cleans_up(self):
        original = self.path.read_bytes()
        with mock.patch("os.replace", side_effect=OSError("boom")):
            res = e.remove_pages(self.path, ["p01.png"])
        self.assertEqual((res.ok, res.reason), (False, e.FAILED))
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual([p.name for p in self.r.iterdir()], ["book.cbz"])

    def test_keeps_the_permissions(self):
        os.chmod(self.path, 0o640)
        e.remove_pages(self.path, ["p01.png"])
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)


class Purge(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.addCleanup(self._t.cleanup)
        for name, days in (("old.cbz", 40), ("new.cbz", 2), ("notes.txt", 400)):
            f = self.r / name
            f.write_bytes(b"x")
            os.utime(f, (time.time() - days * 86400,) * 2)

    def names(self):
        return sorted(p.name for p in self.r.iterdir())

    def test_deletes_only_old_comics(self):
        self.assertEqual(e.purge_backups(self.r, "month"), 1)
        self.assertEqual(self.names(), ["new.cbz", "notes.txt"])

    def test_week_and_forever(self):
        self.assertEqual(e.purge_backups(self.r, "never"), 0)
        self.assertEqual(self.names(), ["new.cbz", "notes.txt", "old.cbz"])
        self.assertEqual(e.purge_backups(self.r, "week"), 1)

    def test_missing_folder_and_unknown_choice(self):
        self.assertEqual(e.purge_backups(self.r / "none", "month"), 0)
        self.assertEqual(e.purge_backups(self.r, "bogus"), 0)


if __name__ == "__main__":
    unittest.main()
