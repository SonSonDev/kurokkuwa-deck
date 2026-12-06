"""The launcher application driven headless, with fake windows and processes (no compositor, no real apps)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from test_launcher_logic import FakeProc, FakeWindows
from kurokkuwa_launcher.actions import ACTIONS, CONTEXTS, INTENDED_SHADOWS
from kurokkuwa_launcher.app import LauncherApp
from kurokkuwa_launcher.pad import PadStore
from kurokkuwa_launcher.paths import Paths
from kurokkuwa_core.keymap import Keymap
from kurokkuwa_ui.layers import HelpLayer, MenuLayer


class LauncherAppTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        r = self.root = Path(tmp.name)
        (r / "apps").mkdir()
        for name, exe in (("Alpha", "sh"), ("Beta", "sh"), ("Gamma", "sh"), ("Delta", "sh"), ("Ghost", "no-such-binary-xyz"), ("Quiet", "sh")):
            (r / "apps" / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec={exe}\n")
        (r / "launcher.conf").write_text("hide = Quiet\nraw = Delta\n")
        self.paths = Paths(conf=r / "launcher.conf", state=r / "state.json", pad=r / "pad.json", pad_state=r / "kurokkuwa-pad", vt=1,
                           registry=r / "reg.json", mainpid=r / "pid", keymap=r / "keymap.json",
                           shared=r / "shared", app_dirs=(str(r / "apps"),))
        self.screen = pygame.display.set_mode((1280, 720))
        self.win = FakeWindows()
        self.app = self.make()

    def make(self, **kw):
        return LauncherApp(self.screen, self.paths, windows=self.win, popen=FakeProc, ppi=295, **kw)

    def press(self, *chords):
        for c in chords:
            self.app.on_chord(c)
        self.app.draw()  # every state must also render

    def names(self):
        return [a.name for a in self.app.home.apps]

    def test_grid_content_and_specials(self):
        self.assertEqual(self.names(), ["Alpha", "Beta", "Delta", "Gamma", "Hidden", "Quit"])  # Ghost (missing) and Quiet (conf) are hidden
        self.assertEqual([a.name for a in self.app.home.hidden_apps], ["Ghost", "Quiet"])

    def test_navigation_and_launch(self):
        self.press("right", "enter")
        self.assertEqual(self.app.running.entries[0].name, "Beta")
        self.assertEqual(self.app.running.entries[0].proc.argv, ["sh"])
        self.assertEqual(json.loads(self.paths.state.read_text())["usage"], {"Beta": 1})

    def test_repeated_enter_does_not_start_twice_and_a_visible_app_is_resumed(self):
        self.press("enter", "enter")
        self.assertEqual(len(self.app.running.entries), 1)
        self.win.wins.append(("alpha-app", "Alpha"))
        self.app.running.refresh()
        self.press("enter")
        self.assertEqual(len(self.app.running.entries), 1)
        self.assertEqual(self.win.calls[-1], ("focus", "app_id:alpha-app"))

    def test_quit_asks_first_and_staying_keeps_the_launcher_running(self):
        self.press("end", "enter")                     # the Quit entry
        self.assertTrue(self.app.running_flag)
        self.assertEqual(len(self.app.layers), 1)      # a question, not an exit
        self.press("enter")                            # the focus starts on the safe choice: stay
        self.assertTrue(self.app.running_flag)
        self.assertEqual(self.app.layers, [])

    def test_quit_confirmed_with_ctrl_q_and_the_entry(self):
        self.press("end", "enter", "down", "enter")
        self.assertFalse(self.app.running_flag)
        app = self.make()
        app.on_chord("ctrl+q")
        self.assertTrue(app.running_flag)
        app.on_chord("down")
        app.on_chord("enter")
        self.assertFalse(app.running_flag)

    def test_a_second_close_request_while_asking_quits_at_once(self):
        self.app.handle_event(pygame.event.Event(pygame.QUIT))
        self.assertTrue(self.app.running_flag)
        self.app.handle_event(pygame.event.Event(pygame.QUIT))        # the compositor insists (shutdown, display gone)
        self.assertFalse(self.app.running_flag)

    def test_the_question_can_be_turned_off(self):
        self.app.settings_store.set("launcher.confirm_quit", False)
        self.app.on_chord("ctrl+q")
        self.assertFalse(self.app.running_flag)

    def test_hide_and_restore_through_the_hidden_screen(self):
        self.press("h")
        self.assertNotIn("Alpha", self.names())
        self.assertEqual(json.loads(self.paths.state.read_text())["hidden"], ["Alpha"])
        self.press("end", "left", "enter")        # the Hidden entry (just before Quit)
        self.assertEqual(self.app.layers[-1].context, "hidden")
        self.press("tab")                          # restore the first hidden app (Alpha)
        self.assertIn("Alpha", self.names())
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_hidden_screen_opens_an_app(self):
        self.press("end", "left", "enter", "down", "enter")   # Ghost is missing: second row is Quiet
        self.assertEqual(self.app.layers, [])
        self.assertEqual(self.app.running.entries[0].name, "Quiet")

    def test_failed_launch_offers_to_hide_it(self):
        self.press("enter")
        self.app.running.entries[0].proc.returncode = 1
        self.app.running.entries[0].t0 -= 10
        self.app.poll()
        self.assertIn("did not open", self.app._toast)
        self.press("h")
        self.assertNotIn("Alpha", self.names())

    def test_moving_an_icon(self):
        self.press("m", "right", "right")
        self.assertEqual(self.names()[:3], ["Beta", "Delta", "Alpha"])
        self.press("enter")
        self.assertFalse(self.app.home.moving)
        self.assertEqual(json.loads(self.paths.state.read_text())["order"][:3], ["Beta", "Delta", "Alpha"])
        self.assertEqual(json.loads(self.paths.state.read_text())["sort"], "custom")

    def test_recents_layer_resume_close_and_close_all(self):
        self.press("enter", "right", "enter")
        for n in ("Alpha", "Beta"):
            self.win.wins.append((n.lower(), n))
        self.app.running.refresh()
        self.press("r")
        self.assertEqual(self.app.layers[-1].context, "recents")
        self.press("tab")                         # Tab closes the selected app here, it does not open the menu
        self.assertTrue(self.app.running.entries[0].closing)
        self.press("down", "down", "enter")       # "Close all"
        self.assertTrue(all(e.closing for e in self.app.running.entries))
        self.press("r")
        self.assertEqual(self.app.layers, [])

    def test_settings_menu_and_its_submenus(self):
        self.press("tab")
        menu = self.app.layers[-1]
        self.assertIsInstance(menu, MenuLayer)
        menu.cursor = [i.label for i in menu.items].index("Sort…")
        self.press("enter")
        self.assertEqual(self.app.layers[-1].title, "Sort by")
        self.app.layers[-1].cursor = 2
        self.press("enter")
        self.assertEqual(self.app.state.sort, "usage")
        self.assertEqual(json.loads(self.paths.state.read_text())["sort"], "usage")
        self.press("tab")
        labels = [i.label for i in self.app.layers[-1].items]
        self.assertEqual(labels[-1], "Settings…")                       # the one way to everything that persists
        for moved in ("Appearance…", "Gamepad…", "Reset the order", "Customize shortcuts…"):
            self.assertNotIn(moved, labels)

    def test_what_left_the_menu_runs_from_the_settings(self):
        self.assertNotIn("home.reset_order", self.app.settings_actions())       # nothing to reset yet
        self.app._set_sort("usage")
        self.app.settings_actions()["home.reset_order"]()
        self.assertEqual(self.app.state.sort, "az")
        self.app.settings_actions()["home.pad"]()
        self.assertEqual(len(self.app.layers), 1)

    def test_the_old_state_value_is_taken_over(self):
        self.app.state.bg_max = 6
        self.app._save_state()
        again = self.make()
        self.assertEqual(again.state.bg_max, 6)
        self.assertEqual(again.settings_store.get("launcher.background"), "6")

    def test_the_settings_screen_changes_the_limit_and_the_state_file(self):
        self.app.settings_store.set("launcher.background", "8")
        self.assertEqual(self.app.state.bg_max, 8)
        self.assertEqual(json.loads(self.paths.state.read_text())["bg_max"], 8)
        self.assertEqual(self.make().state.bg_max, 8)

    def test_the_menu_writes_the_setting(self):
        self.app.settings_store.set("launcher.background", "3")
        self.assertEqual(self.app.state.bg_max, 3)
        self.app.settings_store.set("launcher.background", "4")  # back to the default: still 4 at the next start
        self.assertEqual(self.make().state.bg_max, 4)

    def test_background_limit_is_applied(self):
        self.app.state.bg_max = 2
        for _ in range(3):
            self.press("enter", "right")
        self.assertEqual(sum(1 for e in self.app.running.entries if not e.closing), 2)

    def test_appearance_is_shared_and_saved(self):
        self.press("ctrl+shift+t")
        saved = json.loads((self.paths.shared / "appearance.json").read_text())
        self.assertEqual((saved["skin"], saved["variant"]), (self.app.skin.key, self.app.skin.variant))
        self.press("alt+right", "alt+left")
        self.press("ctrl+t")
        menu = self.app.layers[-1]
        menu.cursor = next(i for i, it in enumerate(menu.items) if it.label.startswith("Swiss · dark"))
        self.press("enter")
        self.assertEqual((self.app.skin.key, self.app.skin.variant), ("swiss", "dark"))
        self.press("down", "enter")   # still fully usable after the swap

    def open_the_other_apps_view(self):
        self.press("g")
        layer = self.app.layers[-1]
        self.press("enter")                         # the list of views, on the selected app
        layer.cursor = 1
        self.press("enter")                         # "Other apps"
        self.assertEqual(layer._rows()[0].hint, "Other apps")
        return layer

    def test_pad_screen_edits_the_profile_and_applies_it(self):
        layer = self.open_the_other_apps_view()
        self.assertEqual(layer.context, "pad")
        self.press("down", "down", "enter")        # row "A" of the default profile: opens the preset list
        self.assertEqual(layer.cursor, 2)           # on the current binding (Enter)
        layer.cursor = 4                            # Tab
        self.press("enter")
        self.assertEqual(self.app.pad.store.profiles["default"]["base"]["A"], "KEY_TAB")
        self.assertEqual(layer.cursor, 2)           # back on the row we edited
        self.press("delete")
        self.assertNotIn("A", self.app.pad.store.profiles["default"]["base"])
        self.press("up", "up", "left")             # profile: default -> launcher
        self.assertEqual(self.app.layers[-1]._rows()[0].hint, "Launcher")
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_pad_capture_reads_keys_raw_and_a_lone_modifier_on_release(self):
        layer = self.open_the_other_apps_view()
        self.press("down", "down", "enter")
        layer.cursor = 1
        self.press("enter")                         # "Capture a key…"
        self.assertTrue(layer.wants_raw_keys)
        ev = lambda t, k, m=0: pygame.event.Event(t, key=k, mod=m, unicode="")
        self.app.handle_event(ev(pygame.KEYDOWN, pygame.K_LCTRL, pygame.KMOD_LCTRL))
        self.app.handle_event(ev(pygame.KEYDOWN, pygame.K_c, pygame.KMOD_LCTRL))   # Ctrl+C, not Ctrl alone
        self.app.handle_event(ev(pygame.KEYUP, pygame.K_LCTRL))
        self.assertEqual(self.app.pad.store.profiles["default"]["base"]["A"], "KEY_LEFTCTRL+KEY_C")
        self.press("enter")
        layer.cursor = 1
        self.press("enter")
        self.app.handle_event(ev(pygame.KEYDOWN, pygame.K_LSHIFT, pygame.KMOD_LSHIFT))
        self.app.handle_event(ev(pygame.KEYUP, pygame.K_LSHIFT))
        self.assertEqual(self.app.pad.store.profiles["default"]["base"]["A"], "KEY_LEFTSHIFT")

    def state(self):
        """What the gamepad service is told for this home's console."""
        return json.loads((self.paths.pad_state / "vt1.json").read_text())

    def test_gamepad_mapping_follows_the_window_in_front(self):
        self.app.focused = False
        self.press("enter")                                # Alpha, then Delta (an emulator: "raw"), one at a time
        self.win.wins.append(("alpha", "Alpha"))
        self.app.running.refresh()
        self.press("right", "right", "enter")
        self.win.wins.append(("delta", "Delta"))
        self.app.running.refresh()
        self.app.poll()
        self.assertEqual(self.app.pad.context, "default")   # no window in front: the other apps' profile
        self.win.active = "delta"
        self.app.poll()
        self.assertEqual((self.state()["context"], self.state()["raw"]), ("app:Delta", True))
        self.app.focused, self.win.active = True, None     # back home: the compositor has no other window in front
        self.app.poll()
        self.assertEqual((self.state()["context"], self.state()["raw"]), ("launcher", False))
        self.assertEqual(self.state()["profile"], self.app.pad.store.profile_for("launcher"))
        self.assertEqual((self.state()["vt"], self.state()["pid"]), (1, os.getpid()))

    def test_a_window_the_launcher_did_not_start_gets_the_profile_of_its_family(self):
        self.app.focused = False
        for app_id, family in (("firefox", "default"), ("lxterminal", "terminal"), ("kurokkuwa-comics", "kurokkuwa")):
            self.win.wins.append((app_id, app_id))
            self.win.active = app_id
            self.app.poll()
            self.assertEqual((self.app.pad.context, self.state()["profile"]), (family, self.app.pad.store.profile_for(family)), app_id)

    def test_a_window_in_front_counts_even_if_the_launcher_was_not_told_it_lost_the_focus(self):
        self.win.wins += [("lxterminal", "shell"), ("launcher-ui", "Launcher")]
        self.win.active = "lxterminal"
        self.app.poll()
        self.assertEqual(self.app.pad.context, "terminal")
        self.win.active = "launcher-ui"
        self.app.poll()
        self.assertEqual(self.app.pad.context, "launcher")

    def test_in_a_picker_start_confirms_the_choice_instead_of_going_home(self):
        self.app.focused = False
        self.win.wins.append(("kurokkuwa-picker", "Choose"))
        self.win.active = "kurokkuwa-picker"
        self.app.poll()
        base = self.state()["profile"]["base"]
        self.assertEqual((self.state()["context"], base["START"], base["A"]), ("picker", "KEY_LEFTCTRL+KEY_ENTER", "KEY_ENTER"))

    def test_a_browser_gets_no_keys_on_its_clicks(self):
        self.app.focused = False
        self.win.wins.append(("firefox", "Mozilla Firefox"))
        self.win.active = "firefox"
        self.app.poll()
        self.assertFalse({"L", "R"} & set(self.state()["profile"]["base"]))

    def test_the_launchers_buttons_stop_at_once_when_it_loses_the_focus(self):
        self.app.poll()
        self.assertEqual(self.app.pad.context, "launcher")
        self.app.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        self.assertEqual(self.state()["profile"], self.app.pad.store.profile_for("default"))      # no waiting for the next poll
        self.app.handle_event(pygame.event.Event(pygame.WINDOWFOCUSGAINED))
        self.assertEqual(self.state()["profile"], self.app.pad.store.profile_for("launcher"))

    def test_a_profile_saved_by_another_home_is_applied_here_too(self):
        self.app.poll()
        other = PadStore(self.paths.pad)
        other.set_binding("launcher", "Y", "base", "KEY_F9")
        self.app.poll()
        self.assertEqual(self.state()["profile"]["base"]["Y"], "KEY_F9")

    def test_leaving_removes_this_console_s_files_and_no_other(self):
        from kurokkuwa_launcher.session import leave, write_pids
        self.app.poll()
        other = self.paths.pad_state / "vt2.json"
        other.write_text("{}")
        write_pids(self.paths)
        leave(self.paths)
        self.assertFalse((self.paths.pad_state / "vt1.json").exists())
        self.assertFalse(self.paths.mainpid.exists())
        self.assertTrue(other.exists())

    def test_the_buttons_screen_works_with_the_factory_buttons(self):
        self.app.pad.store.set_binding("launcher", "A", "base", "")             # the user unbound "confirm"
        self.app.run_action("home.pad")
        self.app.poll()
        self.assertEqual(self.state()["profile"]["base"]["A"], "KEY_ENTER")
        self.press("escape")
        self.app.poll()
        self.assertNotIn("A", self.state()["profile"]["base"])

    def test_go_home_closes_everything(self):
        self.press("tab", "m")
        self.app.go_home()
        self.assertEqual((self.app.layers, self.app.home.moving), ([], False))

    def test_help_lists_the_launcher_shortcuts(self):
        self.press("shift+/")
        layer = self.app.layers[-1]
        self.assertIsInstance(layer, HelpLayer)
        labels = [r.label for r in layer.rows]
        self.assertIn("Recent apps", labels)
        self.assertIn("Home", labels)  # the group title

    def test_shortcuts_are_remappable_and_saved(self):
        self.press("ctrl+k")
        ed = self.app.layers[-1].editor
        ed.cursor = [a.id for a in ed.actions].index("home.hide")
        self.press("enter", "f9")
        self.press("escape", "f9")
        self.assertNotIn("Alpha", self.names())
        self.assertEqual(json.loads(self.paths.keymap.read_text())["bindings"]["home.hide"], ["f9"])
        self.assertEqual(self.make().keymap.resolve("home", "f9"), "home.hide")

    def test_renders_at_every_size_with_every_skin(self):
        from kurokkuwa_ui.skin import skin_class, skin_keys
        for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (800, 480, 160), (1920, 1080, 96), (320, 240, 96)):
            screen = pygame.display.set_mode((w, h))
            for key in skin_keys():
                app = LauncherApp(screen, self.paths, windows=self.win, popen=FakeProc, ppi=ppi)
                for variant in skin_class(key).variants:
                    app._set_look(key, variant)
                    for chords in ([], ["tab"], ["escape", "g"], ["escape", "r"], ["escape", "shift+/"], ["escape", "ctrl+k"], ["escape", "m"]):
                        for c in chords:
                            app.on_chord(c)
                        app.draw()
                        app.layers.clear()
                        app.home.stop_moving()

    def test_a_missing_icon_theme_or_wlrctl_never_breaks_drawing(self):
        self.win.wins = None
        self.app.poll()
        self.press("enter")
        self.app.draw()

    def test_defaults_have_no_unintended_shadowing(self):
        km = Keymap(ACTIONS, CONTEXTS)
        found = set()
        for a in ACTIONS:
            for k in a.keys:
                for c in km.conflicts_for(a.id, k):
                    found.add((a.id, c.action_id))
                    self.assertEqual(c.kind, "shadow", f"{a.id} and {c.action_id} both use {k} in the same context")
        self.assertEqual({p for p in found if p[0] in {x[0] for x in INTENDED_SHADOWS}}, INTENDED_SHADOWS)
        self.assertEqual(found, INTENDED_SHADOWS | {(b, a) for a, b in INTENDED_SHADOWS})


if __name__ == "__main__":
    unittest.main()
