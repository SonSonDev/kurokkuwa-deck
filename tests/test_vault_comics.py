"""Comics and the vault: what its rules hold is nowhere while it is closed, and comes back when it opens."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from test_comics_app import AppCase, build_library
from kurokkuwa_comics.app import App
from kurokkuwa_media.progress import close_stores
from kurokkuwa_core.vault_rules import Rules
from kurokkuwa_media.comic_viewer import ComicViewerLayer
from kurokkuwa_ui.vault_layer import CodeLayer

CODE = ["up", "up", "down", "down", "left", "right"]


class RulesTests(unittest.TestCase):
    def test_a_folder_holds_what_is_below_it_and_nothing_beside_it(self):
        rules = Rules().changed("paths", "/c/private/", True)
        self.assertEqual(rules.folder_of("/c/private/a/b.cbz"), "/c/private")
        self.assertEqual(rules.folder_of("/c/private-no/b.cbz"), "")

    def test_names_ignore_case_and_paths_follow_moves(self):
        rules = Rules().changed("tags", "Private", True).changed("paths", "/c/x/a.cbz", True)
        self.assertTrue(rules.has("tags", "private"))
        self.assertEqual(rules.moved([("/c/x", "/d/y")]).paths, {"/d/y/a.cbz"})
        self.assertEqual(Rules.from_data(rules.to_data()), rules)
        with self.assertRaises(ValueError):
            Rules.from_data({"paths": "/c"})


class ComicsVaultTests(unittest.TestCase):
    make, settle = AppCase.make, AppCase.settle           # the helpers, without running that class's tests again

    def setUp(self):
        pygame.display.init()
        pygame.font.init()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name)
        pygame.display.set_mode((64, 64))
        build_library(self.r)
        self.app = self.make()
        self.settle(self.app)
        self.app.vault.set_code(CODE)
        self.app.watch_vault(force=True)

    def path(self, n):
        return str(self.r / "home" / "Comics" / f"Series {n:02}.cbz")

    def shown(self):
        return sorted(Path(e.path).stem[-2:] for e in self.app.catalogue.entries())

    def press(self, *chords):
        for chord in chords:
            self.app.on_chord(chord)
            self.app.layers.reap()
        self.app.draw()

    def hold(self, kind, key):
        self.app.catalogue.gate.put(kind, key, True)

    def test_a_held_folder_added_while_the_vault_was_opened_elsewhere_is_listed(self):
        held = str(self.r / "home" / "Comics")
        self.hold("paths", held)
        self.press("ctrl+alt+v")                                   # shut
        self.app._choose_folders()
        self.assertFalse(self.app._folder_listed(held))
        self.open_vault()                                          # opened by another window: this app's gate is not told
        self.app.catalogue.gate.open = False
        self.assertTrue(self.app._folder_listed(held))

    def lock(self):
        self.press("ctrl+alt+v")

    def open_vault(self):
        self.press("ctrl+alt+v", *CODE, "enter")

    def test_a_comic_a_folder_a_tag_and_a_collection(self):
        app = self.app
        self.assertEqual(len(self.shown()), 6)
        app.library.tag([self.path(2)], ["private"])
        cid = app.catalogue.create_collection("Hidden one")
        app.catalogue.add_to_collection(cid, [self.path(3)])
        self.hold("paths", self.path(1))
        self.hold("tags", "Private")
        self.hold("collections", "hidden one")
        self.assertEqual(len(self.shown()), 6, "open: all there")
        self.assertTrue(next(e for e in app.catalogue.entries() if e.path == self.path(1)).caption.startswith("Vault"))
        self.lock()
        self.assertEqual(self.shown(), ["04", "05", "06"])
        self.assertEqual(app.catalogue.total(), 3)
        self.assertEqual(app.catalogue.tag_rows(), [])
        self.assertEqual(app.catalogue.collection_rows(), [])
        self.assertEqual(app.catalogue.complete("priv"), "priv")
        self.assertFalse(app.catalogue.can_open(self.path(2)))
        self.open_vault()
        self.assertEqual(len(self.shown()), 6)
        self.hold("paths", str(self.r / "home" / "Comics"))
        self.lock()
        self.assertEqual(self.shown(), [])
        self.assertFalse(app.catalogue.gate.visible(str(self.r / "home" / "Comics")))

    def test_rules_follow_renamed_and_deleted_tags_and_collections(self):
        app = self.app
        app.library.tag([self.path(2)], ["serie:a"])
        cid = app.catalogue.create_collection("One")
        self.hold("tags", "serie:a")
        self.hold("collections", "One")
        app.catalogue.rename_namespace("serie", "saga")
        app.catalogue.rename_collection(cid, "Two")
        rules = app.vault.rules()
        self.assertEqual((rules.tags, rules.collections), ({"saga:a"}, {"two"}))
        self.lock()
        self.assertFalse(app.catalogue.rename_namespace("saga", "serie"), "it would uncover what is held")
        app.catalogue.delete_tags(["saga:a"])
        self.assertEqual(app.library.paths_with("saga:a"), [self.path(2)])
        self.open_vault()
        app.catalogue.delete_tags(["saga:a"])
        app.catalogue.delete_collection(cid)
        self.assertFalse(app.vault.rules())

    def test_a_moved_file_stays_held(self):
        self.hold("paths", self.path(1))
        self.app.catalogue.gate.moved([(self.path(1), "/elsewhere/new.cbz")])
        self.assertEqual(self.app.vault.rules().paths, {"/elsewhere/new.cbz"})

    def test_the_action_exists_only_while_open(self):
        app = self.app
        app.state.show_view("library")
        app.refresh()
        app.state.zone = "grid"
        self.press("alt+v")
        self.assertTrue(app.layers)
        app.layers.clear()
        self.lock()
        self.assertIn("shelf.vault", app.vault_hidden_actions())
        self.press("alt+v")
        self.assertFalse(app.layers)

    def test_choosing_in_the_list_puts_the_comic_in(self):
        app = self.app
        app.state.show_view("library")
        app.refresh()
        app.state.zone = "grid"
        path = app.state.current.path
        self.press("alt+v", "enter")
        self.assertEqual(app.vault.rules().paths, {path})
        self.lock()
        self.assertNotIn(path, [e.path for e in app.state.entries])

    def test_cached_covers_go_when_something_is_put_in_and_none_is_written_for_it(self):
        app = self.app
        self.wait_covers()
        self.assertGreater(app.covers.cache.size(), 0)
        self.hold("paths", str(self.r / "home" / "Comics"))
        self.assertEqual(app.covers.cache.size(), 0)
        self.assertFalse(app.covers.cache.make(self.path(1), 160).error)
        self.assertEqual(app.covers.cache.size(), 0)

    def wait_covers(self):
        self.app.draw()
        self.app.covers.wait_idle()

    def reader(self):
        return next((x for x in self.app.layers if isinstance(x, ComicViewerLayer)), None)

    def test_the_shortcut_closes_a_held_comic_at_once(self):
        self.hold("paths", self.path(1))
        self.app.open_comic(self.path(1))
        self.lock()
        self.assertIsNone(self.reader())

    def test_locked_from_elsewhere_the_reader_finishes_or_closes_as_set(self):
        self.hold("paths", self.path(1))
        for setting, stays in (("finish", True), ("close", False)):
            with self.subTest(setting=setting):
                self.app.settings_store.set("vault.reading", setting)
                self.app.open_comic(self.path(1))
                self.app.vault.lock()
                self.app.watch_vault(force=True)
                self.assertEqual(self.reader() is not None, stays)
                self.app.layers.clear()
                self.open_vault()

    def test_a_comic_outside_the_vault_is_read_on(self):
        self.hold("paths", self.path(1))
        self.app.open_comic(self.path(2))
        self.lock()
        self.assertIsNotNone(self.reader())

    def test_a_held_comic_named_on_the_command_line_asks_the_code_once(self):
        self.hold("paths", self.path(1))
        self.lock()
        self.app.open_path(self.path(1))
        self.assertIsInstance(self.app.layers[-1], CodeLayer)
        self.press(*CODE, "enter")
        self.assertIsNotNone(self.reader())
        self.assertTrue(self.app.running)
        self.app.layers.clear()
        self.lock()
        self.app.open_path(self.path(1))
        self.press("escape")
        self.assertFalse(self.app.running)
        self.assertIsNone(self.reader())


if __name__ == "__main__":
    unittest.main()
