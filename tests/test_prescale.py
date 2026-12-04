"""Pages scaled on a worker thread: the right size comes back, once, newest first, and a bad page does not stop the worker."""
import unittest

from PIL import Image

from kurokkuwa_media.prescale import Prescaler


def rgb(size, colour=(200, 50, 50)):
    return Image.new("RGB", size, colour).tobytes()


class PrescalerTests(unittest.TestCase):
    def make(self, **kw):
        p = Prescaler(**kw)
        self.addCleanup(p.stop)
        return p

    def test_a_page_comes_back_at_the_size_asked(self):
        p = self.make()
        p.request(("a", (80, 120)), (160, 240), rgb((160, 240)), (80, 120))
        self.assertTrue(p.wait_idle())
        out = p.get(("a", (80, 120)))
        self.assertEqual(len(out), 80 * 120 * 3)
        self.assertEqual(Image.frombytes("RGB", (80, 120), out).getpixel((10, 10)), (200, 50, 50))

    def test_nothing_is_ready_before_it_is_done_and_unknown_pages_are_none(self):
        p = self.make()
        self.assertIsNone(p.get("never asked"))
        self.assertFalse(p.pending("never asked"))

    def test_asking_twice_scales_once(self):
        p = self.make()
        for _ in range(5):
            p.request("k", (60, 90), rgb((60, 90)), (30, 45))
        p.wait_idle()
        self.assertEqual(p.built, 1)

    def test_the_same_size_is_not_scaled_at_all(self):
        p = self.make()
        data = rgb((40, 40))
        p.request("same", (40, 40), data, (40, 40))
        p.wait_idle()
        self.assertEqual(p.get("same"), data)

    def test_the_newest_request_is_done_first(self):
        p = self.make()
        order = []
        original = Image.Image.resize

        def spy(self_, size, *a, **k):
            order.append(size)
            return original(self_, size, *a, **k)
        Image.Image.resize = spy
        self.addCleanup(setattr, Image.Image, "resize", original)
        p._stop = False
        with p._cond:                                        # hold the worker while three requests are queued
            for n in (1, 2, 3):
                p._asked.add(n)
                p._queue.append((n, (50, 50), rgb((50, 50)), (10 * n, 10 * n), True, None))
            p._thread = None
        p.request(4, (50, 50), rgb((50, 50)), (40, 40))      # the worker starts and finds four waiting
        p.wait_idle()
        self.assertEqual(order[0], (40, 40))                 # the last one asked for comes first
        self.assertEqual(sorted(order), [(10, 10), (20, 20), (30, 30), (40, 40)])

    def test_only_the_newest_few_are_kept(self):
        p = self.make(capacity=3)
        for n in range(6):
            p.request(n, (20, 20), rgb((20, 20)), (10, 10))
            p.wait_idle()
        self.assertEqual([p.get(n) is not None for n in range(6)], [False, False, False, True, True, True])

    def test_forgetting_pages_that_left_lets_them_be_asked_again(self):
        p = self.make()
        p.request("gone", (20, 20), rgb((20, 20)), (10, 10))
        p.request("kept", (20, 20), rgb((20, 20)), (10, 10))
        p.wait_idle()
        p.forget_except({"kept"})
        self.assertIsNone(p.get("gone"))
        self.assertIsNotNone(p.get("kept"))
        p.request("gone", (20, 20), rgb((20, 20)), (10, 10))
        p.wait_idle()
        self.assertIsNotNone(p.get("gone"))

    def test_a_bad_page_is_skipped_and_the_worker_goes_on(self):
        p = self.make()
        p.request("bad", (20, 20), b"not enough bytes", (10, 10))
        p.request("good", (20, 20), rgb((20, 20)), (10, 10))
        p.wait_idle()
        self.assertIsNone(p.get("bad"))
        self.assertIsNotNone(p.get("good"))

    def test_a_page_pushed_out_of_the_cache_can_be_asked_for_again(self):
        p = self.make(capacity=2)
        for n in range(4):
            p.request(n, (20, 20), rgb((20, 20)), (10, 10))
            p.wait_idle()
        self.assertIsNone(p.get(0))
        p.request(0, (20, 20), rgb((20, 20)), (10, 10))                      # it came back into the window
        p.wait_idle()
        self.assertIsNotNone(p.get(0))

    def test_not_smooth_still_gives_the_size_asked(self):
        p = self.make()
        p.request("n", (20, 20), rgb((20, 20)), (7, 9), smooth=False)
        p.wait_idle()
        self.assertEqual(len(p.get("n")), 7 * 9 * 3)

    def test_a_part_of_the_page_can_be_cut_out_and_scaled(self):
        p = self.make()
        image = Image.new("RGB", (100, 100), (0, 0, 0))
        image.paste((250, 10, 10), (50, 0, 100, 100))                       # the right half is red
        p.request("half", (100, 100), image.tobytes(), (25, 50), crop=(50, 0, 100, 100))
        p.wait_idle()
        out = Image.frombytes("RGB", (25, 50), p.get("half"))
        self.assertEqual({out.getpixel((0, 0)), out.getpixel((24, 49))}, {(250, 10, 10)})     # only the red part is left

    def test_a_cut_without_scaling_is_still_a_cut(self):
        p = self.make()
        p.request("c", (40, 40), rgb((40, 40)), (20, 20), crop=(0, 0, 20, 20))
        p.wait_idle()
        self.assertEqual(len(p.get("c")), 20 * 20 * 3)

    def test_pending_is_true_only_while_the_page_is_really_to_come(self):
        p = self.make()
        self.assertFalse(p.pending("k"))
        p.request("k", (20, 20), rgb((20, 20)), (10, 10))
        p.wait_idle()
        self.assertFalse(p.pending("k"))                                     # done
        p.request("bad", (20, 20), b"x", (10, 10))
        p.wait_idle()
        self.assertFalse(p.pending("bad"))                                   # failed: nobody should wait for it
        p.request("bad", (20, 20), rgb((20, 20)), (10, 10))
        p.wait_idle()
        self.assertIsNone(p.get("bad"))                                      # and it is not tried again
        q = self.make()
        q.request("x", (20, 20), rgb((20, 20)), (10, 10))
        q.stop()
        self.assertFalse(q.pending("x"))                                     # stopped: nothing will come

    def test_after_stop_nothing_more_is_done(self):
        p = self.make()
        p.stop()
        p.request("late", (20, 20), rgb((20, 20)), (10, 10))
        self.assertIsNone(p.get("late"))


if __name__ == "__main__":
    unittest.main()
