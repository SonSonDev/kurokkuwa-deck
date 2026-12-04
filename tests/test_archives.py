import dataclasses
import io
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from kurokkuwa_explorer import archives as ar
from kurokkuwa_explorer.archives import Archive, ArchiveError, Limits


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        self.out = self.r / "out"

    def zip(self, name="a.zip", files=None, **kw):
        p = self.r / name
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in (files or {"readme.txt": b"hello", "docs/a.txt": b"A" * 100, "docs/deep/b.txt": b"B"}).items():
                if isinstance(data, zipfile.ZipInfo):
                    z.writestr(data, b"x")
                else:
                    z.writestr(n, data)
        return p

    def tar(self, name="a.tar.gz", build=None):
        p = self.r / name
        with tarfile.open(p, "w:gz") as t:
            (build or self._default_tar)(t)
        return p

    @staticmethod
    def _default_tar(t):
        for n, data in (("top.txt", b"top"), ("d/inner.txt", b"inner")):
            i = tarfile.TarInfo(n)
            i.size = len(data)
            i.mtime = 1_700_000_000
            t.addfile(i, io.BytesIO(data))

    def leftovers(self):
        return sorted(p.name for p in self.r.iterdir() if "kurokkuwa-part" in p.name)


class NameTests(unittest.TestCase):
    def test_kinds_and_stems(self):
        self.assertEqual([ar.archive_kind(n) for n in ("a.ZIP", "a.tar.gz", "a.TGZ", "a.tar.xz", "a.7z", "a.rar", "a.txt", "a.gz")],
                         ["zip", "tar", "tar", "tar", "7z", None, None, None])
        self.assertEqual([ar.stem_of(n) for n in ("photos.zip", "src.tar.gz", "x.7z", ".zip")], ["photos", "src", "x", ".zip"])

    def test_clean_name(self):
        for bad in ("/etc/passwd", "../x", "a/../../b", "a/..", "C:\\win\\x", "c:/x", "", ".", "a\x00b", "..\\x"):
            self.assertIsNone(ar.clean_name(bad), bad)
        self.assertEqual(ar.clean_name("a//b/./c/"), "a/b/c")
        self.assertEqual(ar.clean_name("a\\b"), "a/b")
        self.assertEqual(ar.clean_name("..hidden/x"), "..hidden/x")


class SafeTargetTests(Tmp):
    def test_inside_and_outside(self):
        self.out.mkdir()
        self.assertEqual(ar.safe_target(self.out, "a/b.txt"), self.out / "a" / "b.txt")
        for bad in ("../x", "/abs", "a/../../x"):
            with self.assertRaises(ArchiveError):
                ar.safe_target(self.out, bad)

    def test_never_through_a_link(self):
        self.out.mkdir()
        (self.r / "outside").mkdir()
        os.symlink(self.r / "outside", self.out / "link")
        with self.assertRaises(ArchiveError):
            ar.safe_target(self.out, "link/evil.txt")
        os.symlink(self.r / "elsewhere.txt", self.out / "f")
        with self.assertRaises(ArchiveError):
            ar.safe_target(self.out, "f")


class ZipTests(Tmp):
    def test_listing_and_implied_folders(self):
        a = Archive(self.zip())
        self.assertEqual(sorted(m.name for m in a.listdir("")), ["docs", "readme.txt"])         # "docs" has no entry of its own
        self.assertEqual(sorted(m.name for m in a.listdir("docs")), ["docs/a.txt", "docs/deep"])
        self.assertEqual([m.name for m in a.listdir("docs/deep")], ["docs/deep/b.txt"])
        self.assertIsNone(a.listdir("nope"))
        self.assertTrue(next(m for m in a.listdir("") if m.name == "docs").is_dir)
        self.assertEqual(a.read("docs/a.txt"), b"A" * 100)

    def test_extract_everything_with_dates(self):
        p = self.r / "d.zip"
        info = zipfile.ZipInfo("old.txt", (2020, 5, 6, 7, 8, 10))
        with zipfile.ZipFile(p, "w") as z:
            z.writestr(info, "content")
            z.writestr("sub/x.txt", "y")
        res = Archive(p).extract(self.out)
        self.assertTrue(res.ok)
        self.assertEqual((self.out / "old.txt").read_text(), "content")
        self.assertEqual(__import__("time").localtime((self.out / "old.txt").stat().st_mtime)[:3], (2020, 5, 6))
        self.assertEqual(self.leftovers(), [])

    def test_extract_part_of_it(self):
        a = Archive(self.zip())
        res = a.extract(self.out, ["docs/deep"])
        self.assertTrue(res.ok)
        self.assertEqual(sorted(str(p.relative_to(self.out)) for p in self.out.rglob("*") if p.is_file()), ["docs/deep/b.txt"])

    def test_extract_from_inside_a_folder_strips_it(self):
        res = Archive(self.zip()).extract(self.out, ["docs"], strip="docs")
        self.assertTrue(res.ok)
        self.assertTrue((self.out / "a.txt").exists() and (self.out / "deep" / "b.txt").exists())

    def test_unsafe_names_are_left_out_and_counted_and_nothing_escapes(self):
        p = self.zip("evil.zip", {"../escaped.txt": b"x", "/abs.txt": b"x", "a/../../up.txt": b"x", "C:\\w.txt": b"x", "fine.txt": b"ok"})
        a = Archive(p)
        self.assertEqual((a.refused, [m.name for m in a.members]), (4, ["fine.txt"]))
        self.assertTrue(a.extract(self.out).ok)
        self.assertEqual(sorted(os.listdir(self.r)), ["evil.zip", "out"])                   # nothing next to it, nothing above it
        self.assertEqual(os.listdir(self.out), ["fine.txt"])

    def test_symlinks_and_special_members_are_skipped(self):
        link = zipfile.ZipInfo("link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        dev = zipfile.ZipInfo("dev")
        dev.external_attr = (stat.S_IFCHR | 0o666) << 16
        p = self.zip("l.zip", {"link": link, "dev": dev, "real.txt": b"r"})
        res = Archive(p).extract(self.out)
        self.assertEqual(sorted(os.listdir(self.out)), ["real.txt"])
        self.assertEqual(len(res.skipped), 2)

    def test_encrypted_is_reported_not_guessed(self):
        path = self.zip("e.zip", {"secret.txt": b"not really encrypted"})
        data = bytearray(path.read_bytes())
        for sig, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):                  # set the "encrypted" bit in every header
            i = data.find(sig)
            while i != -1:
                data[i + offset] |= 1
                i = data.find(sig, i + 1)
        path.write_bytes(bytes(data))
        a = Archive(path)
        self.assertTrue(a.encrypted)
        with self.assertRaises(ArchiveError) as cm:
            a.extract(self.out)
        self.assertEqual(cm.exception.reason, "encrypted")
        with self.assertRaises(ArchiveError):
            a.read("secret.txt")
        self.assertFalse(self.out.exists())

    def test_corrupt_files(self):
        (self.r / "bad.zip").write_bytes(b"this is not a zip")
        with self.assertRaises(ArchiveError) as cm:
            Archive(self.r / "bad.zip")
        self.assertEqual(cm.exception.reason, "corrupt")
        with self.assertRaises(ArchiveError):
            Archive(self.r / "none.zip")
        with self.assertRaises(ArchiveError):
            Archive(self.r / "x.rar")


class LimitTests(Tmp):
    def test_too_many_members(self):
        a = Archive(self.zip("m.zip", {f"f{i}": b"x" for i in range(20)}))
        with self.assertRaises(ArchiveError) as cm:
            a.extract(self.out, limits=Limits(max_members=10))
        self.assertEqual(cm.exception.reason, "too_many")

    def test_too_big(self):
        a = Archive(self.zip("b.zip", {"big": b"0" * 5000}))
        with self.assertRaises(ArchiveError) as cm:
            a.extract(self.out, limits=Limits(max_total=1000))
        self.assertEqual(cm.exception.reason, "too_big")
        self.assertFalse(self.out.exists())

    def test_a_zip_bomb_is_refused_before_anything_is_written(self):
        a = Archive(self.zip("bomb.zip", {"zeros": b"\0" * 5_000_000}))
        with self.assertRaises(ArchiveError) as cm:
            a.extract(self.out, limits=Limits(ratio_from=1_000_000, max_ratio=100))
        self.assertEqual(cm.exception.reason, "too_dense")
        self.assertEqual(os.listdir(self.r), ["bomb.zip"])

    def test_a_header_that_lies_about_the_size_cannot_fill_the_disk(self):
        a = Archive(self.zip("lie.zip", {"liar": b"x" * 100_000}))
        a.members[0] = dataclasses.replace(a.members[0], size=10)
        with self.assertRaises(ArchiveError):
            a.extract(self.out)
        self.assertEqual(os.listdir(self.r), ["lie.zip"])                                   # the partial folder is gone too

    def test_not_enough_room(self):
        a = Archive(self.zip("s.zip", {"f": b"x" * 5000}))
        with mock.patch("shutil.disk_usage", return_value=shutil._ntuple_diskusage(100, 99, 1)):
            with self.assertRaises(ArchiveError) as cm:
                a.extract(self.out)
        self.assertEqual(cm.exception.reason, "no_space")

    def test_cancel_leaves_nothing(self):
        flag = threading.Event()
        flag.set()
        res = Archive(self.zip()).extract(self.out, cancel=flag)
        self.assertTrue(res.cancelled)
        self.assertEqual(sorted(os.listdir(self.r)), ["a.zip"])

    def test_progress(self):
        seen = []
        Archive(self.zip()).extract(self.out, progress=seen.append)
        self.assertEqual(seen[-1].done_files, seen[-1].total_files)


class TarTests(Tmp):
    def test_listing_and_extract(self):
        a = Archive(self.tar())
        self.assertEqual(sorted(m.name for m in a.listdir("")), ["d", "top.txt"])
        self.assertEqual(a.read("d/inner.txt"), b"inner")
        self.assertTrue(a.extract(self.out).ok)
        self.assertEqual((self.out / "d" / "inner.txt").read_text(), "inner")
        self.assertEqual(int((self.out / "top.txt").stat().st_mtime), 1_700_000_000)

    def test_links_devices_and_traversal(self):
        def build(t):
            self._default_tar(t)
            for name, typ, link in (("sym", tarfile.SYMTYPE, "/etc/passwd"), ("hard", tarfile.LNKTYPE, "top.txt"), ("dev", tarfile.CHRTYPE, ""),
                                    ("fifo", tarfile.FIFOTYPE, "")):
                i = tarfile.TarInfo(name)
                i.type, i.linkname = typ, link
                t.addfile(i)
            for name in ("../../escape.txt", "/abs.txt"):
                i = tarfile.TarInfo(name)
                i.size = 1
                t.addfile(i, io.BytesIO(b"x"))
        a = Archive(self.tar("t.tgz", build))
        self.assertEqual(a.refused, 2)
        res = a.extract(self.out)
        self.assertEqual(sorted(os.listdir(self.out)), ["d", "top.txt"])
        self.assertEqual(len(res.skipped), 4)
        self.assertFalse((self.r.parent / "escape.txt").exists())

    def test_other_compressions_and_a_bad_file(self):
        for mode, name in (("w:bz2", "a.tar.bz2"), ("w:xz", "a.tar.xz"), ("w", "a.tar")):
            with tarfile.open(self.r / name, mode) as t:
                self._default_tar(t)
            with Archive(self.r / name) as a:
                self.assertEqual(len(a.members), 2, name)
        (self.r / "bad.tar.gz").write_bytes(b"garbage")
        with self.assertRaises(ArchiveError):
            Archive(self.r / "bad.tar.gz")


@unittest.skipUnless(shutil.which("7z"), "7z is not installed")
class SevenZipTests(Tmp):
    def make(self, *extra, name="x.7z"):
        src = self.r / "src"
        (src / "sub").mkdir(parents=True, exist_ok=True)
        (src / "a.txt").write_text("alpha")
        (src / "sub" / "b.txt").write_text("beta")
        out = self.r / name
        subprocess.run(["7z", "a", "-bd", *extra, str(out), "a.txt", "sub"], cwd=src, capture_output=True, stdin=subprocess.DEVNULL, check=True)
        return out

    def test_listing_reading_and_extracting(self):
        a = Archive(self.make())
        self.assertEqual(sorted(m.name for m in a.listdir("")), ["a.txt", "sub"])
        self.assertEqual(a.read("sub/b.txt"), b"beta")
        self.assertTrue(a.extract(self.out).ok)
        self.assertEqual((self.out / "sub" / "b.txt").read_text(), "beta")
        self.assertEqual(self.leftovers(), [])

    def test_encrypted_contents_and_encrypted_headers_are_reported(self):
        a = Archive(self.make("-pSECRET"))
        self.assertTrue(a.encrypted)
        with self.assertRaises(ArchiveError) as cm:
            a.extract(self.out)
        self.assertEqual(cm.exception.reason, "encrypted")
        sealed = self.make("-pSECRET", "-mhe=on", name="sealed.7z")
        with self.assertRaises(ArchiveError) as cm:
            Archive(sealed)
        self.assertIn(cm.exception.reason, ("encrypted", "corrupt"))

    def test_links_in_the_result_are_removed(self):
        res = ar.OpResult()
        d = self.r / "tree"
        d.mkdir()
        (d / "f").write_text("x")
        os.symlink("/etc/passwd", d / "l")
        self.assertEqual(ar._sanitize_tree(d, res), 1)
        self.assertEqual(os.listdir(d), ["f"])
        self.assertEqual(len(res.skipped), 1)

    def test_broken_file(self):
        (self.r / "bad.7z").write_bytes(b"not a 7z")
        with self.assertRaises(ArchiveError):
            Archive(self.r / "bad.7z")


class DefaultDirTests(Tmp):
    def test_next_to_the_archive_and_never_over_something(self):
        z = self.r / "photos.zip"
        self.assertEqual(ar.default_extract_dir(z).name, "photos")
        (self.r / "photos").mkdir()
        self.assertEqual(ar.default_extract_dir(z).name, "photos (1)")


if __name__ == "__main__":
    unittest.main()
