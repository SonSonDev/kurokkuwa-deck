"""Buttons per console program: the views, which one applies, and the commands typed (only after a last check)."""
import json
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_launcher.agent import Agent, consoles, shell_waiting
from kurokkuwa_launcher.pad import BINDING_RE, PadStore, binding_label
from kurokkuwa_launcher.pad_editor import PadEditor
from kurokkuwa_launcher.paths import Paths
from kurokkuwa_launcher.programs import PROGRAMS, program_in_front, read_console

CONSOLE = {"base": {"A": "KEY_ENTER", "B": "KEY_ESC", "L": "KEY_LEFTALT+KEY_LEFT"}, "long": {"B": "KEY_LEFTCTRL+KEY_C"}}


class Tmp(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.store = PadStore(self.root / "pad.json", console=lambda: CONSOLE)


class Views(Tmp):
    def test_every_default_is_a_valid_binding(self):
        for name, prof in PROGRAMS.items():
            for binding in [*prof["base"].values(), *prof["long"].values()]:
                self.assertRegex(binding, BINDING_RE, name)

    def test_the_shell_types_commands_and_keeps_the_console_s_other_buttons(self):
        got = self.store.profile_for("program:shell")
        self.assertEqual((got["base"]["START"], got["long"]["SELECT"]), ("TYPE:home", "TYPE:claude"))
        self.assertEqual((got["base"]["A"], got["base"]["L"], got["base"]["B"]), ("KEY_ENTER", "KEY_LEFTALT+KEY_LEFT", "KEY_LEFTCTRL+KEY_C"))
        self.assertNotIn("B", got["long"])

    def test_claude_has_the_accepted_buttons(self):
        got = self.store.effective("program:claude")
        self.assertEqual((got["base"]["X"], got["long"]["X"]), ("KEY_LEFTCTRL+KEY_O", "KEY_ESC,KEY_ESC"))
        self.assertEqual(got["base"]["L"], "KEY_LEFTALT+KEY_LEFT")                       # as the console

    def test_a_change_is_kept_alone_and_can_be_forgotten(self):
        self.store.set_binding("program:claude", "A", "long", "KEY_TAB")
        again = PadStore(self.root / "pad.json", console=lambda: CONSOLE)
        self.assertEqual(again.profiles["program:claude"], {"base": {"A": "KEY_ENTER"}, "long": {"A": "KEY_TAB"}})
        again.reset("program:claude")
        self.assertNotIn("program:claude", again.profiles)

    def test_labels_and_the_console_file(self):
        self.assertEqual(binding_label("KEY_ESC,KEY_ESC"), "Esc, Esc")
        self.assertIn("claude", binding_label("TYPE:claude"))
        conf = self.root / "c.conf"
        conf.write_text("B = KEY_TAB\nX_LONG = KEY_F5\nHOME = X+Y\n")
        got = read_console(str(conf))
        self.assertEqual((got["base"]["B"], got["long"]), ("KEY_TAB", {"X": "KEY_F5"}))

    def test_which_view_is_in_front(self):
        for command, waiting, want in (("bash", True, "program:shell"), ("bash", False, None), ("claude", False, "program:claude"),
                                       ("nano", False, None)):
            self.assertEqual(program_in_front(command, waiting, PROGRAMS), want, command)

    def test_the_editor_offers_commands_in_program_views_only_and_can_write_one(self):
        ed = PadEditor(self.store, ["program:shell", "default"], "program:shell")
        ed.cursor = [r.label for r in ed.rows()].index("Y")
        ed.activate()
        values = [c[1] for c in ed.choices()]
        self.assertIn("TYPE:claude", values)
        ed.pick = values.index("@type")
        ed.activate()
        for chord in ("l", "s", "space", "-", "x", "backspace", "l", "enter"):
            ed.raw_chord(chord)
        self.assertEqual(self.store.profiles["program:shell"]["base"]["Y"], "TYPE:ls -l")
        ed.scope = "default"
        ed.cursor = [r.label for r in ed.rows()].index("Y")
        ed.activate()
        self.assertNotIn("@type", [c[1] for c in ed.choices()])


class TheAgent(Tmp):
    def setUp(self):
        super().setUp()
        self.panes = {1: ["claude", 0], 3: ["bash", 0]}
        self.waiting, self.sent, self.now = True, [], 100.0
        self.paths = Paths(vt=0, pad_state=self.root / "state", pad=self.root / "pad.json", shared=self.root / "shared")
        self.request = self.root / "request"
        self.agent = Agent(self.paths, self.store, self.tmux, lambda pid: self.waiting, str(self.request), lambda: self.now)

    def tmux(self, *args):
        if args[0] == "list-clients":
            lines = [f"/dev/tty{vt}\t%{vt}\t{c}\t{vt}00\t{mode}" for vt, (c, mode) in self.panes.items()]
            return 0, "\n".join([*lines, "/dev/pts/9\t%9\tbash\t900\t0"])
        self.sent.append(args)
        return 0, ""

    def ask(self, seq=1, vt=3, text="claude", context="program:shell", when=100.0):
        self.request.write_text(json.dumps({"seq": seq, "vt": vt, "text": text, "context": context, "time": when}))
        return self.agent.serve()

    def files(self):
        return sorted(p.name for p in (self.root / "state").glob("*.json"))

    def test_each_console_gets_the_view_of_its_program_and_loses_it_with_it(self):
        self.agent.look()
        self.assertEqual(self.files(), ["vt1.agent.json", "vt3.agent.json"])
        self.assertEqual(json.loads((self.root / "state" / "vt1.agent.json").read_text())["context"], "program:claude")
        self.panes[1] = ["nano", 0]
        self.agent.look()
        self.assertEqual(self.files(), ["vt3.agent.json"])
        self.agent.close()
        self.assertEqual(self.files(), [])

    def test_a_bound_command_is_typed_at_a_waiting_shell_once(self):
        self.agent.look()
        self.assertTrue(self.ask())
        self.assertEqual([a[3:] for a in self.sent], [("C-e", "C-u"), ("-l", "--", "claude"), ("Enter",)])
        self.assertFalse(self.agent.serve())

    def test_nothing_is_typed_when_anything_is_off(self):
        self.agent.look()
        cases = [dict(text="rm -rf ~"), dict(vt=5), dict(context="program:claude"), dict(when=10.0), dict(vt=1)]
        for n, case in enumerate(cases, 2):
            self.assertFalse(self.ask(seq=n, **case), case)
        self.waiting = False                                   # a script started meanwhile
        self.assertFalse(self.ask(seq=20))
        self.waiting, self.panes[3] = True, ["bash", 1]        # tmux copy mode
        self.assertFalse(self.ask(seq=21))
        self.assertEqual(self.sent, [])

    def test_the_line_can_be_kept(self):
        self.store.set_clear_line(False)
        self.agent.look()
        self.ask()
        self.assertEqual(len(self.sent), 2)

    def test_reading_the_real_files(self):
        stat = self.root / "7" / "stat"
        stat.parent.mkdir()
        stat.write_text("7 (ba sh) S 1 7 7 34816 7 0")
        self.assertTrue(shell_waiting(7, str(self.root)))
        stat.write_text("7 (bash) S 1 7 7 34816 99 0")
        self.assertFalse(shell_waiting(7, str(self.root)))
        self.assertEqual(consoles(lambda *a: (1, "")), {})


if __name__ == "__main__":
    unittest.main()
