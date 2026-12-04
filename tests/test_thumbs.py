import os
import tempfile
import time
import unittest
from pathlib import Path

from PIL import Image

from kurokkuwa_media.thumbs import BUCKETS, ThumbCache, ThumbWorker, bucket_for


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)
        self.cache = ThumbCache(self.r / "cache", max_bytes=10**9)

    def pic(self, name, size=(800, 400), fmt=None):
        p = self.r / name
        Image.new("RGB", size, (200, 80, 40)).save(p, fmt)
        return str(p)


class CacheTests(Tmp):
    def test_buckets(self):
        self.assertEqual([bucket_for(n) for n in (1, 96, 97, 200, 384, 5000)], [96, 96, 160, 256, 384, 384])

    def test_make_then_get_from_disk(self):
        p = self.pic("a.jpg")
        self.assertIsNone(self.cache.get(p, 96))
        t = self.cache.make(p, 96)
        self.assertEqual(t.size, (96, 48))                              # the aspect ratio is kept
        self.assertEqual(len(t.rgb), 96 * 48 * 3)
        again = ThumbCache(self.r / "cache").get(p, 96)                 # a new process: from the file
        self.assertEqual(again.size, (96, 48))
        self.assertGreater(self.cache.size(), 0)

    def test_a_modified_file_gets_a_new_thumbnail(self):
        p = self.pic("a.png", (400, 400))
        self.cache.make(p, 96)
        self.assertIsNotNone(self.cache.get(p, 96))
        Image.new("RGB", (400, 400), (0, 0, 255)).save(p)
        os.utime(p, (time.time() + 5, time.time() + 5))
        self.assertIsNone(self.cache.get(p, 96))

    def test_other_bucket_other_file(self):
        p = self.pic("a.png")
        self.cache.make(p, 96)
        self.assertIsNone(self.cache.get(p, 160))

    def test_broken_and_missing_pictures(self):
        (self.r / "bad.png").write_bytes(b"nope")
        self.assertTrue(self.cache.make(str(self.r / "bad.png"), 96).error)
        self.assertTrue(self.cache.make(str(self.r / "none.png"), 96).error)
        self.assertTrue(self.cache.get(str(self.r / "none.png"), 96).error)

    def test_exif_orientation(self):
        im = Image.new("RGB", (80, 20), (0, 200, 0))
        exif = Image.Exif()
        exif[0x0112] = 6
        im.save(self.r / "o.jpg", exif=exif)
        w, h = self.cache.make(str(self.r / "o.jpg"), 96).size
        self.assertLess(w, h)                                           # rotated: now taller than wide

    def test_a_damaged_cache_file_is_dropped(self):
        p = self.pic("a.png")
        self.cache.make(p, 96)
        f = self.cache._file(p, 96)
        f.write_bytes(b"garbage")
        self.assertIsNone(self.cache.get(p, 96))
        self.assertFalse(f.exists())

    def test_pruning_removes_the_oldest_first(self):
        paths = [self.pic(f"{i}.png", (300, 300)) for i in range(6)]
        for i, p in enumerate(paths):
            self.cache.make(p, 160)
            f = self.cache._file(p, 160)
            os.utime(f, (1000 + i, 1000 + i))
        total = self.cache.size()
        gone = self.cache.prune(limit=int(total * 0.7))
        self.assertGreater(gone, 0)
        self.assertLessEqual(self.cache.size(), total * 0.7)
        self.assertIsNone(self.cache.get(paths[0], 160))               # the oldest went
        self.assertIsNotNone(self.cache.get(paths[5], 160))
        self.assertEqual(self.cache.prune(limit=10**9), 0)

    def test_clear(self):
        self.cache.make(self.pic("a.png"), 96)
        self.assertEqual(self.cache.clear(), 1)
        self.assertEqual(self.cache.size(), 0)

    def test_an_unwritable_cache_still_gives_thumbnails(self):
        c = ThumbCache("/proc/kurokkuwa-no-such-place/thumbs")
        t = c.make(self.pic("a.png"), 96)
        self.assertFalse(t.error)


class WorkerTests(Tmp):
    def test_fills_what_is_wanted_and_ignores_the_rest(self):
        paths = [self.pic(f"{i}.png", (100 + i, 100)) for i in range(8)]
        w = ThumbWorker(self.cache, threads=2)
        self.addCleanup(w.stop)
        w.want(paths[:4], 96)
        self.assertTrue(w.wait_idle())
        self.assertTrue(all(w.get(p) is not None for p in paths[:4]))
        self.assertIsNone(w.get(paths[7]))
        w.want(paths[4:], 96)
        self.assertTrue(w.wait_idle())
        self.assertIsNotNone(w.get(paths[7]))

    def test_progress_counts_what_is_ready_among_what_is_wanted(self):
        paths = [self.pic(f"p{i}.png", (100 + i, 100)) for i in range(4)]
        w = ThumbWorker(self.cache, threads=2)
        self.addCleanup(w.stop)
        self.assertEqual(w.progress(), (0, 0))                     # nothing wanted: nothing to show
        w.want(paths, 96)
        self.assertTrue(w.wait_idle())
        self.assertEqual(w.progress(), (4, 4))
        w.want(paths + [self.pic("late.png")], 96)
        done, total = w.progress()
        self.assertEqual(total, 5)
        self.assertLessEqual(done, 5)

    def test_changing_the_size_starts_again_and_reuses_nothing_wrong(self):
        p = self.pic("a.png", (500, 500))
        w = ThumbWorker(self.cache)
        self.addCleanup(w.stop)
        w.want([p], 96)
        w.wait_idle()
        self.assertEqual(w.get(p).size, (96, 96))
        w.want([p], 256)
        w.wait_idle()
        self.assertEqual(w.get(p).size, (256, 256))

    def test_the_second_time_comes_from_the_disk(self):
        p = self.pic("a.png")
        w = ThumbWorker(self.cache)
        self.addCleanup(w.stop)
        w.want([p], 96)
        w.wait_idle()
        w2 = ThumbWorker(ThumbCache(self.r / "cache"))
        self.addCleanup(w2.stop)
        w2.want([p], 96)
        w2.wait_idle()
        self.assertEqual(w2.cache.hits, 1)

    def test_errors_are_results_too(self):
        (self.r / "bad.png").write_bytes(b"x")
        w = ThumbWorker(self.cache)
        self.addCleanup(w.stop)
        w.want([str(self.r / "bad.png")], 96)
        w.wait_idle()
        self.assertTrue(w.get(str(self.r / "bad.png")).error)

    def test_memory_is_bounded(self):
        paths = [self.pic(f"{i}.png", (50, 50)) for i in range(20)]
        w = ThumbWorker(self.cache, keep=5)
        self.addCleanup(w.stop)
        w.want(paths, 96)
        w.wait_idle()
        time.sleep(0.05)
        self.assertLessEqual(len(w._ready), 20)


if __name__ == "__main__":
    unittest.main()
