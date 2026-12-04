import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path

from PIL import Image

from kurokkuwa_media import comics as c
from kurokkuwa_media.index import MediaIndex
from kurokkuwa_media.progress import ProgressStore


def png(color=(200, 30, 30), size=(60, 90)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


class Tmp(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.addCleanup(self._t.cleanup)

    def store(self, clock=None):
        """A progress store on this test's own index file (a second call is like another run of the app)."""
        index = MediaIndex(self.r / "media.db")
        self.addCleanup(index.close)
        return ProgressStore(index, clock) if clock else ProgressStore(index)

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
    SETTINGS = {"comics.layout": "single", "comics.direction": "ltr", "comics.cover": True,
                "comics.resume": True, "pictures.preload": 1, "comics.preload": 1, "pictures.smooth": False, "pictures.ball": "auto",
                "pictures.zoom": "fit", "pictures.enlarge": True, "comics.step": 20, "comics.step_base": "window", "comics.screen": 90}

    def layer(self, saved=None, **over):
        from kurokkuwa_media.comic_viewer import ComicViewerLayer
        values = {**self.SETTINGS, **over}
        self.saved = {}
        prog = c.ReadingProgress(self.store())
        self.progress = prog
        layer = ComicViewerLayer(c.CbzSource(self.cbz(pages=[f"{i:02d}.png" for i in range(1, 9)])), values.get, prog,
                                 lambda k, v: self.saved.update({k: v}))
        self.addCleanup(layer.loader.stop)
        return layer

    def test_the_pages_action_asks_the_app_and_does_nothing_without_one(self):
        L = self.layer()
        L.handle("comic.pages")                                              # no app behind: nothing happens
        asked = []
        L.on_pages = asked.append
        L.handle("comic.pages")
        self.assertEqual(asked, [L])

    def test_after_pages_are_removed_the_reader_shows_the_rewritten_book_from_the_given_page(self):
        from kurokkuwa_media import comic_edit
        L = self.layer()
        L.go_to_page(5)
        res = comic_edit.remove_pages(L.book.path, ["01.png", "02.png", "06.png"])
        self.assertTrue(res.ok)
        L.book_changed(comic_edit.page_after_removal([f"{i:02d}.png" for i in range(1, 9)], res.removed, 5))
        self.assertEqual((L.book.count, L.index), (5, 2))                    # 8 pages - 3; page 06 is gone: back to 05, now the third
        self.assertEqual(self.progress.page_for(L.key, 5), 2)
        L.layout = "scroll"                                                  # the other layouts follow the new book too
        L._rebuild()
        self.assertEqual((L.book.count, L.strip.page), (5, 2))

    def test_the_bars_are_hidden_when_the_comic_opens_if_the_setting_says_so_and_f_brings_them_back(self):
        self.assertTrue(self.layer().bars)                                   # (the test settings leave it off: bars shown as before)
        L = self.layer(**{"comics.fullscreen": True})
        self.assertFalse(L.bars)                                             # the page fills the screen
        L.handle("viewer.fullscreen")
        self.assertTrue(L.bars)                                              # F shows them
        L.handle("viewer.fullscreen")
        self.assertFalse(L.bars)

    def test_changing_the_layout_keeps_the_bars_as_the_reader_left_them(self):
        L = self.layer(**{"comics.fullscreen": True})
        L.handle("comic.layout")
        self.assertFalse(L.bars)
        L.handle("viewer.fullscreen")
        L.handle("comic.layout")
        self.assertTrue(L.bars)

    def test_a_book_read_over_a_network_can_ask_for_parallel_loading_in_every_layout(self):
        from kurokkuwa_media.comic_viewer import ComicViewerLayer

        class Online(ComicViewerLayer):
            loader_workers = 2
        values = {**self.SETTINGS}
        layer = Online(c.CbzSource(self.cbz(pages=[f"{i:02d}.png" for i in range(1, 9)])), values.get, None, None)
        self.addCleanup(layer.loader.stop)
        for _ in range(4):                                                   # one page, two pages, both strips
            self.assertEqual(len(layer.loader._threads), 2)
            layer.handle("comic.layout")
            self.addCleanup(layer.loader.stop)
        self.assertEqual(len(self.layer().loader._threads), 1)               # the default stays one worker

    def test_go_to_page_in_every_layout(self):
        L = self.layer()
        self.assertTrue(L.go_to_page(5))
        self.assertEqual(L._current_page(), 5)
        L.go_to_page(99)                                                     # past the end: the last page
        self.assertEqual(L._current_page(), 7)
        L.go_to_page(-3)                                                     # before the start: the first page
        self.assertEqual(L._current_page(), 0)
        self.assertFalse(L.go_to_page(0))                                    # already there: nothing happens
        L.handle("comic.layout")                                             # two pages, the cover alone: pairs (1, 2) (3, 4) (5, 6)…
        L.go_to_page(6)                                                      # page 7 of the book (zero-based 6) is in the pair (5, 6)
        self.assertEqual(L._current_page(), 5)
        L.handle("comic.layout")                                             # a vertical strip
        L.go_to_page(6)
        self.assertEqual(L.strip.page, 6)

    def test_retry_loads_the_page_again(self):
        L = self.layer()
        L.loader.wait_idle()
        built = L.loader.builds
        L.handle("viewer.retry")
        L.loader.wait_idle()
        self.assertGreater(L.loader.builds, built)                           # it was built a second time
        L.handle("comic.layout")
        L.handle("comic.layout")                                             # in a strip too
        L.loader.wait_idle()
        built = L.loader.builds
        L.handle("viewer.retry")
        L.loader.wait_idle()
        self.assertGreater(L.loader.builds, built)

    def test_layouts_cycle_and_keep_the_page(self):
        L = self.layer()
        L.index = 4
        seen = []
        for _ in range(4):
            L.handle("comic.layout")
            seen.append((L.layout, L.strip.page if L.in_strip else L._current_page()))
        self.assertEqual([s[0] for s in seen], ["double", "scroll", "strip", "single"])
        self.assertEqual([page for _, page in seen], [3, 3, 3, 3])      # page 5 sits in the pair (4, 5): the pair is kept after
        self.assertEqual(self.saved["comics.layout"], "single")

    def test_double_page_goes_by_spreads_and_remembers_its_first_page(self):
        L = self.layer(**{"comics.layout": "double"})
        self.assertEqual((L.source.count, L._count_text()), (5, "1 / 8"))
        L.go(1)
        L.go(1)
        self.assertEqual((L.index, L._count_text()), (2, "4–5 / 8"))
        L.close()
        self.assertEqual(c.ReadingProgress(self.store()).page_for(str(self.r / "book.cbz"), 8), 3)

    def test_direction_key_flips_arrows_and_is_saved(self):
        L = self.layer()
        self.assertFalse(L._flip_x())
        L.handle("comic.direction")
        self.assertTrue(L._flip_x())
        self.assertEqual(self.saved["comics.direction"], "rtl")

    def test_pairing_key_only_works_in_two_page_layout(self):
        L = self.layer()
        L.handle("comic.pairing")
        self.assertNotIn("comics.cover", self.saved)
        L = self.layer(**{"comics.layout": "double"})
        L.handle("comic.pairing")
        self.assertEqual((self.saved["comics.cover"], L.source.spreads[0]), (False, (0, 1)))

    def test_scroll_steps_follow_the_settings(self):
        L = self.layer(**{"comics.layout": "scroll", "comics.step": 50, "comics.screen": 100})
        L.viewport.size = (1000, 600)
        L.handle("viewer.pan_down")
        self.assertEqual(L.strip.position(1000, 600), 300)             # half of the 600 px window
        L.handle("viewer.next")
        self.assertEqual(L.strip.position(1000, 600), 900)             # a whole window more

    def test_steps_can_be_a_share_of_the_page(self):
        L = self.layer(**{"comics.layout": "scroll", "comics.step": 25, "comics.screen": 100,
                          "comics.step_base": "page"})
        L.viewport.size = (1000, 600)
        for i in range(8):
            L.strip.set_size(i, 100, 200)                              # a page is 2000 px long at this width
        L.handle("viewer.pan_down")
        self.assertEqual(L.strip.position(1000, 600), 500)             # a quarter of a page, not of the window
        L.handle("viewer.next")
        self.assertEqual(L.strip.position(1000, 600), 2500)            # a whole page more

    def test_horizontal_arrows_move_by_the_first_page_shown(self):
        L = self.layer(**{"comics.layout": "strip", "comics.step": 100, "comics.step_base": "first"})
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
        L = self.layer(**{"comics.layout": "strip", "comics.step": 100, "comics.step_base": "first"})
        L.viewport.size = (1000, 600)
        for i in range(8):
            L.strip.set_size(i, 100, 200 if i == 0 else 100)           # page 0 is 300 wide, the others 600
        L.strip.scroll(299, 1000, 600)                                  # 1 px of page 0 still shows
        L.handle("viewer.pan_right")
        self.assertEqual(L.strip.position(1000, 600), 299 + 600)       # by the width of page 1, the one really on screen

    def test_strip_keys_scroll_and_the_place_is_remembered(self):
        L = self.layer(**{"comics.layout": "scroll"})
        self.assertTrue(L.in_strip)
        L.viewport.size = (1000, 600)
        for i in range(8):
            L.strip.set_size(i, 100, 200)
        L.handle("viewer.next")
        self.assertGreater(L.strip.position(1000, 600), 0)
        L.handle("viewer.pan_down")
        L.strip.go_to(5)
        L.close()
        self.assertEqual(c.ReadingProgress(self.store()).page_for(str(self.r / "book.cbz"), 8), 5)


class PreviewTests(Tmp):
    def test_the_first_page_is_the_preview(self):
        from kurokkuwa_explorer.preview import PreviewLimits, build_preview
        path = self.cbz(extra=[("ComicInfo.xml", "<ComicInfo><Series>Zed</Series></ComicInfo>")])
        data = build_preview(path, PreviewLimits())
        self.assertEqual(data.kind, "image")
        self.assertEqual(data.image[:2], (60, 90))
        facts = dict(data.info)
        self.assertEqual((facts["Pages"], facts["Series"]), ("3", "Zed"))

    def test_unreadable_book_and_previews_turned_off(self):
        from kurokkuwa_explorer.preview import PreviewLimits, build_preview
        (self.r / "bad.cbz").write_bytes(b"nope")
        self.assertEqual(build_preview(self.r / "bad.cbz", PreviewLimits()).kind, "info")
        self.assertEqual(build_preview(self.cbz(), PreviewLimits(images=False)).kind, "info")


class ProgressTests(Tmp):
    def test_resume_and_restart_rules(self):
        now = [1000.0]
        prog = c.ReadingProgress(self.store(clock=lambda: now[0]))
        self.assertEqual(prog.page_for("/b.cbz", 10), 0)
        prog.record("/b.cbz", 4, 10)
        self.assertEqual(prog.page_for("/b.cbz", 10), 4)
        self.assertEqual(prog.page_for("/b.cbz", 12), 0)          # the book changed
        prog.record("/b.cbz", 9, 10)
        self.assertEqual(prog.page_for("/b.cbz", 10), 0)          # finished: starts again

    def test_writes_are_spaced_and_survive_a_restart(self):
        now = [1000.0]
        store = self.store(clock=lambda: now[0])
        prog = c.ReadingProgress(store)
        prog.record("/b", 1, 5)
        self.assertEqual(store.index.progress("/b").position, 1)    # the first one is written
        now[0] += 1
        prog.record("/b", 2, 5)
        self.assertEqual(store.index.progress("/b").position, 1)    # too soon: only in memory
        self.assertEqual(prog.page_for("/b", 5), 2)                 # but this reader already uses it
        prog.flush()
        self.assertEqual(c.ReadingProgress(self.store()).page_for("/b", 5), 2)


if __name__ == "__main__":
    unittest.main()
