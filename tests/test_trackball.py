import unittest

from kurokkuwa_core.keymap import Keymap, format_chord, normalize_chord
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_core.trackball import COUNTS_PER_STEP, BallStep, TrackballConfig, TrackballEngine
from kurokkuwa_explorer.actions import ACTIONS, CONTEXTS

CFG = TrackballConfig(dead_zone=0, typing_guard_ms=0, acceleration="off", axis_lock=False, counts_per_step=40)


def roll(engine, moves, start=1.0, gap=0.016, held=frozenset()):
    """Feed (dx, dy) moves 16 ms apart; returns every step produced."""
    out, t = [], start
    for dx, dy in moves:
        t += gap
        out += engine.feed(dx, dy, t, held)
    return out


def total(steps, chord):
    return sum(s.count for s in steps if s.chord == chord)


class EngineTests(unittest.TestCase):
    def test_counts_become_steps_with_a_remainder(self):
        e = TrackballEngine(CFG)
        self.assertEqual(total(roll(e, [(0, 15)] * 8), "ball+down"), 3)           # 120 counts = 3 steps
        self.assertEqual(total(roll(e, [(0, 15)] * 3, start=2.0), "ball+down"), 1)   # a new roll: 45 counts
        up = TrackballEngine(CFG)
        self.assertEqual(total(roll(up, [(0, -20)] * 4), "ball+up"), 2)

    def test_the_remainder_carries_over_within_a_roll(self):
        e = TrackballEngine(CFG)
        got = [roll(e, [(0, 30)], start=1.0 + i * 0.02)[:1] for i in range(4)]
        self.assertEqual([len(g) for g in got], [0, 1, 1, 1])   # 30, 60 -> 1 step (20 left), 50 -> 1, 80 -> ... ok

    def test_dead_zone_swallows_the_start_of_a_roll(self):
        e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "dead_zone": 20}))
        self.assertEqual(roll(e, [(0, 10), (0, 9)]), [])                      # 19 counts: nothing
        self.assertEqual(e.stats.state, "dead zone")
        self.assertEqual(total(roll(e, [(0, 10), (0, 31)], start=1.03), "ball+down"), 1)   # crossing it counts only the excess

    def test_a_pause_ends_the_roll_and_the_dead_zone_starts_again(self):
        e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "dead_zone": 20}))
        roll(e, [(0, 15)])
        self.assertEqual(roll(e, [(0, 15)], start=3.0), [])                  # 15 + 15 would have crossed it, but the pause reset it

    def test_axis_lock_keeps_a_roll_straight(self):
        locked = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "axis_lock": True, "horizontal": "focus"}))
        steps = roll(locked, [(10, 25), (10, 25), (10, 25), (10, 25)])
        self.assertGreaterEqual(total(steps, "ball+down"), 2)
        self.assertEqual(total(steps, "ball+right"), 0)
        free = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "axis_lock": False, "horizontal": "focus"}))
        steps = roll(free, [(10, 25)] * 4)
        self.assertGreaterEqual(total(steps, "ball+right"), 1)

    def test_horizontal_is_off_by_default_and_its_counts_do_not_pile_up(self):
        e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "axis_lock": False}))
        self.assertEqual(total(roll(e, [(30, 0)] * 10), "ball+right"), 0)
        steps = roll(e, [(0, 40)], start=5.0)
        self.assertEqual([s.chord for s in steps], ["ball+down"])           # no leftover horizontal step

    def test_vertical_modes(self):
        for mode, down, up in (("focus", "ball+down", "ball+up"), ("scroll", "ball+scrolldown", "ball+scrollup"), ("page", "ball+pagedown", "ball+pageup")):
            e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "vertical": mode}))
            per = 160 if mode == "page" else 40
            self.assertEqual(roll(e, [(0, per)]), [BallStep(down, 1)], mode)
            self.assertEqual(roll(e, [(0, -per)], start=3.0), [BallStep(up, 1)], mode)
        off = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "vertical": "off"}))
        self.assertEqual(roll(off, [(0, 400)]), [])

    def test_invert(self):
        e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "invert": True}))
        self.assertEqual(roll(e, [(0, 40)]), [BallStep("ball+up", 1)])

    def test_speed_boost_makes_fast_rolls_go_further(self):
        def steps_for(accel, gap):
            e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "acceleration": accel}))
            return total(roll(e, [(0, 20)] * 10, gap=gap), "ball+down")
        slow_off, fast_off = steps_for("off", 0.2), steps_for("off", 0.005)
        self.assertEqual(slow_off, fast_off)                                   # without boost speed does not matter
        self.assertEqual(steps_for("mild", 0.2) , slow_off)                    # a slow roll is never boosted
        self.assertGreater(steps_for("mild", 0.005), fast_off)
        self.assertGreater(steps_for("strong", 0.005), steps_for("mild", 0.005))

    def test_typing_guard(self):
        e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "typing_guard_ms": 300}))
        e.note_key(1.0)
        self.assertEqual(roll(e, [(0, 80)], start=1.1), [])
        self.assertEqual(e.stats.state, "blocked: typing")
        self.assertEqual(total(roll(e, [(0, 80)], start=1.5), "ball+down"), 2)

    def test_activation_needs_the_modifier(self):
        e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "activation": "shift"}))
        self.assertEqual(roll(e, [(0, 80)]), [])
        self.assertEqual(e.stats.state, "blocked: shift")
        self.assertEqual(roll(e, [(0, 80)], start=2.0, held=frozenset({"ctrl"})), [])
        self.assertEqual(total(roll(e, [(0, 80)], start=3.0, held=frozenset({"shift"})), "ball+down"), 2)

    def test_disabled(self):
        e = TrackballEngine(TrackballConfig(**{**CFG.__dict__, "enabled": False}))
        self.assertEqual(roll(e, [(0, 400)]), [])
        self.assertEqual(e.stats.total_y, 400)   # the test screen still sees the movement

    def test_stats_and_reconfigure(self):
        e = TrackballEngine(CFG)
        roll(e, [(0, 40)])
        self.assertEqual((e.stats.steps, e.stats.last, e.stats.state), (1, "ball+down ×1", "rolling"))
        e.configure(TrackballConfig(**{**CFG.__dict__, "enabled": False}))
        self.assertEqual(roll(e, [(0, 400)], start=5.0), [])

    def test_config_from_the_store(self):
        store = SettingsStore(None)
        self.assertEqual(TrackballConfig.from_store(store), TrackballConfig())
        store.set("trackball.sensitivity", "very_high")
        store.set("trackball.vertical", "scroll")
        store.set("trackball.dead_zone", 12)
        c = TrackballConfig.from_store(store)
        self.assertEqual((c.counts_per_step, c.vertical, c.dead_zone), (COUNTS_PER_STEP["very_high"], "scroll", 12))


class ChordTests(unittest.TestCase):
    def test_device_chords(self):
        for raw, norm, shown in (("ball+down", "ball+down", "Ball ↓"), ("Ctrl+Wheel+Up", "ctrl+wheel+up", "Ctrl+Wheel ↑"),
                                 ("ball+scrollup", "ball+scrollup", "Ball scroll ↑"), ("shift+ball+pagedown", "shift+ball+pagedown", "Shift+Ball page ↓")):
            self.assertEqual(normalize_chord(raw), norm)
            self.assertEqual(format_chord(norm), shown)

    def test_invalid_device_chords(self):
        for bad in ("wheel+scrollup", "ball+enter", "ball", "ball+", "ctrl+ball"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_chord(bad)

    def test_the_ball_and_the_wheel_are_bound_by_default_and_remappable(self):
        km = Keymap(ACTIONS, CONTEXTS)
        self.assertEqual(km.resolve("browser", "ball+down"), "nav.down")
        self.assertEqual(km.resolve("browser", "ball+scrollup"), "nav.scroll_up")
        self.assertEqual(km.resolve("browser", "wheel+down"), "nav.scroll_down")
        self.assertEqual(km.resolve("menu", "ball+pagedown"), "nav.page_down")
        km.set_keys("file.copy", ["ctrl+wheel+up"])
        self.assertEqual(km.resolve("browser", "ctrl+wheel+up"), "file.copy")


if __name__ == "__main__":
    unittest.main()
