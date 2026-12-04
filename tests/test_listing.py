import os
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media.filekinds import kind_of
from kurokkuwa_core.sorting import natural_key
from kurokkuwa_explorer.listing import Listing, ListingError, SortKey, SortSpec, list_dir


class KindTests(unittest.TestCase):
    def test_kinds(self):
        cases = {"a.JPG": "image", "x.mkv": "video", "s.flac": "audio", "d.pdf": "pdf", "b.tar.gz": "archive",
                 "z.7z": "archive", "r.md": "markdown", "p.html": "html", "n.txt": "text", "noext": "other",
                 ".bashrc": "other", "weird.zzz": "other", ".jpg": "other", "trail.": "other",
                 "a.b.JPG": "image", "x.tar.xz": "archive"}
        for name, kind in cases.items():
            self.assertEqual(kind_of(name), kind, name)


class ListingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def touch(self, name, size=0, mtime=None):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * size)
        if mtime:
            os.utime(p, (mtime, mtime))

    def names(self, **kw):
        res = list_dir(str(self.root), **kw)
        self.assertIsInstance(res, Listing)
        return [e.name for e in res.entries]

    def test_natural_order_and_dirs_first(self):
        for n in ("img10.png", "img2.png", "B.txt", "a.txt"):
            self.touch(n)
        (self.root / "zdir").mkdir()
        self.assertEqual(self.names(), ["zdir", "a.txt", "B.txt", "img2.png", "img10.png"])

    def test_hidden_files(self):
        self.touch(".secret")
        self.touch("shown")
        self.assertEqual(self.names(), ["shown"])
        self.assertEqual(self.names(show_hidden=True), [".secret", "shown"])

    def test_sort_by_size_reverse_keeps_dirs_first(self):
        self.touch("small", 1)
        self.touch("big", 100)
        (self.root / "d").mkdir()
        spec = SortSpec(SortKey.SIZE, reverse=True)
        self.assertEqual(self.names(sort=spec), ["d", "big", "small"])
        self.assertEqual(self.names(sort=SortSpec(SortKey.SIZE, reverse=True, dirs_first=False))[0], "big")

    def test_sort_by_date(self):
        self.touch("old", mtime=1_000_000)
        self.touch("new", mtime=2_000_000)
        self.assertEqual(self.names(sort=SortSpec(SortKey.DATE)), ["old", "new"])

    def test_entry_fields(self):
        self.touch("pic.png", 7)
        (self.root / "d").mkdir()
        entries = {e.name: e for e in list_dir(str(self.root)).entries}
        self.assertEqual((entries["pic.png"].size, entries["pic.png"].kind, entries["pic.png"].is_dir), (7, "image", False))
        self.assertEqual((entries["d"].size, entries["d"].kind, entries["d"].is_dir), (0, "dir", True))

    def test_broken_symlink_is_listed(self):
        os.symlink(self.root / "missing", self.root / "dangling")
        entry = list_dir(str(self.root)).entries[0]
        self.assertEqual((entry.name, entry.is_link, entry.is_dir, entry.size), ("dangling", True, False, 0))

    def test_errors_are_values(self):
        self.assertEqual(list_dir(str(self.root / "nope")).reason, "not_found")
        self.touch("f")
        self.assertEqual(list_dir(str(self.root / "f")).reason, "not_a_directory")
        self.assertIsInstance(list_dir(str(self.root / "nope")), ListingError)

    def test_natural_key(self):
        self.assertLess(natural_key("a2"), natural_key("a10"))
        self.assertEqual(natural_key("A1"), natural_key("a1"))


if __name__ == "__main__":
    unittest.main()
