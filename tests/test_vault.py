"""The vault: the pure core (code, state, expiry) and what every app does with it (prompt, menus, settings)."""
import os
import stat
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from kurokkuwa_core.vault import MIN_LENGTH, Vault, wait_after
from kurokkuwa_comics.app import App
from kurokkuwa_ui.layers import HelpLayer, KeymapLayer
from kurokkuwa_ui.settings_layer import SettingsLayer
from kurokkuwa_ui.skin import skin_class, skin_keys
from kurokkuwa_ui.vault_layer import CodeLayer

CODE = ["up", "up", "down", "down", "left", "right"]
OTHER = ["a", "b", "c", "d", "e", "f"]


class Clocks:
    def __init__(self):
        self.now, self.asleep, self.date = 1000.0, 0.0, 5000.0

    def pass_time(self, seconds):
        self.now += seconds
        self.date += seconds

    def sleep(self, seconds):
        self.pass_time(seconds)
        self.asleep += seconds

    def vault(self, folder, runtime="run"):
        return Vault(Path(folder) / "vault.json", Path(folder) / runtime if runtime else None,
                     clock=lambda: self.now, slept=lambda: self.asleep, wall=lambda: self.date)


class CoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir, self.clocks = Path(tmp.name), Clocks()
        self.vault = self.clocks.vault(self.dir)

    def closed_vault(self):
        self.vault.set_code(CODE)
        self.vault.lock()
        return self.vault

    def test_the_code_opens_it_and_is_not_stored_in_clear(self):
        self.assertFalse(self.vault.has_code)
        self.assertFalse(self.vault.unlocked())
        v = self.closed_vault()
        self.assertFalse(v.unlocked())
        self.assertFalse(v.unlock(OTHER, 600))
        self.assertTrue(v.unlock(CODE, 600))
        self.assertTrue(v.unlocked())
        text = v.config.read_text()
        self.assertNotIn("down", text)
        self.assertEqual(stat.S_IMODE(v.config.stat().st_mode), 0o600)

    def test_a_short_code_is_refused(self):
        with self.assertRaises(ValueError):
            self.vault.set_code(CODE[:MIN_LENGTH - 1])
        self.assertFalse(self.vault.has_code)

    def test_a_closed_vault_does_not_take_a_new_code(self):
        v = self.closed_vault()
        with self.assertRaises(PermissionError):
            v.set_code(OTHER)
        self.assertTrue(v.unlock(CODE, None))

    def test_it_closes_after_inactivity_and_activity_keeps_it_open(self):
        v = self.closed_vault()
        v.unlock(CODE, 60)
        self.clocks.pass_time(50)
        v.touch(60)
        self.clocks.pass_time(50)
        self.assertTrue(v.unlocked())
        self.clocks.pass_time(11)
        self.assertFalse(v.unlocked())
        v.touch(60)
        self.assertFalse(v.unlocked(), "activity never opens a closed vault")

    def test_a_shorter_delay_applies_at_the_next_input(self):
        v = self.closed_vault()
        v.unlock(CODE, None)
        v.touch(60)
        self.clocks.pass_time(61)
        self.assertFalse(v.unlocked())

    def test_sleep_closes_it_even_without_a_delay(self):
        v = self.closed_vault()
        v.unlock(CODE, None)
        self.clocks.sleep(10)
        self.assertFalse(v.unlocked())

    def test_apps_share_the_state(self):
        self.closed_vault()
        other = self.clocks.vault(self.dir)
        self.assertTrue(self.vault.unlock(CODE, 600))
        self.assertTrue(other.unlocked())
        other.lock()
        self.assertFalse(self.vault.unlocked())

    def test_without_a_runtime_folder_the_state_stays_in_the_app(self):
        v = self.clocks.vault(self.dir, runtime="")
        v.set_code(CODE)
        self.assertTrue(v.unlocked())
        self.assertFalse(self.clocks.vault(self.dir, runtime="").unlocked())
        v.lock()
        self.assertFalse(v.unlocked())

    def test_wrong_codes_wait_longer_each_time_also_after_a_restart(self):
        self.assertEqual([wait_after(n) for n in (0, 2, 3, 4, 5)], [0, 0, 1, 2, 4])
        self.assertEqual(wait_after(1000), 300)
        v = self.closed_vault()
        for _ in range(3):
            v.unlock(OTHER, 600)
        again = self.clocks.vault(self.dir)
        self.assertEqual(again.wait_left(), 1)
        self.assertFalse(again.unlock(CODE, 600), "refused during the wait")
        self.clocks.date -= 3600
        self.assertLessEqual(again.wait_left(), 1)
        self.clocks.date += 3602
        self.assertTrue(again.unlock(CODE, 600))
        self.assertEqual(again.wait_left(), 0)

    def test_damaged_files_leave_it_closed(self):
        v = self.closed_vault()
        v.unlock(CODE, 600)
        (self.dir / "run" / "vault.json").write_text("{ nonsense")
        self.assertFalse(v.unlocked())
        v.unlock(CODE, 600)
        v.config.write_text('{"salt": 3}')
        self.assertTrue(v.has_code)
        self.assertTrue(v.damaged)
        self.assertFalse(v.unlocked())
        self.assertFalse(v.unlock(CODE, 600))
        with self.assertRaises(PermissionError):
            v.set_code(OTHER)


class AppTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.app = App(pygame.display.set_mode((1280, 720)), cfg_dir=root / "cfg", shared_dir=root / "shared", data_dir=root / "data",
                       cache_dir=root / "cache", home=root, ppi=150.0, use_default_keys=True, scan=False)
        self.addCleanup(self.app.shutdown)

    def press(self, *chords):
        for chord in chords:
            self.app.on_chord(chord)
            self.app.layers.reap()

    def make_code(self):
        self.press("ctrl+alt+v", *CODE, "enter", *CODE, "enter")

    def menu_labels(self):
        return [item.label for item in self.app.menu_tail()]

    def settings_groups(self):
        layer = self.app._settings_layer()
        return [key for _, _, key in layer._entries() if key]

    def test_the_shortcut_creates_the_code_then_locks_and_opens(self):
        self.press("ctrl+alt+v")
        self.assertIsInstance(self.app.layers[-1], CodeLayer)
        self.app.draw()
        self.press(*CODE, "enter", *CODE, "enter")
        self.assertFalse(self.app.layers)
        self.assertTrue(self.app.vault.unlocked())
        self.press("ctrl+alt+v")
        self.assertFalse(self.app.vault.unlocked())
        self.press("ctrl+alt+v", *OTHER, "enter")
        self.assertEqual(self.app.layers[-1].message, "Wrong code")
        self.app.draw()
        self.press(*CODE, "enter")
        self.assertTrue(self.app.vault.unlocked())
        self.assertFalse(self.app.layers)

    def test_a_short_or_different_second_code_starts_again(self):
        self.press("ctrl+alt+v", "up", "enter")
        self.assertEqual(self.app.layers[-1].message, "Too short")
        self.press(*CODE, "enter", *OTHER, "enter")
        self.assertEqual(self.app.layers[-1].message, "The two codes differ")
        self.assertFalse(self.app.vault.has_code)

    def test_backspace_erases_and_escape_or_the_shortcut_gives_up(self):
        self.press("ctrl+alt+v", "up", "down", "backspace", "ctrl")
        self.assertEqual(self.app.layers[-1].chords, ["up"])
        self.press("escape")
        self.assertFalse(self.app.layers)
        self.press("ctrl+alt+v", "ctrl+alt+v")
        self.assertFalse(self.app.layers)
        self.assertFalse(self.app.vault.has_code)

    def test_a_locked_invisible_vault_shows_nowhere(self):
        self.assertIn("vault", self.settings_groups(), "to set it up")
        self.assertEqual(self.menu_labels(), ["Settings…"])
        self.make_code()
        self.assertEqual(self.menu_labels(), ["Lock the vault", "Put this app in the vault", "Settings…"])
        self.assertIn("vault", self.settings_groups())
        self.press("ctrl+alt+v")
        self.assertEqual(self.menu_labels(), ["Settings…"])
        self.assertNotIn("vault", self.settings_groups())
        self.assertNotIn("vault.code", self.app.settings_actions())
        self.app.run_action("app.help")
        self.assertIsInstance(self.app.layers[-1], HelpLayer)
        self.assertNotIn("Open or lock the vault", [r.label for r in self.app.layers[-1].rows])
        self.app.layers.clear()
        self.app.run_action("app.keymap")
        self.assertIsInstance(self.app.layers[-1], KeymapLayer)
        self.assertNotIn("vault.toggle", [a.id for a in self.app.layers[-1].editor.actions])

    def test_a_listed_vault_is_offered_in_the_menu_but_its_settings_stay_closed(self):
        self.app.settings_store.set("vault.visibility", "listed")
        self.make_code()
        self.press("ctrl+alt+v")
        self.assertEqual(self.menu_labels(), ["Open the vault…", "Settings…"])
        self.assertNotIn("vault", self.settings_groups())

    def test_the_settings_row_changes_the_code(self):
        self.make_code()
        self.app.layers.append(self.app._settings_layer())
        self.assertIsInstance(self.app.layers[-1], SettingsLayer)
        self.app.settings_actions()["vault.code"]()
        self.press(*OTHER, "enter", *OTHER, "enter")
        self.app.vault.lock()
        self.assertTrue(self.app.vault.unlock(OTHER, None))

    def test_every_skin_draws_the_prompt_at_every_size(self):
        self.press("ctrl+alt+v", *(CODE * 12))
        for size in ((1280, 720), (720, 1280), (800, 480)):
            self.app.screen = pygame.display.set_mode(size)
            for key in skin_keys():
                with self.subTest(skin=key, size=size):
                    self.app.appearance.skin, self.app.appearance.variant = key, skin_class(key).default_variant
                    self.app._apply_appearance()
                    self.app.draw()
        self.assertEqual(len(self.app.layers[-1].chords), 64)

    def test_closing_the_app_locks_when_asked(self):
        self.make_code()
        self.app.leave_vault()
        self.assertTrue(self.app.vault.unlocked())
        self.app.settings_store.set("vault.lock_on_close", True)
        self.app.leave_vault()
        self.assertFalse(self.app.vault.unlocked())


if __name__ == "__main__":
    unittest.main()
