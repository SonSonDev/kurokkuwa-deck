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
from zettai_explorer.archive_write import default_zip_name, make_zip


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
        self.assertEqual([n for n in os.listdir(self.r) if "zettai-part" in n], [])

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
