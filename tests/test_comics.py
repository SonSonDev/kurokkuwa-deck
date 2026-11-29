import json
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image

from zettai_explorer import comics as c


def png(color=(200, 30, 30), size=(60, 90)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


class Tmp(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.addCleanup(self._t.cleanup)

    def cbz(self, name="book.cbz", pages=("p1.png", "p2.png", "p10.png"), extra=()) -> Path:
        path = self.r / name
        with zipfile.ZipFile(path, "w") as z:
            for n in pages:
                z.writestr(n, png())
            for n, data in extra:
                z.writestr(n, data)
        return path


class PageNamesTests(unittest.TestCase):
    def test_reading_order_is_numeric_and_junk_is_skipped(self):
        names = ["ch/10.jpg", "ch/2.jpg", "ch/1.jpg", "__MACOSX/ch/1.jpg", "ch/.hidden.jpg", "ComicInfo.xml", "ch/", "ch/notes.txt"]
        self.assertEqual(c.page_names(names), ["ch/1.jpg", "ch/2.jpg", "ch/10.jpg"])

    def test_extensions(self):
        self.assertTrue(c.is_comic("X.CBZ") and c.is_comic("a.cbr") and c.is_comic("a.cb7"))
        self.assertFalse(c.is_comic("a.zip"))

    def test_comic_info_reads_facts_without_xml_parsing(self):
        xml = "<ComicInfo><Series>Tom &amp; Jerry</Series><Number>3</Number><Title></Title></ComicInfo>"
        self.assertEqual(c.comic_info(xml), (("Series", "Tom & Jerry"), ("Number", "3")))


class CbzSourceTests(Tmp):
    def test_pages_in_order_and_loading(self):
        src = c.CbzSource(self.cbz())
        self.assertEqual((src.count, src.name(0)), (3, "book"))
        page = src.load(2, 4096)
        self.assertEqual((page.error, page.size), ("", (60, 90)))
        self.assertEqual(page.info[0], ("Page", "3 / 3"))
        self.assertNotEqual(src.key(0), src.key(1))

    def test_comic_info_is_shown_with_the_page(self):
        src = c.CbzSource(self.cbz(extra=[("ComicInfo.xml", "<ComicInfo><Series>Zed</Series></ComicInfo>")]))
        self.assertIn(("Series", "Zed"), src.load(0, 4096).info)

    def test_broken_or_empty_archives_have_no_pages(self):
        (self.r / "bad.cbz").write_bytes(b"not an archive")
        def missing(cmd): raise FileNotFoundError("7z")
        self.assertEqual(c.CbzSource(self.r / "bad.cbz", run=missing).count, 0)
        self.assertEqual(c.CbzSource(self.cbz("e.cbz", pages=())).count, 0)
        self.assertEqual(c.CbzSource(self.r / "absent.cbz").count, 0)

    def test_a_page_that_is_not_a_picture_is_an_error_page(self):
        src = c.CbzSource(self.cbz("x.cbz", pages=(), extra=[("1.png", b"garbage")]))
        self.assertNotEqual(src.load(0, 100).error, "")

    def test_a_huge_page_is_refused(self):
        src = c.CbzSource(self.cbz())
        old, c.MAX_PAGE_BYTES = c.MAX_PAGE_BYTES, 10
        try:
            self.assertIn("too large", src.load(0, 100).error)
        finally:
            c.MAX_PAGE_BYTES = old

    def test_rar_and_7z_go_through_7z(self):
        listing = b"Path = book.cbr\nType = Rar\n\nPath = 2.png\nFolder = -\n\nPath = 1.png\nFolder = -\n\nPath = sub\nFolder = +\n"
        calls = []

        def run(cmd):
            calls.append(cmd)
            class R: pass
            r = R()
            r.stdout = listing if cmd[1] == "l" else png()
            return r
        (self.r / "book.cbr").write_bytes(b"Rar!")
        src = c.CbzSource(self.r / "book.cbr", run=run)
        self.assertEqual(src.pages, ["1.png", "2.png"])
        self.assertEqual(src.load(0, 4096).error, "")
        self.assertEqual(calls[-1][:5], ["7z", "e", "-so", "-spd", str(self.r / "book.cbr")])
        self.assertEqual(calls[-1][-1], "1.png")


class PreviewTests(Tmp):
    def test_the_first_page_is_the_preview(self):
        from zettai_explorer.preview import PreviewLimits, build_preview
        path = self.cbz(extra=[("ComicInfo.xml", "<ComicInfo><Series>Zed</Series></ComicInfo>")])
        data = build_preview(path, PreviewLimits())
        self.assertEqual(data.kind, "image")
        self.assertEqual(data.image[:2], (60, 90))
        facts = dict(data.info)
        self.assertEqual((facts["Pages"], facts["Series"]), ("3", "Zed"))

    def test_unreadable_book_and_previews_turned_off(self):
        from zettai_explorer.preview import PreviewLimits, build_preview
        (self.r / "bad.cbz").write_bytes(b"nope")
        self.assertEqual(build_preview(self.r / "bad.cbz", PreviewLimits()).kind, "info")
        self.assertEqual(build_preview(self.cbz(), PreviewLimits(images=False)).kind, "info")


class ProgressTests(Tmp):
    def test_resume_and_restart_rules(self):
        now = [1000.0]
        prog = c.ReadingProgress(self.r / "p.json", clock=lambda: now[0])
        self.assertEqual(prog.page_for("/b.cbz", 10), 0)
        prog.record("/b.cbz", 4, 10)
        self.assertEqual(prog.page_for("/b.cbz", 10), 4)
        self.assertEqual(prog.page_for("/b.cbz", 12), 0)          # the book changed
        prog.record("/b.cbz", 9, 10)
        self.assertEqual(prog.page_for("/b.cbz", 10), 0)          # finished: starts again

    def test_writes_are_spaced_and_survive_a_restart(self):
        now = [1000.0]
        prog = c.ReadingProgress(self.r / "p.json", clock=lambda: now[0])
        prog.record("/b", 1, 5)
        self.assertTrue((self.r / "p.json").exists())              # first one is written
        now[0] += 1
        prog.record("/b", 2, 5)
        self.assertEqual(json.loads((self.r / "p.json").read_text())["/b"]["page"], 1)   # too soon
        prog.flush()
        self.assertEqual(c.ReadingProgress(self.r / "p.json").page_for("/b", 5), 2)

    def test_a_damaged_file_is_ignored_and_the_list_is_capped(self):
        (self.r / "p.json").write_text("{oops")
        prog = c.ReadingProgress(self.r / "p.json")
        self.assertEqual(prog.page_for("/x", 3), 0)
        for i in range(c.PROGRESS_KEEP + 20):
            prog.record(f"/b{i}", 1, 5)
        prog.flush()
        self.assertLessEqual(len(json.loads((self.r / "p.json").read_text())), c.PROGRESS_KEEP)


if __name__ == "__main__":
    unittest.main()
