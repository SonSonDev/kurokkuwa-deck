import json
import os
import signal
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from zettai_launcher.desktop import AppEntry, command_missing, load_apps, load_conf, read_desktop
from zettai_launcher.pad import DEFAULT_PAD, PadStore, binding_label, chord_to_binding, write_map
from zettai_launcher.pad_editor import PadEditor
from zettai_launcher.running import Running
from zettai_launcher.state import LauncherState, load_state
from zettai_launcher.windows import Windows


class TmpCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)


class DesktopTests(TmpCase):
    def desktop(self, name, body):
        (self.root / name).write_text("[Desktop Entry]\n" + body)

    def test_reads_a_normal_entry_and_cleans_field_codes(self):
        self.desktop("a.desktop", "Type=Application\nName=Firefox\nExec=firefox %u --new\nIcon=firefox\n")
        e = read_desktop(str(self.root / "a.desktop"))
        self.assertEqual((e.name, e.command, e.icon, e.terminal), ("Firefox", "firefox  --new", "firefox", False))

    def test_entries_that_must_not_show(self):
        cases = {"nodisplay": "Type=Application\nName=X\nExec=x\nNoDisplay=true\n", "hidden": "Type=Application\nName=X\nExec=x\nHidden=true\n",
                 "link": "Type=Link\nName=X\nExec=x\n", "noexec": "Type=Application\nName=X\n",
                 "gnome": "Type=Application\nName=X\nExec=x\nOnlyShowIn=GNOME;\n"}
        for k, body in cases.items():
            self.desktop(k + ".desktop", body)
            self.assertIsNone(read_desktop(str(self.root / (k + ".desktop"))), k)
        self.desktop("lxde.desktop", "Type=Application\nName=X\nExec=x\nOnlyShowIn=LXDE;\n")
        self.assertIsNotNone(read_desktop(str(self.root / "lxde.desktop")))
        self.assertIsNone(read_desktop(str(self.root / "missing.desktop")))

    def test_terminal_flag_and_other_sections_ignored(self):
        (self.root / "t.desktop").write_text("[Desktop Entry]\nType=Application\nName=Htop\nExec=htop\nTerminal=true\n[Desktop Action x]\nName=Other\nExec=y\n")
        e = read_desktop(str(self.root / "t.desktop"))
        self.assertEqual((e.name, e.terminal), ("Htop", True))

    def test_command_missing(self):
        self.assertFalse(command_missing("sh -c true"))
        self.assertFalse(command_missing("env FOO=1 sh"))
        self.assertTrue(command_missing("definitely-not-installed-xyz --flag"))
        self.assertTrue(command_missing("/no/such/binary"))
        self.assertFalse(command_missing(""))
        self.assertFalse(command_missing("'unbalanced"))

    def test_conf_and_load_apps(self):
        (self.root / "apps").mkdir()
        for name, exe in (("keep", "sh"), ("conf", "sh"), ("gone", "nope-xyz")):
            (self.root / "apps" / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name.title()}\nExec={exe}\n")
        conf = self.root / "launcher.conf"
        conf.write_text("# comment\nhide = Conf\nraw = Keep\nadd = Notes | notes | icon | yes\nadd = Tool | sh\njunk line\n")
        c = load_conf(conf)
        self.assertEqual((c.hide, c.raw), ({"Conf"}, {"Keep"}))
        self.assertEqual(c.add[0], AppEntry("Notes", "notes", "icon", True))
        self.assertEqual(c.add[1], AppEntry("Tool", "sh", "", False))
        apps, hidden = load_apps(c, [str(self.root / "apps")])
        self.assertEqual([a.name for a in apps], ["Conf", "Gone", "Keep", "Notes", "Tool"])
        self.assertEqual(hidden["Conf"], "conf")
        self.assertEqual(hidden["Gone"], "missing")
        self.assertNotIn("Keep", hidden)

    def test_missing_conf_is_empty(self):
        c = load_conf(self.root / "nope")
        self.assertEqual((c.hide, c.raw, c.add), (set(), set(), []))


class StateTests(TmpCase):
    APPS = [AppEntry(n, "x") for n in ("Beta", "alpha", "Gamma")]

    def test_defaults_round_trip_and_unknown_keys_survive(self):
        path = self.root / "s.json"
        path.write_text(json.dumps({"theme": "nord", "cols": 5, "sort": "custom", "order": ["Gamma"], "bg_max": 6}))
        s = load_state(path)
        self.assertEqual((s.sort, s.order, s.bg_max), ("custom", ["Gamma"], 6))
        s.save(path)
        saved = json.loads(path.read_text())
        self.assertEqual((saved["theme"], saved["cols"], saved["sort"]), ("nord", 5, "custom"))  # the previous launcher can still read it

    def test_invalid_values(self):
        path = self.root / "s.json"
        path.write_text('{"sort": "x", "bg_max": 7, "order": 3, "usage": {"a": "b", "c": 2}, "hidden": [1, "ok"]}')
        s = load_state(path)
        self.assertEqual((s.sort, s.bg_max, s.order, s.usage, s.hidden), ("az", 4, [], {"c": 2}, ["ok"]))
        path.write_text("{")
        self.assertEqual(len(load_state(path).problems), 1)
        self.assertEqual(load_state(self.root / "none.json"), LauncherState())

    def test_arrange(self):
        s = LauncherState()
        self.assertEqual([a.name for a in s.arrange(self.APPS, has_hidden=False)], ["alpha", "Beta", "Gamma", "Quit"])
        self.assertEqual([a.special for a in s.arrange(self.APPS, has_hidden=True)][-2:], ["hidden", "quit"])
        s.sort, s.order = "custom", ["Gamma", "Beta"]
        self.assertEqual([a.name for a in s.arrange(self.APPS, has_hidden=False)][:3], ["Gamma", "Beta", "alpha"])
        s.sort, s.usage = "usage", {"Beta": 3, "Gamma": 3}
        self.assertEqual([a.name for a in s.arrange(self.APPS, has_hidden=False)][:3], ["Beta", "Gamma", "alpha"])

    def test_hide_and_restore_with_defaults(self):
        s, dh = LauncherState(), {"Conf": "conf", "Gone": "missing"}
        self.assertTrue(s.is_hidden("Conf", dh))
        self.assertIn("launcher.conf", s.hide_reason("Conf", dh))
        self.assertFalse(s.is_hidden("Free", dh))
        s.set_hidden("Free", True, dh)
        self.assertTrue(s.is_hidden("Free", dh))
        self.assertEqual(s.hide_reason("Free", dh), "hidden by you")
        s.set_hidden("Free", False, dh)
        self.assertFalse(s.is_hidden("Free", dh))
        s.set_hidden("Conf", False, dh)             # restored although hidden by default
        self.assertFalse(s.is_hidden("Conf", dh))
        s.set_hidden("Conf", True, dh)             # hidden again, this time by the user
        self.assertTrue(s.is_hidden("Conf", dh))
        self.assertEqual(s.hide_reason("Conf", dh), "hidden by you")
        self.assertEqual(s.hide_reason("Gone", dh), "command not found")

    def test_move_and_reset(self):
        s = LauncherState()
        s.move(["a", "b", "c"], "a", 2)
        self.assertEqual((s.order, s.sort), (["b", "c", "a"], "custom"))
        s.move(s.order, "b", -5)
        self.assertEqual(s.order, ["b", "c", "a"])
        s.record_use("a")
        s.reset_order()
        self.assertEqual((s.order, s.usage, s.sort), ([], {}, "az"))


class PadTests(TmpCase):
    def test_chord_to_binding(self):
        for chord, want in {"ctrl+c": "KEY_LEFTCTRL+KEY_C", "enter": "KEY_ENTER", "f5": "KEY_F5", "alt+left": "KEY_LEFTALT+KEY_LEFT",
                            "ctrl": "KEY_LEFTCTRL", "shift": "KEY_LEFTSHIFT", "ctrl+shift+a": "KEY_LEFTCTRL+KEY_LEFTSHIFT+KEY_A",
                            "pagedown": "KEY_PAGEDOWN", "5": "KEY_5", "ctrl+,": None, "f13": None, "ctrl+alt": None}.items():
            self.assertEqual(chord_to_binding(chord), want, chord)
        self.assertEqual(binding_label("KEY_LEFTCTRL+KEY_C"), "Ctrl+C")
        self.assertIn("Home", binding_label("KEY_LEFTCTRL+KEY_LEFTALT+KEY_H"))
        self.assertEqual(binding_label(""), "—")

    def test_every_button_has_a_valid_default_binding(self):
        from zettai_launcher.pad import BINDING_RE, BUTTONS
        for name, prof in DEFAULT_PAD.items():
            for button in ("L", "R", "SELECT", "START"):
                self.assertIn(button, BUTTONS)
                self.assertRegex(prof["base"][button], BINDING_RE, (name, button))
            self.assertEqual(prof["base"]["SELECT"], "KEY_F1")           # the shortcut help
            self.assertEqual(prof["base"]["START"], "KEY_PAUSE")         # play or pause

    def test_a_file_saved_before_select_start_l_r_existed_gets_them_once_and_keeps_the_user_s_choices(self):
        from zettai_launcher.pad import PAD_VERSION
        old = {"profiles": {"launcher": {"layer": None, "base": {"A": "KEY_ENTER", "B": "KEY_ESC", "Y": "KEY_F9", "L": "KEY_PAGEUP"},
                                         "layer_map": {}},
                            "default": {"layer": "X", "base": {"A": "KEY_ENTER", "B": "KEY_ESC", "X": "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H",
                                                               "Y": "KEY_TAB"}, "layer_map": {"A": "KEY_LEFTCTRL+KEY_C"}},
                            "app:Player": {"layer": None, "base": {"A": "KEY_SPACE"}, "layer_map": {}}}}
        path = self.root / "pad.json"
        path.write_text(json.dumps(old))                                         # no "version": the old format
        store = PadStore(path)
        launcher, default, player = (store.profiles[k]["base"] for k in ("launcher", "default", "app:Player"))
        self.assertEqual((launcher["START"], launcher["SELECT"]), ("KEY_PAUSE", "KEY_F1"))
        self.assertEqual(launcher["L"], "KEY_PAGEUP")                           # the user's own choice stays
        self.assertEqual(launcher["Y"], "KEY_F9")
        self.assertEqual((launcher["R"], default["L"], default["R"], default["START"]),
                         ("KEY_ESC", "KEY_ENTER", "KEY_ESC", "KEY_PAUSE"))               # one-hand use: L is A, R is B
        self.assertEqual(player["A"], "KEY_SPACE")                              # an app profile keeps what it had...
        self.assertEqual(player["START"], "KEY_PAUSE")                          # ...and gains the new buttons
        self.assertEqual(json.loads(path.read_text())["version"], PAD_VERSION)  # saved: it is done once

    def test_l_and_r_become_a_and_b_for_one_hand_use_unless_the_user_chose_otherwise(self):
        from zettai_launcher.pad import OLD_L, OLD_R, PAD_VERSION
        for name in ("launcher", "default"):
            self.assertEqual((DEFAULT_PAD[name]["base"]["L"], DEFAULT_PAD[name]["base"]["R"]), ("KEY_ENTER", "KEY_ESC"))
            self.assertEqual((DEFAULT_PAD[name]["base"]["L"], DEFAULT_PAD[name]["base"]["R"]),
                             (DEFAULT_PAD[name]["base"]["A"], DEFAULT_PAD[name]["base"]["B"]))
        path = self.root / "pad.json"
        path.write_text(json.dumps({"version": 2, "profiles": {
            "launcher": {"layer": None, "base": {"A": "KEY_ENTER", "B": "KEY_ESC", "L": OLD_L, "R": OLD_R}, "layer_map": {}},
            "default": {"layer": "X", "base": {"A": "KEY_ENTER", "L": "KEY_PAGEUP", "R": OLD_R}, "layer_map": {}},
            "app:Reader": {"layer": None, "base": {"L": OLD_L, "R": "KEY_SPACE"}, "layer_map": {}}}}))
        store = PadStore(path)
        base = lambda n: store.profiles[n]["base"]
        self.assertEqual((base("launcher")["L"], base("launcher")["R"]), ("KEY_ENTER", "KEY_ESC"))          # the old defaults move
        self.assertEqual((base("default")["L"], base("default")["R"]), ("KEY_PAGEUP", "KEY_ESC"))           # the user's PageUp stays
        self.assertEqual((base("app:Reader")["L"], base("app:Reader")["R"]), ("KEY_ENTER", "KEY_SPACE"))    # an app profile too
        self.assertEqual(json.loads(path.read_text())["version"], PAD_VERSION)
        again = PadStore(path)                                                                              # done once
        self.assertEqual(again.profiles, store.profiles)

    def test_a_button_the_user_cleared_after_the_migration_stays_cleared(self):
        path = self.root / "pad.json"
        path.write_text(json.dumps({"profiles": {"default": {"layer": None, "base": {"A": "KEY_ENTER"}, "layer_map": {}}}}))
        store = PadStore(path)
        self.assertEqual(store.profiles["default"]["base"]["START"], "KEY_PAUSE")
        store.set_binding("default", "START", False, "")                        # the user unbinds Start on purpose
        again = PadStore(path)
        self.assertNotIn("START", again.profiles["default"]["base"])             # not put back: the file is up to date now

    def test_a_fresh_install_and_a_current_file_are_not_touched(self):
        path = self.root / "pad.json"
        store = PadStore(path)                                                    # no file: the defaults
        self.assertEqual(store.profiles, DEFAULT_PAD)
        self.assertFalse(path.exists())                                          # nothing written until something is edited

    def test_defaults_and_files(self):
        store = PadStore(self.root / "pad.json")
        self.assertEqual(store.profiles, DEFAULT_PAD)
        self.assertFalse(store.problems)
        (self.root / "pad.json").write_text(json.dumps({"profiles": {"app:X": {"layer": "Z", "base": {"A": "KEY_A", "B": "bad", "Q": "KEY_Q"}}}}))
        store = PadStore(self.root / "pad.json")
        new = {b: DEFAULT_PAD["default"]["base"][b] for b in ("L", "R", "SELECT", "START")}      # a file with no version gets these
        self.assertEqual(store.profiles["app:X"], {"layer": None, "base": {"A": "KEY_A", **new}, "layer_map": {}})
        (self.root / "pad.json").write_text("{")
        self.assertEqual(len(PadStore(self.root / "pad.json").problems), 1)

    def test_app_profile_is_created_on_first_edit_and_deleted_by_reset(self):
        changes = []
        store = PadStore(self.root / "pad.json", lambda: changes.append(1))
        self.assertEqual(store.view("app:Foo"), (store.profiles["default"], True))
        self.assertEqual(store.profile_for("app:Foo"), store.profiles["default"])
        store.set_binding("app:Foo", "A", False, "KEY_SPACE")
        self.assertEqual(store.profile_for("app:Foo")["base"]["A"], "KEY_SPACE")
        self.assertEqual(store.profiles["default"]["base"]["A"], "KEY_ENTER")  # the default is untouched
        self.assertEqual(json.loads((self.root / "pad.json").read_text())["profiles"]["app:Foo"]["base"]["A"], "KEY_SPACE")
        store.reset("app:Foo")
        self.assertNotIn("app:Foo", store.profiles)
        store.set_binding("launcher", "A", False, "KEY_SPACE")
        store.reset("launcher")
        self.assertEqual(store.profiles["launcher"], DEFAULT_PAD["launcher"])
        self.assertEqual(len(changes), 4)

    def test_clearing_a_binding(self):
        store = PadStore(self.root / "pad.json")
        store.set_binding("launcher", "A", False, "")
        self.assertNotIn("A", store.profiles["launcher"]["base"])

    def test_write_map(self):
        write_map(self.root / "map.json", {"layer": "Y"})
        self.assertEqual(json.loads((self.root / "map.json").read_text()), {"layer": "Y"})
        write_map(self.root / "map.json", None)
        self.assertEqual(json.loads((self.root / "map.json").read_text()), {})
        write_map("/proc/definitely/not/writable", {"a": 1})  # never raises


class PadEditorTests(TmpCase):
    def setUp(self):
        super().setUp()
        self.store = PadStore(self.root / "pad.json")
        self.ed = PadEditor(self.store, ["launcher", "default", "app:Foo"], "default")

    def goto(self, label):
        self.ed.cursor = [r.label for r in self.ed.rows()].index(label)

    def test_rows_follow_the_layer(self):
        labels = [r.label for r in self.ed.rows()]
        self.assertEqual(labels[:3], ["Profile", "Layer button", "A"])
        self.assertIn("X + A", labels)
        self.ed.scope = "launcher"
        self.assertNotIn("X + A", [r.label for r in self.ed.rows()])  # the launcher profile has no layer
        self.assertEqual(self.ed.rows()[-1].label, "Restore the defaults")
        self.ed.scope = "app:Foo"
        self.assertEqual(self.ed.rows()[-1].label, "Delete this app's profile")

    def test_change_scope_and_layer(self):
        self.ed.cursor = 0
        self.ed.change(1)
        self.assertEqual(self.ed.scope, "app:Foo")
        self.ed.change(1)
        self.assertEqual(self.ed.scope, "launcher")
        self.ed.cursor = 1
        self.ed.change(1)  # launcher: None -> A
        self.assertEqual(self.store.profiles["launcher"]["layer"], "A")
        self.assertIn("A + B", [r.label for r in self.ed.rows()])

    def test_pick_a_preset(self):
        self.goto("B")
        self.ed.activate()
        self.assertEqual((self.ed.mode, self.ed.pick), ("pick", 3))  # starts on the current binding (Esc)
        self.ed.move(-1)
        self.assertEqual(self.ed.pick, 2)                             # Enter
        self.ed.activate()
        self.assertEqual((self.ed.mode, self.store.profiles["default"]["base"]["B"]), ("browse", "KEY_ENTER"))

    def test_capture_a_key_and_cancel(self):
        self.goto("X")
        self.ed.activate()
        self.ed.pick = 1   # "Capture a key…"
        self.ed.activate()
        self.assertTrue(self.ed.wants_raw_keys)
        self.ed.raw_chord("ctrl+f")
        self.assertEqual(self.store.profiles["default"]["base"]["X"], "KEY_LEFTCTRL+KEY_F")
        self.ed.activate()
        self.ed.pick = 1
        self.ed.activate()
        self.ed.raw_chord("escape")
        self.assertEqual(self.ed.mode, "browse")
        self.ed.activate()
        self.ed.pick = 1
        self.ed.activate()
        self.ed.raw_chord("ctrl+,")
        self.assertIn("cannot", self.ed.message)
        self.assertTrue(self.ed.wants_raw_keys)

    def test_lone_modifier_is_accepted(self):
        self.goto("X + A")
        self.ed.activate()
        self.ed.pick = 1
        self.ed.activate()
        self.ed.raw_chord("shift")
        self.assertEqual(self.store.profiles["default"]["layer_map"]["A"], "KEY_LEFTSHIFT")

    def test_clear_and_reset_rows(self):
        self.goto("A")
        self.ed.clear()
        self.assertNotIn("A", self.store.profiles["default"]["base"])
        self.ed.cursor = len(self.ed.rows()) - 1
        self.ed.activate()
        self.assertEqual(self.store.profiles["default"], DEFAULT_PAD["default"])

    def test_cancel(self):
        self.goto("A")
        self.ed.activate()
        self.assertFalse(self.ed.cancel())
        self.assertTrue(self.ed.cancel())


class FakeProc:
    _pid = 100

    def __init__(self, argv, **kw):
        FakeProc._pid += 1
        self.argv, self.kw, self.pid, self.returncode = argv, kw, FakeProc._pid, None

    def poll(self):
        return self.returncode


class FakeWindows(Windows):
    def __init__(self):
        self.wins: list | None = []
        self.calls = []
        self.active: str | None = None  # app_id of the window in front
        super().__init__(self._run)

    def _run(self, *args):
        self.calls.append(args)
        if args[0] == "list" and self.wins is None:
            return 1, ""
        if args[0] == "find":
            return (0, "") if self.active and "app_id:" + self.active in args else (1, "")
        return 0, ""

    def list(self):
        return None if self.wins is None else list(self.wins)


class PadMapFileTests(TmpCase):
    def test_the_map_is_written_in_place_when_the_folder_is_read_only(self):
        """/run is not writable by the user: only the world-writable file the service created can be changed."""
        folder = self.root / "run"
        folder.mkdir()
        target = folder / "map.json"
        target.write_text("{}")
        target.chmod(0o666)
        folder.chmod(0o555)
        self.addCleanup(folder.chmod, 0o755)
        write_map(target, DEFAULT_PAD["launcher"])
        self.assertEqual(json.loads(target.read_text()), DEFAULT_PAD["launcher"])
        write_map(target, None)
        self.assertEqual(json.loads(target.read_text()), {})


class RunningTests(TmpCase):
    def setUp(self):
        super().setUp()
        self.now = [1000.0]
        self.killed = []
        self.win = FakeWindows()
        self.r = Running(self.win, self.root / "reg.json", popen=FakeProc, clock=lambda: self.now[0],
                         killpg=lambda pid, sig: self.killed.append((pid, sig)))

    def test_start_then_the_window_appears(self):
        self.win.wins = [("launcher-ui", "Launcher")]
        self.assertTrue(self.r.start(AppEntry("Firefox", "firefox --x"), 4))
        e = self.r.entries[0]
        self.assertTrue(e.starting)
        self.assertEqual(e.proc.argv, ["firefox", "--x"])
        self.assertFalse(self.r.refresh())                     # nothing new yet
        self.win.wins.append(("firefox", "Mozilla Firefox"))
        self.assertTrue(self.r.refresh())
        self.assertEqual((e.by, e.key, e.visible), ("app_id", "firefox", True))
        self.assertEqual(json.loads((self.root / "reg.json").read_text()), [{"name": "Firefox", "pid": e.pid, "args": ["app_id:firefox"]}])

    def test_an_app_does_not_inherit_the_launchers_window_class(self):
        with unittest.mock.patch.dict(os.environ, {"SDL_VIDEO_WAYLAND_WMCLASS": "launcher-ui", "SDL_VIDEO_X11_WMCLASS": "launcher-ui"}):
            self.r.start(AppEntry("Zettai", "zettai"), 4)
        env = self.r.entries[0].proc.kw["env"]
        self.assertNotIn("SDL_VIDEO_WAYLAND_WMCLASS", env)       # else the app's window is "launcher-ui" and cannot stay behind
        self.assertNotIn("SDL_VIDEO_X11_WMCLASS", env)

    def test_the_launcher_own_window_is_never_claimed(self):
        self.r.start(AppEntry("A", "a"), 4)
        self.win.wins = [("launcher-ui", "Launcher")]
        self.r.refresh()
        self.assertTrue(self.r.entries[0].starting)

    def test_terminal_apps_run_in_their_own_lxterminal(self):
        self.r.start(AppEntry("Htop", "htop", terminal=True), 4)
        e = self.r.entries[0]
        self.assertEqual(e.proc.argv, ["lxterminal", "-t", "launcher:Htop", "-e", "htop"])
        self.assertRegex(e.proc.kw["env"]["DISPLAY"], r"^:\d+$")
        self.win.wins = [("lxterminal", "launcher:Htop")]
        self.r.refresh()
        self.assertEqual((e.by, e.key), ("title", "launcher:Htop"))
        self.assertEqual(self.r.match_args(e), ["title:launcher:Htop"])

    def test_two_apps_sharing_an_app_id_are_told_apart_by_title(self):
        for n in "AB":
            self.r.start(AppEntry(n, n.lower()), 4)
        a, b = self.r.entries[1], self.r.entries[0]
        for e, title in ((a, "win A"), (b, "win B")):
            e.by, e.key, e.app, e.title = "app_id", "shared", "shared", title
        self.assertEqual(self.r.match_args(a), ["app_id:shared", "title:win A"])
        b.app = "other"
        self.assertEqual(self.r.match_args(a), ["app_id:shared"])

    def test_limit_closes_the_least_recent(self):
        for n in "ABC":
            self.r.start(AppEntry(n, n.lower()), 2)
        self.assertEqual([e.name for e in self.r.entries if e.closing], ["A"])
        self.assertEqual(self.killed, [(self.r.entries[2].pid, signal.SIGTERM)])  # not seen yet: its process is terminated

    def test_resume_moves_to_front_and_focuses(self):
        for n in "AB":
            self.r.start(AppEntry(n, n.lower()), 4)
            self.win.wins.append((n.lower(), n))
            self.r.refresh()
        self.r.resume(self.r.entries[1])
        self.assertEqual([e.name for e in self.r.entries], ["A", "B"])
        self.assertEqual(self.win.calls[-1], ("focus", "app_id:a"))

    def test_close_asks_politely_then_kills_then_forgets(self):
        self.win.wins = []
        self.r.start(AppEntry("A", "a"), 4)
        self.win.wins.append(("a", "A"))
        self.r.refresh()
        e = self.r.entries[0]
        self.r.close(e)
        self.assertEqual(self.win.calls[-1], ("close", "app_id:a"))
        self.now[0] += 3
        self.r.refresh()
        self.assertEqual(self.killed, [(e.pid, signal.SIGKILL)])
        self.assertIn(e, self.r.entries)
        self.now[0] += 4
        self.r.refresh()
        self.assertNotIn(e, self.r.entries)

    def test_a_vanished_window_removes_the_entry(self):
        self.r.start(AppEntry("A", "a"), 4)
        self.win.wins.append(("a", "A"))
        self.r.refresh()
        self.win.wins.clear()
        self.assertTrue(self.r.refresh())
        self.assertEqual(self.r.entries, [])

    def test_an_app_that_exits_without_a_window_is_reported(self):
        self.r.start(AppEntry("Broken", "broken"), 4)
        self.r.entries[0].proc.returncode = 1
        self.now[0] += 7
        self.assertTrue(self.r.refresh())
        self.assertEqual((self.r.entries, self.r.failed), ([], ["Broken"]))

    def test_an_app_that_never_shows_up_is_dropped_quietly(self):
        self.r.start(AppEntry("Slow", "slow"), 4)
        self.now[0] += 26
        self.assertTrue(self.r.refresh())
        self.assertEqual((self.r.entries, self.r.failed), ([], []))

    def test_a_closed_app_is_not_a_failure(self):
        self.r.start(AppEntry("A", "a"), 4)
        e = self.r.entries[0]
        self.r.close(e)
        e.proc.returncode = -15
        self.now[0] += 7
        self.r.refresh()
        self.assertEqual(self.r.failed, [])

    def test_unlaunchable_command(self):
        def boom(*a, **k):
            raise FileNotFoundError("nope")
        r = Running(self.win, self.root / "r.json", popen=boom)
        self.assertFalse(r.start(AppEntry("X", "x"), 4))
        self.assertEqual((r.entries, r.failed), ([], ["X"]))
        self.assertFalse(r.start(AppEntry("Y", "'bad quote"), 4))

    def test_no_wlrctl_changes_nothing(self):
        self.r.start(AppEntry("A", "a"), 4)
        self.win.wins = None
        self.assertFalse(self.r.refresh())
        self.assertEqual(len(self.r.entries), 1)


class WindowsTests(unittest.TestCase):
    def test_list_parsing_and_errors(self):
        w = Windows(lambda *a: (0, "firefox: Mozilla: Home\nfoot: shell\nbroken line\n"))
        self.assertEqual(w.list(), [("firefox", "Mozilla: Home"), ("foot", "shell")])
        self.assertIsNone(Windows(lambda *a: (1, "")).list())
        self.assertTrue(Windows(lambda *a: (0, "")).is_active(["app_id:x"]))


if __name__ == "__main__":
    unittest.main()
