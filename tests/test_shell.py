"""What the apps share through AppShell, tested on a bare subclass (no window of any app)."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core.actions import Action, Context
from kurokkuwa_core.appearance import Appearance
from kurokkuwa_core.keymap import Keymap
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_ui.layers import MenuLayer
from kurokkuwa_ui.layerstack import LayerStack
from kurokkuwa_ui.shell import SCALE_MAX, SCALE_MIN, AppShell
from kurokkuwa_ui.skin import skin_class, skin_keys


CONTEXTS = {"global": Context(None, "App"), "screen": Context("global", "Screen")}
ACTIONS = (Action("s.open", "Open", "screen", ("enter",)), Action("s.up", "Up", "screen", ("wheel+up",)),
           Action("g.help", "Help", "global", ("f1",)))


class Capturing:
    """A layer that reads keys itself, like the shortcut editor while it captures."""
    context, wants_raw_keys, accepts_text, closed = "screen", True, True, False

    def __init__(self):
        self.chords, self.typed = [], []

    def raw_chord(self, chord):
        self.chords.append(chord)

    def type_text(self, text):
        self.typed.append(text)

    def handle(self, action):
        return None

    def draw(self, p):
        pass


class Bare(AppShell):
    context = "screen"

    def __init__(self, folder: Path):
        pygame.display.init()
        self.screen = pygame.display.set_mode((800, 480))
        self.ppi = 160
        self.appearance = Appearance()
        self.shared_dir = folder
        self.keymap_path = folder / "keymap.json"
        self.use_default_keys = False
        self.keymap = Keymap(ACTIONS, CONTEXTS)
        self.layers = LayerStack()
        self.ran = []
        self._apply_appearance()

    def run_action(self, action):
        self.ran.append(action)


class ShellTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.app = Bare(self.dir)

    def test_the_skin_and_the_metrics_follow_the_appearance_and_the_window(self):
        before = self.app.metrics
        self.app.appearance.ui_scale = 1.5
        self.app._apply_appearance()
        self.assertNotEqual(self.app.metrics, before)
        self.assertEqual(self.app.skin.key, self.app.appearance.skin)

    def test_choosing_a_look_applies_saves_and_announces_it(self):
        keys = skin_keys()
        other = keys[-1] if keys[-1] != self.app.skin.key else keys[0]
        variant = next(iter(skin_class(other).variants))
        self.app._set_look(other, variant)
        self.assertEqual((self.app.skin.key, self.app.skin.variant), (other, variant))
        self.assertTrue((self.dir / "appearance.json").exists())
        self.assertIn(self.app.skin.label, self.app.current_toast())

    def test_a_failed_save_says_so_instead_of_raising(self):
        with mock.patch.object(Appearance, "save", side_effect=OSError("read-only")):
            self.app._save_appearance()
        self.assertIn("read-only", self.app.current_toast())

    def test_the_look_menu_lists_every_variant_with_the_current_one_checked_and_under_the_cursor(self):
        menu = self.app._look_menu()
        self.assertIsInstance(menu, MenuLayer)
        self.assertEqual(menu.key, "look")
        checked = [i for i, item in enumerate(menu.items) if item.checked]
        self.assertEqual(checked, [menu.cursor])

    def test_the_interface_size_steps_stays_in_bounds_and_is_saved(self):
        self.app.appearance.ui_scale = 1.0
        self.app.scale_ui("app.scale_up")
        self.assertEqual(self.app.appearance.ui_scale, 1.1)
        for _ in range(40):
            self.app.scale_ui("app.scale_up")
        self.assertEqual(self.app.appearance.ui_scale, SCALE_MAX)
        for _ in range(60):
            self.app.scale_ui("app.scale_down")
        self.assertEqual(self.app.appearance.ui_scale, SCALE_MIN)
        self.assertTrue((self.dir / "appearance.json").exists())

    def test_a_notice_lasts_its_time_then_goes(self):
        self.app.toast("hello")
        self.assertEqual(self.app.current_toast(), "hello")
        with mock.patch("kurokkuwa_ui.shell.time.monotonic", return_value=time.monotonic() + self.app.TOAST_SECONDS + 1):
            self.assertEqual(self.app.current_toast(), "")

    def test_an_app_can_keep_a_notice_longer(self):
        class Slow(Bare):
            TOAST_SECONDS = 15
        app = Slow(self.dir)
        app.toast("x")
        self.assertGreater(app._toast_until - time.monotonic(), 14)

    def test_shortcuts_are_saved_except_in_a_default_keys_recovery_run(self):
        km = mock.Mock(spec=Keymap)
        self.app._save_keymap(km)
        km.save.assert_called_once_with(self.dir / "keymap.json")
        km.reset_mock()
        self.app.use_default_keys = True
        self.app._save_keymap(km)
        km.save.assert_not_called()


def key(code, kind=pygame.KEYDOWN):
    return pygame.event.Event(kind, key=code, mod=0)


class EventTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Bare(Path(tmp.name))

    def test_a_key_press_runs_the_action_the_keymap_gives_it_in_the_current_context(self):
        self.app.handle_event(key(pygame.K_RETURN))
        self.assertEqual(self.app.ran, ["s.open"])

    def test_a_key_release_does_nothing(self):
        self.app.handle_event(key(pygame.K_RETURN, pygame.KEYUP))
        self.assertEqual(self.app.ran, [])

    def test_the_wheel_is_a_chord_like_any_other(self):
        self.app.handle_event(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=1))
        self.assertEqual(self.app.ran, ["s.up"])

    def test_closing_the_window_stops_the_app_unless_the_app_asks_first(self):
        self.app.handle_event(pygame.event.Event(pygame.QUIT))
        self.assertFalse(self.app.running)

        class Asking(Bare):
            def on_quit_request(self, reason=""):
                self.asked = reason
        asking = Asking(Path(tempfile.mkdtemp()))
        asking.handle_event(pygame.event.Event(pygame.QUIT))
        self.assertTrue(asking.asked and asking.running)
        self.assertIn("Alt+F4", asking.asked)                         # the reason reaches the app, for its log

    def test_resizing_the_window_rebuilds_the_metrics_for_the_new_size(self):
        before = self.app.metrics
        self.app.screen = pygame.display.set_mode((640, 400))
        self.app.handle_event(pygame.event.Event(pygame.VIDEORESIZE, w=640, h=400, size=(640, 400)))
        self.assertNotEqual(self.app.metrics, before)

    def test_a_capturing_layer_gets_the_keys_and_the_keymap_is_bypassed(self):
        layer = self.app.layers.push(Capturing())
        self.app.handle_event(key(pygame.K_RETURN))
        self.assertEqual((layer.chords, self.app.ran), (["enter"], []))

    def test_typed_text_goes_to_the_layer_that_edits_text(self):
        layer = self.app.layers.push(Capturing())
        self.app.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="é"))
        self.assertEqual(layer.typed, ["é"])
        self.app.layers.clear()
        self.app.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="x"))          # nobody edits: ignored

    def test_a_modifier_alone_counts_when_released_while_capturing_but_not_with_another_key(self):
        layer = self.app.layers.push(Capturing())
        self.app.handle_event(key(pygame.K_LCTRL))
        self.assertEqual(layer.chords, [])
        self.app.handle_event(key(pygame.K_LCTRL, pygame.KEYUP))
        self.assertEqual(layer.chords, ["ctrl"])
        self.app.handle_event(key(pygame.K_LCTRL))
        self.app.handle_event(key(pygame.K_c))                                        # Ctrl+C: the lone Ctrl is dropped
        self.app.handle_event(key(pygame.K_LCTRL, pygame.KEYUP))
        self.assertEqual(layer.chords, ["ctrl", "c"])

    def test_a_layer_that_ended_itself_on_a_raw_key_is_removed(self):
        layer = self.app.layers.push(Capturing())

        def end(chord):
            layer.closed = True
        layer.raw_chord = end
        self.app.handle_event(key(pygame.K_RETURN))
        self.assertEqual(self.app.layers, [])

    def test_the_trackball_notes_the_key_press_when_the_app_has_one(self):
        self.app.ball = mock.Mock()
        self.app.handle_event(key(pygame.K_RETURN))
        self.app.ball.note_key.assert_called_once()


class OpeningKeyTests(unittest.TestCase):
    """A key that opens a line to type in (`b`, `/`) must not leave its own letter in that line: SDL sends the key, then its character."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Bare(Path(tmp.name))
        self.capture = Capturing()
        self.app.run_action = lambda action: self.app.layers.append(self.capture)
        self.app.keymap.resolve = lambda context, chord: "s.open" if chord == "b" else None

    def press(self, ch):
        key = {"b": pygame.K_b, "c": pygame.K_c}[ch]
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=ch, scancode=0))
        self.app.handle_event(pygame.event.Event(pygame.TEXTINPUT, text=ch))

    def test_the_letter_of_the_opening_key_is_not_typed_but_the_next_ones_are(self):
        self.press("b")
        self.assertEqual(self.capture.typed, [])
        self.app.layers.clear()
        self.press("b")
        self.assertEqual(self.capture.typed, [])                         # the same key again opens it again
        self.capture.chords.clear()
        self.app.layers.append(self.capture)
        self.app.handle_event(pygame.event.Event(pygame.TEXTINPUT, text="b"))
        self.assertEqual(self.capture.typed, ["b"])                      # a letter typed later is kept, even the same one

    def test_a_layer_that_was_already_taking_text_gets_every_letter(self):
        self.app.layers.append(self.capture)
        self.press("c")
        self.assertEqual(self.capture.typed, ["c"])


class BallFollowTests(unittest.TestCase):
    """A layer with `ball_motion` follows the ball itself; any other layer gets steps through the keymap as before."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Bare(Path(tmp.name))
        store = SettingsStore(None)
        for k, v in (("dead_zone", 0), ("typing_guard", 0), ("acceleration", "off")):
            store.set("trackball." + k, v)
        from kurokkuwa_ui.trackball_input import TrackballInput
        self.app.ball = TrackballInput(store)
        self.got = []

        class Follower:
            context, wants_raw_keys, accepts_text, closed = "screen", False, False, False

            def ball_motion(inner, dx, dy, t):
                self.got.append((round(dx), round(dy)))

            def handle(self, action):
                return None

            def draw(self, p):
                pass
        self.follower = Follower()

    def test_the_top_layer_that_follows_the_ball_gets_counts_and_nothing_else_does(self):
        self.assertTrue(self.app._layer_follows_ball([(1.0, 0, 30)], frozenset()) is False)       # no layer: steps as usual
        self.app.layers.append(self.follower)
        self.assertTrue(self.app._layer_follows_ball([(1.0, 0, 30)], frozenset()))
        self.assertEqual(self.got, [(0, 30)])
        self.app.layers.append(MenuLayer("m", []))                                                # a menu above: steps again
        self.assertFalse(self.app._layer_follows_ball([(2.0, 0, 30)], frozenset()))

    def test_a_layer_that_reads_keys_never_follows_and_the_ball_setting_off_gives_it_nothing(self):
        self.follower.wants_raw_keys = True
        self.app.layers.append(self.follower)
        self.assertFalse(self.app._layer_follows_ball([(1.0, 0, 30)], frozenset()))
        self.follower.wants_raw_keys = False
        self.app.ball.engine.config = type(self.app.ball.engine.config)(enabled=False)
        self.assertTrue(self.app._layer_follows_ball([(2.0, 0, 30)], frozenset()))
        self.assertEqual(self.got, [])                                                            # taken, but the ball is off: nothing moved

    def test_the_shell_gives_every_ball_its_sink(self):
        self.assertEqual(self.app.ball.sink, self.app._layer_follows_ball)


class SharedActionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.app = Bare(Path(tmp.name))
        self.app.menus = []
        self.app._toggle_actions_menu = lambda: self.app.menus.append("actions")

    def names(self):
        return [type(layer).__name__ for layer in self.app.layers]

    def test_an_action_that_is_not_the_shells_is_left_to_the_app(self):
        self.assertFalse(self.app.run_shell_action("s.open"))
        self.assertEqual(self.app.layers, [])

    def test_quit_asks_the_app_with_a_reason(self):
        self.app.on_quit_request = mock.Mock()
        self.assertTrue(self.app.run_shell_action("app.quit"))
        self.app.on_quit_request.assert_called_once_with("app.quit action (Ctrl+Q)")

    def test_help_opens_then_closes_on_the_same_key(self):
        self.app.run_shell_action("app.help")
        self.assertEqual(self.names(), ["HelpLayer"])
        self.app.run_shell_action("app.help")
        self.assertEqual(self.app.layers, [])

    def test_the_menu_button_opens_the_apps_menu_only_with_no_screen_above(self):
        self.app.run_shell_action("app.menu")
        self.assertEqual(self.app.menus, ["actions"])
        self.app.layers.push(Capturing())                              # a screen that declares nothing: nothing opens
        self.app.run_shell_action("app.menu")
        self.assertEqual((self.names(), self.app.menus), (["Capturing"], ["actions"]))

    def test_a_screen_offers_the_actions_it_declares(self):
        layer = Capturing()
        layer.menu_sections = lambda: [("One", ["g.help", "no.such.action"]), ("Empty", [])]
        self.app.layers.push(layer)
        self.app.run_shell_action("app.menu")
        self.assertEqual([i.label for i in self.app.layers.top.items][:2], ["One", "Appearance…"])
        self.app.run_shell_action("app.menu")                          # the same button closes it
        self.assertEqual(self.names(), ["Capturing"])

    def test_the_look_menu_opens_once(self):
        self.app.run_shell_action("app.look")
        self.app.run_shell_action("app.look")
        self.assertEqual(self.names(), ["MenuLayer"])

    def test_the_settings_screen_toggles_when_the_app_has_settings_and_is_ignored_otherwise(self):
        self.assertFalse(self.app.run_shell_action("app.settings"))
        self.app.settings_store = SettingsStore(self.app.shared_dir / "settings.json")
        self.app._settings_action = lambda *_: None
        self.assertTrue(self.app.run_shell_action("app.settings"))
        self.assertEqual(self.names(), ["SettingsLayer"])
        self.app.run_shell_action("app.settings")
        self.assertEqual(self.app.layers, [])

    def test_the_shortcut_editor_opens_once(self):
        self.app.run_shell_action("app.keymap")
        self.app.run_shell_action("app.keymap")
        self.assertEqual(self.names(), ["KeymapLayer"])

    def test_the_theme_action_moves_to_the_next_variant_and_the_size_actions_change_the_scale(self):
        before = self.app.skin.variant
        self.app.run_shell_action("app.theme")
        self.assertGreater(len(self.app.skin.variants), 1)
        self.assertNotEqual(self.app.skin.variant, before)
        self.app.appearance.ui_scale = 1.0
        self.assertTrue(self.app.run_shell_action("app.scale_up"))
        self.assertEqual(self.app.appearance.ui_scale, 1.1)


if __name__ == "__main__":
    unittest.main()
