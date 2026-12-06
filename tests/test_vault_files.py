"""The explorer and the vault: what its rules hold is not listed, previewed or completed while it is closed."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from kurokkuwa_files.app import App
from kurokkuwa_files.navigation import check_path, complete_path
from kurokkuwa_files.preview import PreviewLimits, build_preview
from kurokkuwa_files.text_editor import TextEditorLayer
from kurokkuwa_files.duplicates import find_duplicates
from kurokkuwa_files.search import ScanSource, kind_predicate
from kurokkuwa_files.trash import Trash
from kurokkuwa_files.trash_screen import listed
from kurokkuwa_core.vault_rules import Rules
from kurokkuwa_media.progress import close_stores

CODE = ["up", "up", "down", "down", "left", "right"]


class FilesVaultTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        (self.home / "secret" / "deeper").mkdir(parents=True)
        (self.home / "secret" / "a.cbz").write_text("x")
        (self.home / "open").mkdir()
        (self.home / "note.txt").write_text("x")
        os.symlink(self.home / "secret", self.home / "way-in")
        self.cfg = self.root / "cfg"
        self.screen = pygame.display.set_mode((1280, 720))
        self.app = self.make()
        self.app.vault.set_code(CODE)
        self.app.watch_vault(force=True)

    def make(self, start=None):
        app = App(self.screen, start_dir=str(start or self.home), cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295,
                  use_default_keys=True, cache_dir=self.root / "cache", trash=Trash(self.root / "trash"))
        self.addCleanup(close_stores)
        self.addCleanup(app.shutdown)
        return app

    def press(self, *chords):
        for chord in chords:
            self.app.on_chord(chord)
            self.app.layers.reap()
        self.app.draw()

    def names(self):
        return sorted(e.name for e in self.app.browser.entries)

    def put(self, name):
        self.app.browser.focus_name(name)
        self.press("alt+v", "enter")

    def lock(self):
        self.press("ctrl+alt+v")

    def open_vault(self):
        self.press("ctrl+alt+v", *CODE, "enter")

    def test_a_folder_put_from_the_explorer_disappears_when_locked_and_comes_back(self):
        self.put("secret")
        self.assertIn("secret", self.names())
        self.lock()
        self.assertEqual(self.names(), ["note.txt", "open"])          # the link into it goes too
        self.open_vault()
        self.assertEqual(self.names(), ["note.txt", "open", "secret", "way-in"])

    def test_the_cursor_stays_on_the_list_when_rows_disappear(self):
        self.put("secret")
        self.app.browser.focus_name("way-in")                   # the last rows, both held
        self.app.browser.cursor = len(self.app.browser.entries) - 1
        self.lock()
        self.assertLess(self.app.browser.cursor, len(self.app.browser.entries))
        self.assertIsNotNone(self.app.browser.current)

    def test_it_stays_hidden_in_a_new_window(self):
        self.put("secret")
        self.lock()
        self.app = self.make(start=self.home / "secret" / "deeper")
        self.assertEqual(self.app.browser.path, str(self.home))
        self.assertNotIn("secret", self.names())

    def test_locking_inside_leaves_the_folder_and_forgets_the_way_back(self):
        self.put("secret")
        self.app.browser._go(str(self.home / "secret"))
        self.app.browser._go(str(self.home / "secret" / "deeper"))
        self.lock()
        self.assertEqual(self.app.browser.path, str(self.home))
        for chord in ("alt+left", "alt+left"):
            self.press(chord)
        self.assertNotIn("secret", self.app.browser.path)
        self.assertFalse(self.app.browser._go(str(self.home / "secret")))
        self.assertFalse(self.app.browser._go(str(self.home / "way-in")))

    def test_completion_go_to_and_folder_preview_say_nothing(self):
        self.put("secret")
        self.lock()
        shown, base = self.app.browser.shown, str(self.home)
        self.assertEqual(complete_path("sec", base, shown=shown), "sec")
        self.assertEqual(check_path("secret/a.cbz", base, shown), "missing")
        preview = build_preview(self.home, PreviewLimits(shown=shown))
        self.assertFalse([line for line in preview.text if line.startswith(("secret", "way-in"))])

    def test_a_closed_vault_does_not_offer_the_action(self):
        self.put("secret")
        self.lock()
        self.assertNotIn("browser.vault", self.app._available_actions())
        self.press("alt+v")
        self.assertFalse(self.app.layers)

    def test_a_held_folder_stays_held_after_a_rename(self):
        self.put("secret")
        os.rename(self.home / "secret", self.home / "other")
        self.app.files._follow([(self.home / "secret", self.home / "other")])
        self.app.browser.reload()
        self.lock()
        self.assertNotIn("other", self.names())

    def test_the_folder_being_shown_can_be_put_in_and_taken_out(self):
        self.app.browser._go(str(self.home / "open"))
        self.press("alt+v", "enter")                      # empty folder: only "this folder" is offered
        self.lock()
        self.assertEqual(self.app.browser.path, str(self.home))
        self.assertNotIn("open", self.names())
        self.open_vault()
        self.app.browser._go(str(self.home / "open"))
        self.press("alt+v", "enter")
        self.lock()
        self.assertEqual(self.app.browser.path, str(self.home / "open"))

    def test_unsaved_work_is_kept_behind_the_prompt(self):
        self.put("secret")
        editor = TextEditorLayer.__new__(TextEditorLayer)
        self.app.layers.append(editor)
        self.app.vault.lock()
        self.app.watch_vault(force=True)
        self.assertIsNotNone(self.app.door)
        self.assertIn(editor, self.app.layers)
        self.app.vault.unlock(CODE, None)
        self.app.watch_vault(force=True)
        self.assertIsNone(self.app.door)

    # --- deleted for good: the rule goes with the folder
    def rules(self):
        return set(self.app.vault.rules().paths)

    def delete_for_good(self, path):
        self.app.files._do_delete([Path(path)])
        for _ in range(500):
            self.app.files.tick()
            if not self.app.files.busy:
                break
            time.sleep(0.01)

    def test_a_folder_deleted_for_good_loses_its_rule_even_when_locked(self):
        self.put("secret")
        self.put("open")
        self.lock()
        self.delete_for_good(self.home / "secret")
        self.assertEqual(self.rules(), {str(self.home / "open")})
        os.mkdir(self.home / "secret")
        self.app.browser.reload()
        self.assertIn("secret", self.names())               # a new folder of that name is not held

    def test_trashing_keeps_the_rule_and_purging_drops_it(self):
        self.put("secret")
        entry = self.app.trash.trash(self.home / "secret")
        self.app.files._follow([])
        self.assertEqual(self.rules(), {str(self.home / "secret")})
        self.app.trash.restore(entry)
        self.assertEqual(self.rules(), {str(self.home / "secret")})      # back where it was, held again
        entry = self.app.trash.trash(self.home / "secret")
        self.app.trash.purge(entry)
        self.assertEqual(self.rules(), set())

    def test_a_copy_still_in_the_trash_keeps_the_rule(self):
        self.put("secret")
        older = self.app.trash.trash(self.home / "secret")
        os.mkdir(self.home / "secret")
        newer = self.app.trash.trash(self.home / "secret")
        self.app.trash.purge(older)
        self.assertEqual(self.rules(), {str(self.home / "secret")})
        self.app.trash.purge(newer)
        self.assertEqual(self.rules(), set())

    def test_emptying_the_trash_drops_every_rule_once(self):
        self.put("secret")
        self.put("open")
        self.app.trash.trash(self.home / "secret")
        self.app.trash.trash(self.home / "open")
        calls = []
        self.app.trash.on_purged, hook = (lambda originals: (calls.append(len(originals)), hook(originals))), self.app.trash.on_purged
        self.app.trash.empty()
        self.assertEqual(calls, [2])
        self.assertEqual(self.rules(), set())

    def test_a_file_deleted_inside_a_held_folder_leaves_the_folder_rule(self):
        self.put("secret")
        self.delete_for_good(self.home / "secret" / "a.cbz")
        self.assertEqual(self.rules(), {str(self.home / "secret")})

    # --- the picture wall, searches and the trash
    def test_a_scan_does_not_find_what_is_held_while_locked(self):
        (self.home / "secret" / "p.png").write_text("x")
        (self.home / "open" / "q.png").write_text("x")
        (self.home / "single.png").write_text("x")
        self.put("secret")
        self.put("single.png")
        def found():
            scan = ScanSource([self.home], kind_predicate({"image"}), is_excluded=self.app.nav.excluder()).start()
            scan.wait()
            return sorted(e.name for e in scan.snapshot())
        self.assertEqual(found(), ["p.png", "q.png", "single.png"])          # open: everything
        self.lock()
        self.assertEqual(found(), ["q.png"])                                 # not through the folder, not through the link
        self.open_vault()
        self.assertEqual(found(), ["p.png", "q.png", "single.png"])

    def test_the_trash_screen_does_not_list_a_held_item_while_locked(self):
        self.put("secret")
        self.app.trash.trash(self.home / "secret")
        self.app.trash.trash(self.home / "open")
        self.assertEqual(sorted(e.name for e in listed(self.app.trash)), ["open", "secret"])
        self.lock()
        self.assertEqual([e.name for e in listed(self.app.trash)], ["open"])

    def test_the_duplicates_finder_ignores_what_is_held_while_locked(self):
        (self.home / "secret" / "copy.dat").write_text("same")
        (self.home / "open" / "copy.dat").write_text("same")
        (self.home / "copy.dat").write_text("same")
        self.put("secret")

        def groups():
            scan = find_duplicates([str(self.home)], is_excluded=self.app.org.excluder())
            return sorted(len(g.paths) for g in scan.groups if g.paths[0].endswith("copy.dat"))

        self.assertEqual(groups(), [3])
        self.lock()
        self.assertEqual(groups(), [2])

    def test_what_was_unpacked_to_be_opened_goes_when_the_vault_closes(self):
        unpacked = self.root / "cache" / "archive-open" / "abc" / "page.png"
        unpacked.parent.mkdir(parents=True)
        unpacked.write_text("x")
        self.put("secret")
        self.lock()
        self.assertFalse(unpacked.exists())

    def test_the_list_of_tags_does_not_give_away_a_held_tag_or_a_held_file(self):
        lib = self.app.library
        lib.tag([str(self.home / "note.txt"), str(self.home / "secret" / "a.cbz")], ["shared"])
        lib.tag([str(self.home / "secret" / "a.cbz")], ["private"])
        self.put("secret")
        self.assertEqual(dict(self.app.org.listed_tags()), {"shared": 2, "private": 1})
        self.lock()
        self.assertEqual(dict(self.app.org.listed_tags()), {"shared": 1})

    def test_what_the_open_vault_holds_wears_a_discreet_mark(self):
        self.put("secret")
        paths = [str(self.home / "secret"), str(self.home / "open")]
        self.assertEqual(self.app.row_notes(paths), {paths[0]: "vault"})
        self.app.settings_store.set("vault.mark", False)
        self.assertEqual(self.app.row_notes(paths), {})

    def test_closing_a_picker_does_not_lock_the_vault_even_when_closing_an_app_does(self):
        from kurokkuwa_media.pick import PickRequest
        self.app.settings_store.set("vault.lock_on_close", True)
        picker = App(self.screen, start_dir=str(self.home), cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295,
                     use_default_keys=True, cache_dir=self.root / "cache", trash=Trash(self.root / "trash"),
                     pick=PickRequest(dirs=True), pick_result=self.root / "r.json")
        self.addCleanup(picker.shutdown)
        picker.leave_vault()
        self.assertTrue(self.app.vault.unlocked())
        self.app.leave_vault()
        self.assertFalse(self.app.vault.unlocked())


class RulesForgetTests(unittest.TestCase):
    def test_only_what_was_deleted_and_is_gone_loses_its_rule(self):
        rules = Rules().changed("paths", "/d/a", True).changed("paths", "/d/a/b", True).changed("paths", "/usb/c", True)
        gone = {"/d/a", "/d/a/b"}
        out = rules.forgotten(["/d/a"], lambda p: p not in gone)
        self.assertEqual(out.paths, {"/usb/c"})                      # a missing drive is not a deletion
        self.assertEqual(rules.forgotten(["/d/a"], lambda p: True).paths, rules.paths)      # still there: kept
        self.assertEqual(rules.forgotten(["/d/a"], lambda p: False, keep=lambda r: r == "/d/a/b").paths, {"/d/a/b", "/usb/c"})


if __name__ == "__main__":
    unittest.main()
