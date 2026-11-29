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


class SpreadTests(Tmp):
    def book(self, n=5, colors=None):
        path = self.r / "s.cbz"
        with zipfile.ZipFile(path, "w") as z:
            for i in range(n):
                z.writestr(f"{i + 1:02d}.png", png(color=(colors or [(255, 0, 0), (0, 255, 0), (0, 0, 255), (9, 9, 9), (99, 99, 99)])[i % 5],
                                                    size=(40, 60 + (20 if i == 2 else 0))))
        return c.CbzSource(path)

    def test_pairing_with_and_without_a_cover(self):
        b = self.book(5)
        self.assertEqual(c.SpreadSource(b, cover_alone=True).spreads, [(0,), (1, 2), (3, 4)])
        self.assertEqual(c.SpreadSource(b, cover_alone=False).spreads, [(0, 1), (2, 3), (4,)])
        sp = c.SpreadSource(b, True)
        self.assertEqual((sp.count, sp.index_of_page(4), sp.index_of_page(0), sp.pages_of(1)), (3, 2, 0, (1, 2)))
        self.assertEqual(c.SpreadSource(self.book(0)).count, 0)

    def test_a_spread_is_the_two_pages_side_by_side_and_rtl_swaps_them(self):
        b = self.book(5)
        ltr = c.SpreadSource(b, True, rtl=False).load(2, 4096)         # pages 4 and 5: 40x60 each
        self.assertEqual((ltr.error, ltr.size), ("", (80, 60)))
        self.assertEqual(ltr.info[0], ("Page", "4–5 / 5"))
        left = lambda l: l.frames[0][:3]                                # first pixel of the first row
        rtl = c.SpreadSource(b, True, rtl=True).load(2, 4096)
        self.assertEqual(left(ltr), bytes((9, 9, 9)))
        self.assertEqual(left(rtl), bytes((99, 99, 99)))

    def test_pages_of_different_heights_are_matched(self):
        out = c.SpreadSource(self.book(5), True).load(1, 4096)          # pages 2 and 3: 60 and 80 high
        self.assertEqual(out.size[1], 80)

    def test_a_broken_page_makes_an_error_spread_and_keys_differ_by_option(self):
        b = c.CbzSource(self.cbz("x.cbz", pages=(), extra=[("1.png", png()), ("2.png", b"junk")]))
        self.assertNotEqual(c.SpreadSource(b, False).load(0, 100).error, "")
        k = lambda *a: c.SpreadSource(self.book(5), *a).key(1)
        self.assertEqual(len({k(True, False), k(False, False), k(True, True)}), 3)


class LayerTests(Tmp):
    SETTINGS = {"viewer.comic_layout": "single", "viewer.comic_direction": "ltr", "viewer.comic_cover": True,
                "viewer.comic_resume": True, "viewer.preload": 1, "viewer.smooth": False, "viewer.ball": "auto",
                "viewer.zoom": "fit", "viewer.enlarge": True, "viewer.comic_step": 20, "viewer.comic_step_base": "window", "viewer.comic_screen": 90}

    def layer(self, saved=None, **over):
        from zettai_explorer.comic_viewer import ComicViewerLayer
        values = {**self.SETTINGS, **over}
        self.saved = {}
        prog = c.ReadingProgress(self.r / "p.json")
        self.progress = prog
        layer = ComicViewerLayer(c.CbzSource(self.cbz(pages=[f"{i:02d}.png" for i in range(1, 9)])), values.get, prog,
                                 lambda k, v: self.saved.update({k: v}))
        self.addCleanup(layer.loader.stop)
        return layer

    def test_layouts_cycle_and_keep_the_page(self):
        L = self.layer()
        L.index = 4
        seen = []
        for _ in range(4):
            L.handle("comic.layout")
            seen.append((L.layout, L.strip.page if L.in_strip else L._current_page()))
        self.assertEqual([s[0] for s in seen], ["double", "scroll", "strip", "single"])
        self.assertEqual([page for _, page in seen], [3, 3, 3, 3])      # page 5 sits in the pair (4, 5): the pair is kept after
        self.assertEqual(self.saved["viewer.comic_layout"], "single")

    def test_double_page_goes_by_spreads_and_remembers_its_first_page(self):
        L = self.layer(**{"viewer.comic_layout": "double"})
        self.assertEqual((L.source.count, L._count_text()), (5, "1 / 8"))
        L.go(1)
        L.go(1)
        self.assertEqual((L.index, L._count_text()), (2, "4–5 / 8"))
        L.close()
        self.assertEqual(c.ReadingProgress(self.r / "p.json").page_for(str(self.r / "book.cbz"), 8), 3)

    def test_direction_key_flips_arrows_and_is_saved(self):
        L = self.layer()
        self.assertFalse(L._flip_x())
        L.handle("comic.direction")
        self.assertTrue(L._flip_x())
        self.assertEqual(self.saved["viewer.comic_direction"], "rtl")

    def test_pairing_key_only_works_in_two_page_layout(self):
        L = self.layer()
        L.handle("comic.pairing")
        self.assertNotIn("viewer.comic_cover", self.saved)
        L = self.layer(**{"viewer.comic_layout": "double"})
        L.handle("comic.pairing")
        self.assertEqual((self.saved["viewer.comic_cover"], L.source.spreads[0]), (False, (0, 1)))

    def test_scroll_steps_follow_the_settings(self):
        L = self.layer(**{"viewer.comic_layout": "scroll", "viewer.comic_step": 50, "viewer.comic_screen": 100})
        L.viewport.size = (1000, 600)
        L.handle("viewer.pan_down")
        self.assertEqual(L.strip.position(1000, 600), 300)             # half of the 600 px window
        L.handle("viewer.next")
        self.assertEqual(L.strip.position(1000, 600), 900)             # a whole window more

    def test_steps_can_be_a_share_of_the_page(self):
        L = self.layer(**{"viewer.comic_layout": "scroll", "viewer.comic_step": 25, "viewer.comic_screen": 100,
                          "viewer.comic_step_base": "page"})
        L.viewport.size = (1000, 600)
        for i in range(8):
            L.strip.set_size(i, 100, 200)                              # a page is 2000 px long at this width
        L.handle("viewer.pan_down")
        self.assertEqual(L.strip.position(1000, 600), 500)             # a quarter of a page, not of the window
        L.handle("viewer.next")
        self.assertEqual(L.strip.position(1000, 600), 2500)            # a whole page more

    def test_horizontal_arrows_move_by_the_first_page_shown(self):
        L = self.layer(**{"viewer.comic_layout": "strip", "viewer.comic_step": 100, "viewer.comic_step_base": "first"})
        L.viewport.size = (1000, 600)
        for i, ratio in enumerate((2, 1, 2, 1, 1, 1, 1, 1)):
            L.strip.set_size(i, 100, 100 * ratio)                      # at a height of 600: widths 300, 600, 300, 600…
        L.handle("viewer.pan_right")
        self.assertEqual(L.strip.position(1000, 600), 300)             # the width of page 1
        L.handle("viewer.pan_right")
        self.assertEqual(L.strip.position(1000, 600), 900)             # then of page 2 (now the first one shown)
        L.handle("viewer.pan_left")
        self.assertEqual(L.strip.position(1000, 600), 600)             # back by the width of the page that starts the view

    def test_a_sliver_of_the_previous_page_is_not_the_first_page_shown(self):
        L = self.layer(**{"viewer.comic_layout": "strip", "viewer.comic_step": 100, "viewer.comic_step_base": "first"})
        L.viewport.size = (1000, 600)
        for i in range(8):
            L.strip.set_size(i, 100, 200 if i == 0 else 100)           # page 0 is 300 wide, the others 600
        L.strip.scroll(299, 1000, 600)                                  # 1 px of page 0 still shows
        L.handle("viewer.pan_right")
        self.assertEqual(L.strip.position(1000, 600), 299 + 600)       # by the width of page 1, the one really on screen

    def test_strip_keys_scroll_and_the_place_is_remembered(self):
        L = self.layer(**{"viewer.comic_layout": "scroll"})
        self.assertTrue(L.in_strip)
        L.viewport.size = (1000, 600)
        for i in range(8):
            L.strip.set_size(i, 100, 200)
        L.handle("viewer.next")
        self.assertGreater(L.strip.position(1000, 600), 0)
        L.handle("viewer.pan_down")
        L.strip.go_to(5)
        L.close()
        self.assertEqual(c.ReadingProgress(self.r / "p.json").page_for(str(self.r / "book.cbz"), 8), 5)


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
