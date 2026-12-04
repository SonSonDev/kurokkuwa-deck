"""Whole applications in the vault: the rules, the prompt a locked application shows instead of itself, and the launcher."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from test_launcher_logic import FakeProc, FakeWindows
from kurokkuwa_comics.app import App
from kurokkuwa_core.vault import Vault
from kurokkuwa_launcher.app import LauncherApp
from kurokkuwa_launcher.paths import Paths
from kurokkuwa_ui.layers import MenuLayer
from kurokkuwa_ui.vault_layer import DoorLayer

CODE = ["up", "up", "down", "down", "left", "right"]
COMICS = "kurokkuwa-comics"


def folder(test):
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    return Path(tmp.name)


def vault_with(shared, *apps):
    """A closed vault holding `apps`, as another application left it."""
    vault = Vault.for_shared(shared)
    vault.set_code(CODE)
    for app in apps:
        vault.set_protected(app, True)
    vault.lock()
    return vault


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.shared = folder(self)

    def test_rules_change_only_while_open_and_survive_a_new_code(self):
        vault = vault_with(self.shared, COMICS)
        with self.assertRaises(PermissionError):
            vault.set_protected(COMICS, False)
        self.assertTrue(vault.concealed(COMICS))
        self.assertFalse(vault.concealed("other"))
        self.assertEqual(vault.concealed_apps(), {COMICS})
        vault.unlock(CODE, None)
        self.assertFalse(vault.concealed(COMICS))
        self.assertEqual(vault.concealed_apps(), frozenset())
        vault.set_code(CODE[::-1])
        self.assertTrue(vault.protects(COMICS))
        vault.set_protected(COMICS, False)
        vault.lock()
        self.assertFalse(vault.concealed(COMICS))

    def test_without_a_code_nothing_is_covered_and_damaged_rules_cover_every_app_that_asks(self):
        self.assertFalse(Vault.for_shared(self.shared).protects(COMICS))
        vault = vault_with(self.shared)
        record = json.loads(vault.config.read_text())
        vault.config.write_text(json.dumps({**record, "apps": "all"}))
        self.assertTrue(vault.damaged)
        self.assertTrue(vault.concealed(COMICS))
        self.assertEqual(vault.concealed_apps(), frozenset(), "their names are not known")


class DoorTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        self.root = folder(self)

    def start(self):
        app = App(pygame.display.set_mode((1280, 720)), cfg_dir=self.root / "cfg", shared_dir=self.root / "shared",
                  data_dir=self.root / "data", cache_dir=self.root / "cache", home=self.root, ppi=150.0, use_default_keys=True, scan=False)
        self.addCleanup(app.shutdown)
        app.guard_vault()
        return app

    def press(self, app, *chords):
        for chord in chords:
            app.on_chord(chord)
        app.render()

    def test_an_app_outside_the_vault_starts_as_usual(self):
        vault_with(self.root / "shared", "something-else")
        self.assertIsNone(self.start().door)

    def test_a_locked_app_takes_no_action_until_the_code(self):
        vault_with(self.root / "shared", COMICS)
        app = self.start()
        self.assertIsInstance(app.door, DoorLayer)
        self.press(app, "tab", "f1", "ctrl+,", "ball+down")
        app.on_text("x")
        self.assertFalse(app.layers)
        self.press(app, "escape")                      # first the typed keys go
        self.assertTrue(app.running)
        self.assertEqual(app.door.chords, [])
        self.press(app, *CODE, "enter")
        self.assertIsNone(app.door)
        self.press(app, "tab")
        self.assertIsInstance(app.layers[-1], MenuLayer)

    def test_giving_up_at_the_start_ends_the_app(self):
        vault_with(self.root / "shared", COMICS)
        app = self.start()
        self.press(app, "escape")
        self.assertFalse(app.running)

    def test_locking_under_a_running_app_covers_it_and_escape_loses_nothing(self):
        vault = vault_with(self.root / "shared", COMICS)
        vault.unlock(CODE, None)
        app = self.start()
        self.assertIsNone(app.door)
        vault.lock()                                   # from another app
        app.watch_vault(force=True)
        self.press(app, "escape", "escape")
        self.assertTrue(app.running)
        self.assertIsNotNone(app.door)
        self.press(app, "ctrl+q")
        self.assertFalse(app.running)

    def test_the_menu_puts_the_app_in_the_vault_and_the_shortcut_then_covers_it(self):
        app = self.start()
        self.press(app, "ctrl+alt+v", *CODE, "enter", *CODE, "enter")
        item = next(i for i in app.menu_tail() if i.label == "Put this app in the vault")
        item.run()
        self.assertTrue(app.vault.protects(COMICS))
        self.assertIsNone(app.door)
        self.press(app, "ctrl+alt+v")
        self.assertIsNotNone(app.door)


class LauncherTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        r = folder(self)
        (r / "apps").mkdir()
        for name in ("Alpha", "Beta", "Gamma"):
            (r / "apps" / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec=sh\nStartupWMClass={name.lower()}-app\n")
        (r / "launcher.conf").write_text("")
        self.paths = Paths(conf=r / "launcher.conf", state=r / "state.json", pad=r / "pad.json", pad_state=r / "kurokkuwa-pad", vt=1,
                           registry=r / "reg.json", mainpid=r / "pid", keymap=r / "keymap.json",
                           shared=r / "shared", app_dirs=(str(r / "apps"),))
        self.win = FakeWindows()

    def start(self):
        return LauncherApp(pygame.display.set_mode((1280, 720)), self.paths, windows=self.win, popen=FakeProc, ppi=295)

    def press(self, app, *chords):
        for chord in chords:
            app.on_chord(chord)
        app.draw()

    def names(self, app):
        return [a.name for a in app.home.apps if not a.special]

    def test_a_locked_app_is_in_no_list_and_comes_back_once_open(self):
        vault = vault_with(self.paths.shared, "beta-app")
        app = self.start()
        self.assertEqual(self.names(app), ["Alpha", "Gamma"])
        self.assertNotIn("Beta", [a.name for a in app.home.hidden_apps])
        vault.unlock(CODE, None)
        app.watch_vault(force=True)
        self.assertEqual(self.names(app), ["Alpha", "Beta", "Gamma"])

    def test_locking_closes_lists_and_forgets_running_names(self):
        vault = vault_with(self.paths.shared, "beta-app")
        vault.unlock(CODE, None)
        app = self.start()
        self.press(app, "right", "enter", "r")                 # start Beta, list the recent apps
        self.assertEqual([e.name for e in app._running_shown()], ["Beta"])
        self.press(app, "escape", "r", "ctrl+alt+v")
        self.assertFalse(app.layers)
        self.assertEqual(app._running_shown(), [])
        self.assertEqual(self.names(app), ["Alpha", "Gamma"])

    def test_the_menu_puts_the_selected_app_in(self):
        app = self.start()
        self.press(app, "ctrl+alt+v", *CODE, "enter", *CODE, "enter", "right")
        next(i for i in app._home_menu().items if i.label == "Put the selected app in the vault").run()
        self.assertTrue(app.vault.protects("beta-app"))
        self.assertEqual(self.names(app), ["Alpha", "Beta", "Gamma"], "still there while open")
        self.press(app, "ctrl+alt+v")
        self.assertEqual(self.names(app), ["Alpha", "Gamma"])
        self.assertNotIn("Take the selected app out of the vault", [i.label for i in app._home_menu().items])

    def test_moving_icons_while_locked_keeps_the_place_of_a_concealed_app(self):
        vault = vault_with(self.paths.shared, "beta-app")
        vault.unlock(CODE, None)
        app = self.start()
        self.press(app, "m", "enter")                          # a custom order: Alpha, Beta, Gamma
        self.press(app, "ctrl+alt+v", "m", "right", "enter")   # locked: Gamma, Alpha
        self.assertEqual(app.state.order, ["Gamma", "Alpha", "Beta"])


if __name__ == "__main__":
    unittest.main()
