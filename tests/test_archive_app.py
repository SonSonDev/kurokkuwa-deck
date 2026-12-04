import os
import sys
import tarfile
import time
import unittest
import zipfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image

from test_layouts import LayoutCase
from kurokkuwa_media.image_viewer import ImageViewerLayer
from kurokkuwa_explorer.text_viewer import TextViewerLayer


class ArchiveCase(LayoutCase):
    def setUp(self):
        super().setUp()
        with zipfile.ZipFile(self.home / "pack.zip", "w") as z:
            z.writestr("readme.txt", "hello from the archive\nsecond line")
            z.writestr("docs/guide.md", "# Guide\n\ntext")
            z.writestr("docs/deep/pic.png", self.png_bytes())
            z.writestr("../evil.txt", "x")
        self.app.browser.reload()

    @staticmethod
    def png_bytes():
        import io
        buf = io.BytesIO()
        Image.new("RGB", (30, 20), (9, 99, 9)).save(buf, "PNG")
        return buf.getvalue()

    def wait_job(self):
        end = time.monotonic() + 8
        while self.app.files.busy and time.monotonic() < end:
            self.app.files.tick()
            time.sleep(0.005)
        self.app.draw()

    def enter_archive(self):
        self.app.browser.focus_name("pack.zip")
        self.press("enter")
        self.wait_job()
        return self.app.browser

    def names(self):
        return [e.name for e in self.app.browser.entries]


class BrowseTests(ArchiveCase):
    def test_enter_opens_the_archive_as_a_folder_and_says_what_was_left_out(self):
        b = self.enter_archive()
        self.assertIsNotNone(b.site)
        self.assertEqual(self.names(), ["docs", "readme.txt"])
        self.assertEqual(b.crumbs_inside(), ("pack.zip",))
        self.assertIn("unsafe name", self.app._toast)

    def test_navigating_in_and_out(self):
        b = self.enter_archive()
        b.focus_name("docs")
        self.press("enter")
        self.assertEqual((self.names(), b.crumbs_inside()), (["deep", "guide.md"], ("pack.zip", "docs")))
        self.press("right") if False else None
        b.focus_name("deep")
        self.press("right")
        self.assertEqual(self.names(), ["pic.png"])
        self.press("backspace")
        self.assertEqual((b.site.inner, b.current.name), ("docs", "deep"))
        self.press("left")                                          # up to the top of the archive
        self.press("left")
        self.assertIsNone(b.site)                                   # out of the archive, onto the file
        self.assertEqual((b.path, b.current.name), (str(self.home), "pack.zip"))

    def test_escape_also_goes_up_and_out(self):
        b = self.enter_archive()
        self.press("escape")
        self.assertIsNone(b.site)

    def test_columns_layouts_and_every_view_draw_inside_an_archive(self):
        self.enter_archive()
        for layout in ("single", "preview", "columns", "dual"):
            self.layout(layout)
            self.press("v", "v")
            self.settle_preview()
            self.app.draw()

    def test_the_preview_shows_what_is_known(self):
        self.enter_archive()
        self.layout("preview")
        self.app.browser.focus_name("readme.txt")
        view = self.app._preview_view(self.app.geometry())
        self.assertEqual((view.kind, view.title), ("info", "readme.txt"))
        self.assertIn("Inside an archive", view.note)

    def test_sorting_and_filtering_work_inside(self):
        b = self.enter_archive()
        b.set_filter("read")
        self.assertEqual(self.names(), ["readme.txt"])
        b.set_filter("")
        b.set_sort(reverse=True)
        self.assertEqual(self.names()[0], "docs")                   # folders still first

    def test_the_setting_can_hand_archives_to_another_program(self):
        started = []
        self.app.nav.spawn = started.append
        self.app.settings_store.set("explorer.archives", "system")
        self.app.browser.focus_name("pack.zip")
        self.press("enter")
        self.assertIsNone(self.app.browser.site)
        self.assertEqual(started[0][0], "xdg-open")

    def test_a_damaged_archive_says_why(self):
        (self.home / "bad.zip").write_bytes(b"not a zip at all")
        self.app.browser.reload()
        self.app.browser.focus_name("bad.zip")
        self.press("enter")
        self.wait_job()
        self.assertIsNone(self.app.browser.site)
        self.assertIn("damaged", self.app._toast)


class OpenFromInsideTests(ArchiveCase):
    def test_a_text_file_opens_in_the_reader_from_a_temporary_copy(self):
        b = self.enter_archive()
        b.focus_name("readme.txt")
        self.press("enter")
        self.wait_job()
        v = self.app.layers[-1]
        self.assertIsInstance(v, TextViewerLayer)
        self.assertIn(str(self.app.cache_dir / "archive-open"), str(v.path))
        self.assertEqual(v.file.lines[0], "hello from the archive")
        self.press("escape")
        self.assertIsNotNone(b.site)                                # still inside the archive afterwards

    def test_a_picture_opens_in_the_viewer(self):
        b = self.enter_archive()
        b.focus_name("docs")
        self.press("enter")
        b.focus_name("deep")
        self.press("enter")
        self.press("enter")
        self.wait_job()
        v = self.app.layers[-1]
        self.assertIsInstance(v, ImageViewerLayer)
        self.addCleanup(v.loader.stop)
        self.assertEqual(v.source.count, 1)

    def test_old_temporary_copies_are_cleaned(self):
        old = self.app.cache_dir / "archive-open" / "stale"
        old.mkdir(parents=True)
        (old / "x").write_text("x")
        os.utime(old, (1000, 1000))
        b = self.enter_archive()
        b.focus_name("readme.txt")
        self.press("enter")
        self.wait_job()
        self.assertFalse(old.exists())


class ReadOnlyTests(ArchiveCase):
    def test_changing_things_inside_is_refused(self):
        b = self.enter_archive()
        b.focus_name("readme.txt")
        for chord in ("f2", "delete", "ctrl+c", "ctrl+x", "ctrl+v", "ctrl+shift+n", "shift+delete", "ctrl+shift+z"):
            self.press(chord)
            self.assertIn("read-only", self.app._toast, chord)
            self.app._toast = ""
        self.assertEqual(self.app.layers, [])
        self.assertTrue((self.home / "pack.zip").exists())


class ExtractTests(ArchiveCase):
    def test_extract_an_archive_file_next_to_itself(self):
        self.app.browser.focus_name("pack.zip")
        self.press("ctrl+e")
        self.wait_job()
        out = self.home / "pack"
        self.assertEqual((out / "readme.txt").read_text(), "hello from the archive\nsecond line")
        self.assertTrue((out / "docs" / "deep" / "pic.png").exists())
        self.assertFalse((self.home.parent / "evil.txt").exists())
        self.assertIn("Extracted to “pack”", self.app._toast)
        self.assertEqual(self.app.browser.current.name, "pack")
        self.app.browser.focus_name("pack.zip")
        self.press("ctrl+e")                                         # again: a new folder, never over the first
        self.wait_job()
        self.assertTrue((self.home / "pack (1)" / "readme.txt").exists())

    def test_extract_a_selection_from_inside(self):
        b = self.enter_archive()
        b.focus_name("docs")
        self.press("enter")
        b.focus_name("guide.md")
        self.press("ctrl+e")
        self.wait_job()
        self.assertEqual(sorted(os.listdir(self.home / "pack")), ["guide.md"])         # the folder we were in is the root of the result

    def test_extract_a_folder_from_inside(self):
        b = self.enter_archive()
        b.focus_name("docs")
        self.press("ctrl+e")
        self.wait_job()
        self.assertTrue((self.home / "pack" / "docs" / "deep" / "pic.png").exists())

    def test_nothing_to_extract(self):
        self.app.browser.focus_name("alpha")
        self.press("ctrl+e")
        self.assertIn("Select an archive", self.app._toast)

    def test_a_protected_or_too_big_archive_is_reported_and_nothing_is_left(self):
        with zipfile.ZipFile(self.home / "big.zip", "w") as z:
            z.writestr("zeros", b"0" * 5000)
        self.app.settings_store.set("explorer.archive_limit", 2)
        self.app.arch.limits = lambda: __import__("kurokkuwa_explorer.archives", fromlist=["Limits"]).Limits(max_total=1000)
        self.app.browser.reload()
        self.app.browser.focus_name("big.zip")
        self.press("ctrl+e")
        self.wait_job()
        self.assertIn("more than the limit", self.app._toast)
        self.assertFalse((self.home / "big").exists())
        self.assertEqual([n for n in os.listdir(self.home) if "kurokkuwa-part" in n], [])

    def test_several_archives_at_once_and_tar(self):
        with tarfile.open(self.home / "t.tar.gz", "w:gz") as t:
            info = tarfile.TarInfo("inner.txt")
            info.size = 3
            import io
            t.addfile(info, io.BytesIO(b"abc"))
        self.app.browser.reload()
        self.app.browser.select_paths([str(self.home / "pack.zip"), str(self.home / "t.tar.gz")])
        self.press("ctrl+e")
        self.wait_job()
        self.assertTrue((self.home / "pack" / "readme.txt").exists())
        self.assertEqual((self.home / "t" / "inner.txt").read_text(), "abc")


if __name__ == "__main__":
    unittest.main()
