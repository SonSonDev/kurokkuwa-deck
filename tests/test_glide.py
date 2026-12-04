"""Smooth motion: eases without bounce, does not depend on the frame rate, and never jumps when pushed again while moving."""
import unittest

from kurokkuwa_media.glide import Glide


def run(g, fps, seconds, start=0.0):
    """Frames at `fps` until `seconds` after `start`: [(time, remaining)]."""
    out, t = [], start
    while t < start + seconds:
        t += 1 / fps
        out.append((t, g.step(t)))
    return out


class GlideTests(unittest.TestCase):
    def test_a_push_eases_to_zero_without_bounce_and_in_about_its_duration(self):
        g = Glide(0.3)
        g.push(100, 0.0)
        frames = run(g, 60, 1.0)
        left = [r for _, r in frames]
        self.assertTrue(all(a >= b >= 0 for a, b in zip(left, left[1:])))            # only ever decreasing, never past zero
        self.assertFalse(g.active)
        settled = next(t for t, r in frames if r == 0)
        self.assertTrue(0.25 < settled < 0.5, settled)

    def test_it_starts_gently_the_first_frame_does_not_leap(self):
        g = Glide(0.3)
        g.push(100, 0.0)
        self.assertLess(100 - g.step(1 / 60), 10)                                     # eases in: under a tenth in the first frame

    def test_the_frame_rate_does_not_change_the_motion(self):
        def after(fps, until=0.1):
            g = Glide(0.3)
            g.push(100, 0.0)
            now = 0.0
            while now < until - 1e-9:
                now = min(until, now + 1 / fps)
                left = g.step(now)
            return left
        reference = after(1000)
        for fps in (20, 30, 60, 144):
            self.assertAlmostEqual(after(fps), reference, delta=0.5, msg=fps)         # the same place at the same instant

    def test_pushing_again_while_moving_never_makes_the_display_jump(self):
        """Keys held down (22 repeats a second): the real position moves by 40 every 45 ms; what is shown must stay continuous."""
        g = Glide(0.3)
        real, t, shown = 0.0, 0.0, []
        next_key = 0.0
        while t < 1.5:
            t += 1 / 60
            while next_key <= t and next_key < 1.0:               # keys for the first second only
                before = real - g.step(next_key)                  # what is on screen just before the key…
                g.push(40, next_key)
                real += 40
                after = real - g.offset                           # …and just after it
                self.assertAlmostEqual(before, after, places=6)   # the key moved nothing by itself
                next_key += 0.045
            shown.append(real - g.step(t))
        steps = [b - a for a, b in zip(shown, shown[1:])]
        self.assertTrue(all(s >= -1e-9 for s in steps))                               # never goes backwards
        self.assertLess(max(steps), 40)                                               # no frame moves more than one key's worth
        self.assertAlmostEqual(shown[-1], real, places=0)                             # and it ends exactly where the keys led

    def test_the_speed_is_continuous_across_pushes(self):
        g = Glide(0.3)
        g.push(100, 0.0)
        g.step(0.1)
        speed = g.velocity
        g.push(100, 0.1)
        self.assertEqual(g.velocity, speed)                                           # a push adds distance, not a new start

    def test_a_push_the_other_way_brakes_and_the_display_stays_continuous(self):
        g = Glide(0.3)
        real = 0.0
        g.push(200, 0.0)
        real += 200
        t = 0.0
        for _ in range(8):
            t += 1 / 60
            g.step(t)
        before = real - g.offset
        g.push(-60, t)
        real -= 60
        self.assertAlmostEqual(real - g.offset, before, places=6)
        shown = [real - g.step(t + k / 60) for k in range(1, 60)]
        self.assertAlmostEqual(shown[-1], real, delta=0.5)

    def test_no_duration_means_no_animation(self):
        g = Glide(0)
        g.push(100, 0.0)
        self.assertFalse(g.active)
        self.assertEqual(g.step(0.5), 0.0)

    def test_a_stalled_frame_does_not_make_it_leap_to_the_end(self):
        g = Glide(0.3)
        g.push(100, 0.0)
        left = g.step(5.0)                                                            # five seconds without a frame
        self.assertGreater(left, 1)                                                   # one capped step, not the whole way

    def test_zero_pushes_are_ignored_and_snap_arrives_at_once(self):
        g = Glide(0.3)
        g.push(0.0, 0.0)
        self.assertFalse(g.active)
        g.push(50, 0.0)
        g.snap()
        self.assertEqual((g.offset, g.velocity, g.active), (0.0, 0.0, False))

    def test_a_tiny_remainder_is_nothing(self):
        g = Glide(0.3, epsilon=0.5)
        g.push(0.2, 0.0)
        g.step(0.01)
        run(g, 60, 0.5, 0.01)
        self.assertFalse(g.active)

    def test_an_idle_glide_starts_its_clock_at_the_push_not_at_the_last_frame(self):
        g = Glide(0.3)
        g.step(0.0)
        g.push(100, 50.0)                                                             # pressed long after the last frame
        self.assertGreater(g.step(50.0 + 1 / 60), 85)                                 # eases in from the push, no instant jump


if __name__ == "__main__":
    unittest.main()
