"""The trackball end to end: device reader, settings screen, and the two apps reacting to steps, wheel and settings."""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_launcher_logic import FakeProc, FakeWindows
from test_settings_screen import enter
from kurokkuwa_core.settings_schema import REGISTRY
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_core.trackball import BallStep
from kurokkuwa_files.app import App
from kurokkuwa_launcher.app import LauncherApp
from kurokkuwa_launcher.paths import Paths
from kurokkuwa_ui.input import held_modifiers, wheel_chord
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.settings_layer import SettingsLayer, value_text
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys
from kurokkuwa_ui.trackball_input import TrackballInput, route_ball_steps, trackball_test_layer
from kurokkuwa_ui.trackball_reader import TrackballReader


# ---------------------------------------------------------------- a fake evdev
class Ec:
    EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
    REL_X, REL_Y, BTN_LEFT = 0, 1, 272


class Ev:
    def __init__(self, type_, code, value=0):
        self.type, self.code, self.value = type_, code, value


class FakeDevice:
    def __init__(self, name, caps, batches=()):
        self.name, self._caps, self._batches = name, caps, list(batches)
        self._r, self._w = os.pipe()
        for _ in self._batches:
            os.write(self._w, b"x")
        self.closed = False

    @property
    def fd(self):
        return self._r

    def capabilities(self):
        return self._caps

    def read(self):
        os.read(self._r, 1)
        return iter(self._batches.pop(0) if self._batches else [])

    def close(self):
        self.closed = True


class FakeEvdev:
    ecodes = Ec

    def __init__(self, devices: dict):
        self.devices = devices

    def list_devices(self):
        return list(self.devices)

    def InputDevice(self, path):
        d = self.devices[path]
        if isinstance(d, Exception):
            raise d
        return d


BALL_CAPS = {Ec.EV_REL: [Ec.REL_X, Ec.REL_Y], Ec.EV_KEY: [Ec.BTN_LEFT, 273]}
MOVE = lambda dx, dy: [Ev(Ec.EV_REL, Ec.REL_X, dx), Ev(Ec.EV_REL, Ec.REL_Y, dy), Ev(Ec.EV_SYN, 0)]


class ReaderTests(unittest.TestCase):
    def test_finds_the_ball_by_what_it_can_do_and_reads_movements(self):
        pad = FakeDevice("gamepad", {Ec.EV_KEY: [Ec.BTN_LEFT], Ec.EV_ABS: [0, 1]})
        kbd = FakeDevice("keyboard", {Ec.EV_KEY: [30, 31]})
        pad_with_rel = FakeDevice("tablet", {**BALL_CAPS, Ec.EV_ABS: [0]})
        ball = FakeDevice("Some Trackball", BALL_CAPS, [MOVE(3, -2) + MOVE(0, 5), MOVE(4, 0)])
        r = TrackballReader(FakeEvdev({"/a": PermissionError("no"), "/b": pad, "/c": kbd, "/d": pad_with_rel, "/e": ball}))
        self.assertTrue(r.start())
        self.assertIn("Some Trackball", r.status)
        got = []
        for _ in range(100):
            got += r.drain()
            if len(got) >= 3:
                break
            time.sleep(0.01)
        r.stop()
        self.assertEqual([(dx, dy) for _, dx, dy in got], [(3, -2), (0, 5), (4, 0)])
        self.assertTrue(ball.closed and pad.closed and kbd.closed and pad_with_rel.closed)

    def test_no_device_explains_why(self):
        r = TrackballReader(FakeEvdev({"/c": FakeDevice("keyboard", {Ec.EV_KEY: [30]})}))
        self.assertFalse(r.start())
        self.assertIn("no trackball found", r.status)
        self.assertEqual(r.drain(), [])
        r.stop()

    def test_the_device_path_can_be_forced(self):
        ball = FakeDevice("Forced", BALL_CAPS)
        r = TrackballReader(FakeEvdev({"/x": ball, "/y": FakeDevice("other", BALL_CAPS)}), device_path="/x")
        self.assertTrue(r.start())
        self.assertEqual(r.device_name, "Forced")
        r.stop()

    def test_a_missing_evdev_module_is_reported_not_raised(self):
        r = TrackballReader()
        saved = sys.modules.get("evdev")
        sys.modules["evdev"] = None  # makes `import evdev` fail
        try:
            self.assertFalse(r.start())
            self.assertIn("python3-evdev", r.status)
        finally:
            if saved is None:
                sys.modules.pop("evdev", None)
            else:
                sys.modules["evdev"] = saved

    def test_stop_returns_quickly(self):
        r = TrackballReader(FakeEvdev({"/e": FakeDevice("ball", BALL_CAPS)}))
        r.start()
        t0 = time.monotonic()
        r.stop()
        self.assertLess(time.monotonic() - t0, 1.0)


# ---------------------------------------------------------------- input facade
class FakeReader:
    def __init__(self, moves=()):
        self.moves, self.status = list(moves), "fake"

    def drain(self):
        out, self.moves = self.moves, []
        return out

    def start(self):
        return True

    def stop(self):
        pass


class InputTests(unittest.TestCase):
    def test_poll_feeds_the_engine_and_drops_movement_when_inactive(self):
        store = SettingsStore(None)
        store.set("trackball.dead_zone", 0)
        store.set("trackball.typing_guard", 0)
        store.set("trackball.acceleration", "off")
        ball = TrackballInput(store, FakeReader([(1.0, 0, 40)]))
        self.assertEqual(ball.poll(), [BallStep("ball+down", 1)])
        ball.reader.moves = [(2.0, 0, 400)]
        self.assertEqual(ball.poll(active=False), [])
        self.assertEqual(TrackballInput(store).poll(), [])        # no reader: nothing, no error

    def test_a_sink_that_takes_the_movements_keeps_them_from_the_steps(self):
        store = SettingsStore(None)
        for k, v in (("dead_zone", 0), ("typing_guard", 0), ("acceleration", "off")):
            store.set("trackball." + k, v)
        ball = TrackballInput(store, FakeReader([(1.0, 0, 40)]))
        taken = []
        ball.sink = lambda moves, held: (taken.append(moves), True)[1]
        self.assertEqual(ball.poll(), [])
        self.assertEqual(taken, [[(1.0, 0, 40)]])
        ball.sink = lambda moves, held: False                          # declined: the steps come as before
        ball.reader.moves = [(2.0, 0, 40)]
        self.assertEqual(ball.poll(), [BallStep("ball+down", 1)])
        ball.reader.moves = [(3.0, 0, 40)]
        taken.clear()
        ball.sink = lambda moves, held: taken.append(1) or True
        ball.poll(active=False)                                        # not in use: dropped, the layer is not bothered
        self.assertEqual(taken, [])

    def test_a_setting_change_applies_at_once(self):
        store = SettingsStore(None)
        for k, v in (("dead_zone", 0), ("typing_guard", 0), ("acceleration", "off")):
            store.set("trackball." + k, v)
        ball = TrackballInput(store)
        self.assertEqual(ball.feed(0, 40, now=1.0), [BallStep("ball+down", 1)])
        store.set("trackball.vertical", "scroll")
        self.assertEqual(ball.feed(0, 40, now=3.0), [BallStep("ball+scrolldown", 1)])
        store.set("trackball.enabled", False)
        self.assertEqual(ball.feed(0, 400, now=5.0), [])
        store.set("trackball.enabled", True)
        store.set("trackball.sensitivity", "very_high")
        self.assertEqual(ball.feed(0, 40, now=7.0), [BallStep("ball+scrolldown", 2)])

    def test_typing_guard_uses_note_key(self):
        store = SettingsStore(None)
        ball = TrackballInput(store)
        ball.note_key(now=1.0)
        self.assertEqual(ball.feed(0, 400, now=1.1), [])

    def test_start_and_stop_with_a_reader(self):
        ball = TrackballInput(SettingsStore(None))
        self.assertTrue(ball.start(FakeReader()))
        self.assertEqual(ball.status, "fake")
        ball.stop()


class WheelTests(unittest.TestCase):
    def test_wheel_chords(self):
        ev = lambda **kw: pygame.event.Event(pygame.MOUSEWHEEL, **kw)
        self.assertEqual(wheel_chord(ev(x=0, y=1)), "wheel+up")
        self.assertEqual(wheel_chord(ev(x=0, y=-2)), "wheel+down")
        self.assertEqual(wheel_chord(ev(x=1, y=0)), "wheel+right")
        self.assertIsNone(wheel_chord(ev(x=0, y=0)))
        self.assertIsNone(wheel_chord(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_a, mod=0)))
        self.assertEqual(held_modifiers(), frozenset())


# ---------------------------------------------------------------- settings screen
class SettingsLayerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = SettingsStore(Path(tmp.name) / "s.json")
        self.ran = []
        self.layer = SettingsLayer(self.store, self.ran.append)

    def open_group(self):
        enter(self.layer, "Trackball")                # under "Controls": not the first group of the list

    def labels(self):
        return [(r.kind, r.label) for r, _, _ in self.layer._entries()]

    def test_groups_then_settings_with_advanced_last(self):
        rows = self.labels()
        self.assertEqual(rows[0], ("header", "General"))             # groups come under their category heading
        self.assertIn(("action", "Trackball"), rows)
        self.assertLess(rows.index(("header", "Controls")), rows.index(("action", "Trackball")))
        self.open_group()
        labels = self.labels()
        self.assertEqual(labels[:2], [("header", "Use"), ("action", "Use the trackball")])   # sections, not one long list
        self.assertIn(("header", "Advanced · Feel"), labels)
        self.assertEqual(labels.index(("header", "Advanced · Feel")), len(labels) - 4)   # then dead zone, typing pause, end of a roll
        self.assertEqual(labels[-1][1], "End of a roll")

    def test_headers_are_not_selectable_and_the_cursor_stops_at_the_ends(self):
        self.open_group()
        for _ in range(40):
            self.layer.handle("nav.down")
        self.assertEqual(self.layer._current()[1].key, "trackball.idle_reset")
        for _ in range(40):
            self.layer.handle("nav.up")
        self.assertEqual(self.layer._current()[1].key, "trackball.enabled")
        self.layer.handle("nav.scroll_down")
        self.assertEqual(self.layer._current()[1].key, "trackball.activation")

    def go(self, key):
        self.layer.handle("nav.first")
        for _ in range(60):
            if self.layer._current()[1].key == key:
                return
            self.layer.handle("nav.down")
        self.fail(f"{key} is not reachable")

    def test_changing_values_left_right_and_enter(self):
        self.open_group()
        self.go("trackball.sensitivity")
        self.layer.handle("nav.right")
        self.assertEqual(self.store.get("trackball.sensitivity"), "high")
        self.layer.handle("nav.left")
        self.layer.handle("nav.left")
        self.assertEqual(self.store.get("trackball.sensitivity"), "low")
        self.go("trackball.invert")
        self.layer.handle("settings.activate")
        self.assertTrue(self.store.get("trackball.invert"))
        self.go("trackball.dead_zone")
        self.layer.handle("nav.right")
        self.assertEqual(self.store.get("trackball.dead_zone"), 8)
        for _ in range(30):
            self.layer.handle("nav.right")            # past the maximum: wraps to the minimum
        self.assertTrue(0 <= self.store.get("trackball.dead_zone") <= 40)
        self.go("trackball.enabled")
        self.layer.handle("nav.left")                 # a toggle flips either way
        self.assertFalse(self.store.get("trackball.enabled"))

    def test_choices_wrap_around(self):
        self.open_group()
        self.go("trackball.vertical")
        for _ in range(4):
            self.layer.handle("nav.right")
        self.assertEqual(self.store.get("trackball.vertical"), "focus")

    def test_reset_one_and_reset_the_group(self):
        self.open_group()
        self.store.set("trackball.invert", True)
        self.store.set("trackball.vertical", "page")
        self.go("trackball.invert")
        self.layer.handle("settings.reset")
        self.assertTrue(self.store.is_default("trackball.invert"))
        self.assertFalse(self.store.is_default("trackball.vertical"))
        self.layer.handle("settings.reset_group")
        self.assertEqual(self.store.changed_count("trackball"), 0)

    def test_an_action_row_runs_its_action(self):
        self.open_group()
        self.go("trackball.test")
        self.layer.handle("settings.activate")
        self.layer.handle("nav.right")                 # no value to change: nothing happens
        self.assertEqual(self.ran, ["trackball.test"])

    def test_escape_goes_back_then_closes(self):
        self.open_group()
        self.assertIsNone(self.layer.handle("nav.cancel"))
        self.assertIsNone(self.layer.group)
        self.assertEqual(self.layer.handle("nav.cancel"), CLOSE)

    def test_notes_explain_the_selection(self):
        for _ in range(40):                                           # on the group row: its intro is shown
            if self.layer._entries()[self.layer._current()[0]][0].label == "Trackball":
                break
            self.layer.handle("nav.down")
        self.assertIn("move the focus", self.layer._notes()[0])      # the group's intro
        self.open_group()
        self.go("trackball.vertical")
        help_, second = self.layer._notes()
        self.assertEqual(help_, "What vertical rolling does in a list or grid.")
        self.assertTrue(second.startswith("Move the focus:"))
        self.store.set("trackball.vertical", "page")
        self.assertIn("Default: Move the focus", self.layer._notes()[1])
        self.go("trackball.dead_zone")
        self.assertEqual(self.layer._notes()[1], "From 0 to 40 counts")

    def test_value_texts(self):
        by_key = REGISTRY.settings
        self.assertEqual(value_text(by_key["trackball.enabled"], True), "On")
        self.assertEqual(value_text(by_key["trackball.enabled"], False), "Off")
        self.assertEqual(value_text(by_key["trackball.sensitivity"], "very_high"), "Very high")
        self.assertEqual(value_text(by_key["trackball.dead_zone"], 6), "6 counts")

    def test_modified_values_are_marked(self):
        self.open_group()
        flags = {r.label: r.customized for r, _, _ in self.layer._entries()}
        self.assertFalse(any(flags.values()))
        self.store.set("trackball.invert", True)
        self.assertTrue({r.label: r.customized for r, _, _ in self.layer._entries()}["Reverse the direction"])
        self.layer.handle("nav.cancel")
        group_row = next(r for r, _, _ in self.layer._entries() if r.label == "Trackball")
        self.assertEqual(group_row.keys, "1 changed")

    def test_draws_with_every_skin_and_size(self):
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (800, 480, 160), (320, 240, 96)):
                    p = Painter(pygame.Surface((w, h)), make_skin(key, variant), make_metrics(w, h, ppi))
                    layer = SettingsLayer(SettingsStore(None))
                    layer.draw(p)
                    layer.handle("settings.activate")
                    layer.draw(p)
                    for _ in range(12):
                        layer.handle("nav.down")
                    layer.draw(p)

    def test_the_test_screen_shows_live_numbers_and_clears(self):
        store = SettingsStore(None)
        ball = TrackballInput(store, FakeReader([(1.0, 3, -7)]))
        layer = trackball_test_layer(ball)
        ball.poll()
        rows = layer._rows()
        self.assertEqual(rows[0].hint, "fake")
        self.assertEqual(rows[1].hint, "x +3   y -7")
        self.assertTrue(layer.live)
        layer.handle("ui.confirm")
        self.assertEqual(layer._rows()[1].hint, "x +0   y +0")
        self.assertEqual(layer.handle("nav.cancel"), CLOSE)
        p = Painter(pygame.Surface((1280, 720)), make_skin("silkscreen"), make_metrics(1280, 720, 295))
        layer.draw(p)


# ---------------------------------------------------------------- the explorer
class ExplorerBallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        (self.home / "sub").mkdir(parents=True)
        for i in range(60):
            (self.home / f"file{i:02d}.txt").write_text("x")
        self.screen = pygame.display.set_mode((1280, 720))
        self.app = App(self.screen, start_dir=str(self.home / "sub"), cfg_dir=self.root / "c", shared_dir=self.root / "s", ppi=295)
        self.app.browser._go(str(self.home))
        for k, v in (("dead_zone", 0), ("typing_guard", 0), ("acceleration", "off"), ("axis_lock", False)):
            self.app.settings_store.set("trackball." + k, v)

    def roll(self, dx, dy, t=1.0):
        self.app.on_ball(self.app.ball.feed(dx, dy, now=t))
        self.app.draw()

    def test_default_rolling_moves_the_focus_like_the_arrow_keys(self):
        self.roll(0, 40)
        self.assertEqual(self.app.browser.cursor, 1)
        self.roll(0, 120, t=3.0)
        self.assertEqual(self.app.browser.cursor, 4)
        self.roll(0, -40, t=5.0)
        self.assertEqual(self.app.browser.cursor, 3)

    def test_scroll_mode_scrolls_the_view_and_the_cursor_only_follows_when_it_must(self):
        self.app.settings_store.set("trackball.vertical", "scroll")
        self.app.draw()
        rows = self.app.viewport().rows
        self.roll(0, 40 * 2)
        self.assertEqual(self.app.browser.top, 2)
        self.assertEqual(self.app.browser.cursor, 2)               # pushed out of the view by two rows
        self.roll(0, 40, t=3.0)
        self.assertEqual((self.app.browser.top, self.app.browser.cursor), (3, 3))
        self.roll(0, -40 * 3, t=5.0)
        self.assertEqual(self.app.browser.top, 0)
        self.assertLess(self.app.browser.cursor, rows)

    def test_page_mode_turns_pages(self):
        self.app.settings_store.set("trackball.vertical", "page")
        rows = self.app.viewport().rows
        self.roll(0, 160)
        self.assertEqual(self.app.browser.cursor, rows)

    def test_horizontal_rolling_is_ignored_unless_enabled(self):
        self.app.browser.handle("nav.down")          # off the "sub" folder row
        before = self.app.browser.path
        self.roll(200, 0)
        self.assertEqual(self.app.browser.path, before)
        self.app.settings_store.set("trackball.horizontal", "focus")
        self.roll(-200, 0, t=3.0)                    # Left = parent folder in a list
        self.assertNotEqual(self.app.browser.path, before)

    def test_off_and_reversed(self):
        self.app.settings_store.set("trackball.enabled", False)
        self.roll(0, 400)
        self.assertEqual(self.app.browser.cursor, 0)
        self.app.settings_store.set("trackball.enabled", True)
        self.app.settings_store.set("trackball.invert", True)
        self.roll(0, 80, t=3.0)
        self.assertEqual(self.app.browser.cursor, 0)   # reversed: rolling toward you goes up, and we are at the top
        self.roll(0, -80, t=5.0)
        self.assertEqual(self.app.browser.cursor, 2)

    def test_the_wheel_scrolls(self):
        self.app.draw()
        self.app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1))
        self.app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-1))
        self.assertEqual(self.app.browser.top, 2)
        self.app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1))
        self.assertEqual(self.app.browser.top, 1)

    def test_ball_chords_are_remappable_like_any_key(self):
        self.app.keymap.set_keys("select.toggle", ["ball+down"], steal=True)
        self.roll(0, 40)
        self.assertEqual(len(self.app.browser.selected), 1)

    def test_the_ball_can_be_bound_in_the_shortcut_editor(self):
        self.app.on_chord("ctrl+k")
        editor = self.app.layers[-1]
        ids = [a.id for a in editor.editor.actions]
        editor.editor.cursor = ids.index("file.copy")
        self.app.on_chord("enter")
        self.assertTrue(editor.wants_raw_keys)
        self.roll(0, 40)                              # the ball is read raw while capturing
        self.assertEqual(self.app.keymap.keys_for("file.copy"), ("ball+down",))

    def test_the_ball_drives_menus_and_help_too(self):
        self.app.on_chord("tab")
        self.roll(0, 80)
        self.assertEqual(self.app.layers[-1].cursor, 2)
        self.app.on_chord("escape")
        self.app.on_chord("shift+/")
        self.app.draw()                               # the help learns how many lines fit
        self.roll(0, 40 * 3, t=3.0)
        self.assertEqual(self.app.layers[-1].top, 3)  # the help has no cursor: the ball scrolls the page

    def test_settings_from_the_menu_and_the_key(self):
        self.app.on_chord("ctrl+,")
        self.assertIsInstance(self.app.layers[-1], SettingsLayer)
        enter(self.app.layers[-1], "Trackball")       # the group sits under "Controls", not first in the list
        self.app.on_chord("down")                     # "Active"
        self.app.on_chord("right")
        self.assertEqual(self.app.settings_store.get("trackball.activation"), "shift")
        self.assertIn('"trackball.activation": "shift"', (self.root / "s" / "settings.json").read_text())
        self.app.draw()
        self.app.on_chord("ctrl+,")
        self.assertEqual(self.app.layers, [])
        self.app.on_chord("tab")
        labels = [i.label for i in self.app.layers[-1].items]
        self.assertIn("Settings…", labels)

    def test_the_test_screen_is_reachable_and_redraws_by_itself(self):
        self.app.on_chord("ctrl+,")
        enter(self.app.layers[-1], "Trackball")
        for _ in range(40):   # bounded: a missing row must fail, not hang
            if self.app.layers[-1]._current()[1].key == "trackball.test":
                break
            self.app.on_chord("down")
        else:
            self.fail("the trackball test row is not reachable")
        self.app.on_chord("enter")
        self.assertTrue(self.app.layers[-1].live)
        self.roll(0, 40)
        self.app.draw()
        self.assertEqual(self.app.ball.engine.stats.total_y, 40)

    def test_events_during_a_text_capture_do_not_leak_into_the_browser(self):
        self.app.on_chord("tab")
        self.roll(0, 40)
        self.assertEqual(self.app.browser.cursor, 0)

    def test_route_ball_steps_caps_repeats_and_ignores_unbound_chords(self):
        calls = []
        keymap = self.app.keymap
        self.assertTrue(route_ball_steps([BallStep("ball+down", 500)], keymap, "browser", None, calls.append))
        self.assertEqual(len(calls), 12)
        self.assertFalse(route_ball_steps([BallStep("ball+pagedown", 1)], keymap, "viewer", None, calls.append))


# ---------------------------------------------------------------- the launcher
class LauncherBallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        r = self.root = Path(tmp.name)
        (r / "apps").mkdir()
        for i in range(30):
            (r / "apps" / f"App{i:02d}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName=App{i:02d}\nExec=sh\n")
        paths = Paths(conf=r / "c", state=r / "st.json", pad=r / "p.json", pad_state=r / "kurokkuwa-pad", vt=1, registry=r / "reg",
                      mainpid=r / "pid", keymap=r / "k.json", shared=r / "sh", app_dirs=(str(r / "apps"),))
        self.app = LauncherApp(pygame.display.set_mode((1280, 720)), paths, windows=FakeWindows(), popen=FakeProc, ppi=295)
        for k, v in (("dead_zone", 0), ("typing_guard", 0), ("acceleration", "off"), ("axis_lock", False)):
            self.app.settings_store.set("trackball." + k, v)

    def roll(self, dx, dy, t=1.0):
        self.app.on_ball(self.app.ball.feed(dx, dy, now=t))
        self.app.draw()

    def test_vertical_rolling_moves_by_rows_of_the_grid(self):
        cols = self.app.viewport().columns
        self.roll(0, 40)
        self.assertEqual(self.app.home.selected, cols)

    def test_horizontal_rolling_moves_along_the_row_when_enabled(self):
        self.roll(80, 0)
        self.assertEqual(self.app.home.selected, 0)
        self.app.settings_store.set("trackball.horizontal", "focus")
        self.roll(80, 0, t=3.0)
        self.assertEqual(self.app.home.selected, 2)

    def test_scroll_mode_and_the_wheel(self):
        self.app.settings_store.set("trackball.vertical", "scroll")
        self.roll(0, 40)
        self.assertEqual(self.app.home.top, 1)
        self.app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1))
        self.assertEqual(self.app.home.top, 0)
        self.app.draw()
        self.assertLess(self.app.home.selected // self.app.viewport().columns, self.app.viewport().rows)

    def test_settings_and_test_screen_are_reachable(self):
        self.app.on_chord("tab")
        menu = self.app.layers[-1]
        menu.cursor = [i.label for i in menu.items].index("Settings…")
        self.app.on_chord("enter")
        self.assertIsInstance(self.app.layers[-1], SettingsLayer)
        self.app.draw()


if __name__ == "__main__":
    unittest.main()
