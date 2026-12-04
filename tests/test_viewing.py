import tempfile
import threading
import time
import unittest
from pathlib import Path

from PIL import Image

from kurokkuwa_media import viewing as v
from kurokkuwa_explorer.listing import Entry

VW, VH = 1280, 640


class GeometryTests(unittest.TestCase):
    def test_fit_width_actual(self):
        s = v.ViewState()
        self.assertAlmostEqual(s.effective(2560, 1280, VW, VH), 0.5)
        self.assertEqual(s.scaled(2560, 1280, VW, VH), (1280, 640))
        self.assertAlmostEqual(s.effective(320, 160, VW, VH, enlarge=True), 4.0)
        self.assertAlmostEqual(s.effective(320, 160, VW, VH, enlarge=False), 1.0)
        s.set_mode("width")
        self.assertAlmostEqual(s.effective(600, 2000, VW, VH), VW / 600)
        s.set_mode("actual")
        self.assertEqual(s.scaled(600, 2000, VW, VH), (600, 2000))

    def test_rotation_swaps_the_dimensions(self):
        s = v.ViewState()
        s.rotate()
        self.assertEqual(s.dims(400, 200), (200, 400))
        self.assertAlmostEqual(s.effective(400, 200, VW, VH), VH / 400)
        s.rotate(3)
        self.assertEqual(s.rotation, 0)

    def test_zoom_pan_and_limits(self):
        s = v.ViewState()
        self.assertFalse(s.zoomed(2560, 1280, VW, VH))
        self.assertFalse(s.pan(50, 0, 2560, 1280, VW, VH))                  # at fit size there is nothing to pan
        s.zoom_by(4, 2560, 1280, VW, VH)
        self.assertEqual(s.mode, "custom")
        self.assertAlmostEqual(s.scale, 2.0)
        self.assertTrue(s.zoomed(2560, 1280, VW, VH))
        self.assertTrue(s.pan(100, 0, 2560, 1280, VW, VH))
        self.assertEqual(s.ox, -100)
        s.pan(10 ** 6, 10 ** 6, 2560, 1280, VW, VH)
        self.assertEqual((s.ox, s.oy), (-(2560 * 2 - VW) / 2, -(1280 * 2 - VH) / 2))
        self.assertTrue(s.at_edge("x", 1, 2560, 1280, VW, VH))
        self.assertFalse(s.at_edge("x", -1, 2560, 1280, VW, VH))

    def test_zoom_is_bounded_and_keeps_the_view_valid(self):
        s = v.ViewState()
        for _ in range(40):
            s.zoom_by(2, 100, 100, VW, VH)
        self.assertEqual(s.scale, v.MAX_SCALE)
        for _ in range(60):
            s.zoom_by(0.5, 100, 100, VW, VH)
        self.assertEqual(s.scale, v.MIN_SCALE)
        self.assertEqual((s.ox, s.oy), (0, 0))


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)

    def pic(self, name, size=(60, 40), color=(200, 30, 30)):
        Image.new("RGB", size, color).save(self.r / name)
        return self.r / name


class LoadTests(Tmp):
    def test_load_a_picture(self):
        out = v.load_picture(self.pic("a.png", (60, 40)))
        self.assertEqual((out.size, len(out.frames[0])), ((60, 40), 60 * 40 * 3))
        self.assertEqual(dict(out.info)["Dimensions"], "60 × 40")

    def test_large_pictures_are_reduced(self):
        out = v.load_picture(self.pic("big.png", (400, 200)), max_side=100)
        self.assertEqual(max(out.size), 100)

    def test_exif_orientation_is_applied(self):
        im = Image.new("RGB", (60, 20), (0, 200, 0))
        exif = Image.Exif()
        exif[0x0112] = 6                                                          # rotated 90° clockwise
        im.save(self.r / "o.jpg", exif=exif)
        self.assertEqual(v.load_picture(self.r / "o.jpg").size, (20, 60))

    def test_animation_keeps_its_frames(self):
        frames = [Image.new("RGB", (30, 30), (i * 40, 0, 0)) for i in range(4)]
        frames[0].save(self.r / "a.gif", save_all=True, append_images=frames[1:], duration=80, loop=0)
        out = v.load_picture(self.r / "a.gif")
        self.assertGreater(len(out.frames), 1)
        self.assertEqual(len(out.frames), len(out.durations))

    def test_a_broken_file_is_an_error_not_an_exception(self):
        (self.r / "bad.png").write_bytes(b"not a png")
        self.assertNotEqual(v.load_picture(self.r / "bad.png").error, "")
        self.assertNotEqual(v.load_picture(self.r / "missing.png").error, "")


class SourceTests(Tmp):
    def test_the_pictures_of_a_folder_in_list_order(self):
        for n in ("b.png", "a.jpg"):
            self.pic(n)
        (self.r / "notes.txt").write_text("x")
        entries = [Entry(n, str(self.r / n), n.endswith(".d"), False, 1, 0.0, "x") for n in ("a.jpg", "notes.txt", "b.png")]
        paths, i = v.pictures_of(entries, str(self.r / "b.png"))
        self.assertEqual(([p.name for p in paths], i), (["a.jpg", "b.png"], 1))

    def test_loader_prefers_the_wanted_page_and_keeps_neighbours(self):
        paths = [self.pic(f"{i}.png", (10 + i, 10)) for i in range(6)]
        src = v.FolderSource(paths)
        loader = v.PageLoader(src, capacity=3)
        self.addCleanup(loader.stop)
        loader.want([2, 3, 1, 4])
        self.assertTrue(loader.wait_idle())
        self.assertEqual([loader.get(i) is not None for i in range(6)], [False, True, True, True, False, False])
        before = loader.builds
        loader.want([3, 2, 4])                                                    # 4 is new, the others are cached
        loader.wait_idle()
        self.assertEqual(loader.builds, before + 1)
        self.assertIsNotNone(loader.get(3))

    def test_a_changed_file_is_loaded_again(self):
        p = self.pic("c.png", (10, 10))
        src = v.FolderSource([p])
        k1 = src.key(0)
        Image.new("RGB", (20, 20)).save(p)
        self.assertNotEqual(k1, src.key(0))


class ParallelLoaderTests(unittest.TestCase):
    """A source that waits on a network asks for several workers: pages come in parallel, none is loaded twice."""
    class Slow(v.PageSource):
        def __init__(self, count, delay=0.15, fail=()):
            self.count, self.delay, self.fail = count, delay, set(fail)
            self.calls, self.running, self.peak = [], 0, 0
            self.lock = threading.Lock()

        def name(self, i):
            return f"p{i}"

        def load(self, i, max_side):
            with self.lock:
                self.calls.append(i)
                self.running += 1
                self.peak = max(self.peak, self.running)
            time.sleep(self.delay)
            with self.lock:
                self.running -= 1
            if i in self.fail:
                raise RuntimeError("server down")
            return v.Loaded((1, 1), (b"\x00\x00\x00",))

    def loader(self, source, workers):
        loader = v.PageLoader(source, capacity=8, workers=workers)
        self.addCleanup(loader.stop)
        return loader

    def test_two_workers_load_two_pages_at_the_same_time_and_none_twice(self):
        src = self.Slow(6)
        loader = self.loader(src, workers=2)
        loader.want([0, 1, 2, 3])
        self.assertTrue(loader.wait_idle(10))
        self.assertEqual(sorted(src.calls), [0, 1, 2, 3])                 # each once
        self.assertEqual(src.peak, 2)                                      # two at once, no more

    def test_one_worker_is_still_the_default_and_stays_sequential(self):
        src = self.Slow(4, delay=0.05)
        loader = self.loader(src, workers=1)
        loader.want([0, 1, 2])
        self.assertTrue(loader.wait_idle(10))
        self.assertEqual(src.peak, 1)

    def test_a_source_that_raises_gives_an_error_page_and_the_workers_go_on(self):
        src = self.Slow(4, delay=0.01, fail={1})
        loader = self.loader(src, workers=2)
        loader.want([0, 1, 2, 3])
        self.assertTrue(loader.wait_idle(10))
        self.assertIn("server down", loader.get(1).error)
        self.assertEqual(loader.get(2).error, "")                          # the others were not stopped by it

    def test_forgetting_a_failed_page_loads_it_again(self):
        src = self.Slow(3, delay=0.01, fail={0})
        loader = self.loader(src, workers=2)
        loader.want([0])
        loader.wait_idle(10)
        self.assertTrue(loader.get(0).error)
        src.fail.clear()                                                   # the server is back
        loader.forget(0)
        self.assertIsNone(loader.get(0))
        self.assertTrue(loader.wait_idle(10))
        self.assertEqual(loader.get(0).error, "")
        self.assertEqual(src.calls.count(0), 2)


class PdfTests(Tmp):
    def test_pages_through_poppler(self):
        import shutil
        if not shutil.which("pdftoppm"):
            self.skipTest("poppler is not installed")
        pages = [Image.new("RGB", (200, 300), (255, 255 - 60 * i, 255)) for i in range(3)]
        pages[0].save(self.r / "d.pdf", save_all=True, append_images=pages[1:])
        src = v.PdfSource(self.r / "d.pdf", dpi=50)
        self.assertEqual(src.count, 3)
        out = src.load(1, 4096)
        self.assertEqual(out.error, "")
        self.assertEqual(len(out.frames[0]), out.size[0] * out.size[1] * 3)
        self.assertEqual(src.name(1), "d.pdf — 2/3")

    def test_without_poppler_or_with_a_broken_file(self):
        def missing(cmd): raise FileNotFoundError("pdfinfo")
        self.assertEqual(v.PdfSource(self.r / "x.pdf", run=missing).count, 0)
        (self.r / "bad.pdf").write_bytes(b"nope")
        src = v.PdfSource(self.r / "bad.pdf")
        self.assertEqual(src.count, 0)
        self.assertNotEqual(src.load(0, 100).error, "")


if __name__ == "__main__":
    unittest.main()
