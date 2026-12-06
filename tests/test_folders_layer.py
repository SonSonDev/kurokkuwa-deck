"""The folder checklist screen and the wait-for-the-explorer layer: what a user does with the buttons, in every skin."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_media.folders import LibraryFolders
from kurokkuwa_media.folders_layer import folders_layer, shown
from kurokkuwa_media.index import MediaIndex
from kurokkuwa_media.pick import EXIT_CANCELLED, EXIT_CHOSEN, PickProcess, PickRequest, write_result
from kurokkuwa_media.pick_layer import PickWaitLayer
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys


class Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name).resolve()
        self.home = self.r / "home"
        for n in ("Pictures", "Downloads"):
            (self.home / n).mkdir(parents=True)
        self.index = MediaIndex(self.r / "media.db")
        self.addCleanup(self.index.close)
        self.folders = LibraryFolders(self.index, "pictures", self.home, lambda: [])
        self.added, self.closed = [], []

    def layer(self, picked=None):
        def add_folder(done):
            self.added.append("asked")
            if picked:
                done(picked)
        return folders_layer(self.folders, "Gallery folders", add_folder, lambda: self.closed.append(True))

    def labels(self, layer):
        return [(r.label, r.checked) for r in layer._rows()]


class ChecklistTests(Tmp):
    def test_chosen_folders_are_checked_candidates_unchecked_and_the_last_row_adds(self):
        layer = self.layer()
        home = str(self.home)
        self.assertEqual(self.labels(layer), [("~/Pictures", True), ("~/Downloads", False), ("Add a folder…", None)])

    def test_enter_checks_and_unchecks_the_row_under_the_cursor(self):
        layer = self.layer()
        layer.cursor = 1
        layer.handle("folders.toggle")
        self.assertEqual(self.folders.usable(), [str(self.home / "Pictures"), str(self.home / "Downloads")])
        self.assertEqual(self.labels(layer)[1], ("~/Downloads", True))
        layer.cursor = 0
        layer.handle("folders.toggle")
        self.assertNotIn(str(self.home / "Pictures"), self.folders.chosen())
        self.assertIn(("~/Pictures", False), self.labels(layer))            # still listed: a slip is one press from undone

    def test_closing_the_list_forgets_what_was_unchecked(self):
        extra = self.r / "Trips"
        extra.mkdir()
        layer = self.layer(picked=str(extra))
        layer.handle("folders.add")
        layer.cursor = [r.path for r in self.folders.rows()].index(str(extra))
        layer.handle("folders.toggle")                                      # unchecked: still there for a press
        self.assertIn((str(extra), False), self.labels(layer))
        layer.after_close()
        self.assertNotIn((str(extra), False), self.labels(self.layer()))
        self.assertEqual(self.closed, [True])

    def test_the_last_row_and_tab_add_a_folder_through_the_picker(self):
        extra = self.r / "Trips"
        extra.mkdir()
        layer = self.layer(picked=str(extra))
        layer.cursor = len(layer._rows()) - 1
        layer.handle("folders.toggle")                                      # Enter on "Add a folder…"
        self.assertEqual((self.added, str(extra) in self.folders.chosen()), (["asked"], True))
        layer.handle("folders.add")                                         # the A / Insert keys
        self.assertEqual(self.added, ["asked", "asked"])
        self.assertEqual(self.folders.chosen().count(str(extra)), 1)

    def test_cancelling_the_picker_changes_nothing(self):
        layer = self.layer(picked=None)
        before = self.folders.chosen()
        layer.handle("folders.add")
        self.assertEqual(self.folders.chosen(), before)

    def test_escape_closes_and_the_app_is_told_afterwards(self):
        layer = self.layer()
        self.assertEqual(layer.handle("nav.cancel"), CLOSE)
        layer.after_close()
        self.assertEqual(self.closed, [True])

    def test_movement_keys_move_the_cursor_and_never_change_the_list(self):
        layer = self.layer()
        before = self.folders.chosen()
        for a in ("nav.down", "nav.down", "nav.up", "nav.last", "nav.first"):
            layer.handle(a)
        self.assertEqual(self.folders.chosen(), before)

    def test_the_banner_counts_with_the_right_plural(self):
        layer = self.layer()
        self.assertEqual(layer._banner()[1], "1 folder chosen")
        self.folders.add(str(self.home / "Downloads"))
        self.assertEqual(layer._banner()[1], "2 folders chosen")

    def test_a_missing_folder_says_so(self):
        self.folders.add(str(self.r / "gone"))
        rows = self.layer()._rows()
        self.assertEqual([r.hint for r in rows if r.label.endswith("gone")], ["not found"])

    def test_paths_are_shown_with_the_home_abbreviated(self):
        self.assertEqual(shown("/home/me/Pictures", "/home/me"), "~/Pictures")
        self.assertEqual(shown("/home/me", "/home/me"), "~")
        self.assertEqual(shown("/home/meat/x", "/home/me"), "/home/meat/x")          # not a folder of the home
        self.assertEqual(shown("/media/sd", "/home/me"), "/media/sd")

    def test_it_draws_in_every_skin_and_size(self):
        pygame.display.set_mode((64, 64))
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for w, h, ppi in ((1280, 720, 295), (800, 480, 160), (720, 1280, 295)):
                    with self.subTest(skin=key, variant=variant, size=(w, h)):
                        layer = self.layer()
                        p = Painter(pygame.Surface((w, h)), make_skin(key, variant), make_metrics(w, h, ppi))
                        layer.draw(p)
                        layer.cursor = 2
                        layer.draw(p)


class FakeChild:
    def __init__(self):
        self.code, self.terminated = None, False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True


class WaitTests(Tmp):
    def start(self):
        self.child = FakeChild()
        self.result = self.r / "result.json"
        self.got, self.failed = [], []
        process = PickProcess(PickRequest(dirs=True), self.result, popen=lambda cmd, **k: self.child, executable=["kurokkuwa"])
        return PickWaitLayer(process, self.got.extend, lambda: self.failed.append(True))

    def test_it_waits_then_hands_over_the_chosen_folder_once(self):
        layer = self.start()
        self.assertEqual((layer.poll(), layer.closed), ("waiting", False))
        write_result(self.result, ["/media/sd"])
        self.child.code = EXIT_CHOSEN
        self.assertEqual(layer.poll(), "chosen")
        self.assertEqual((self.got, layer.closed), (["/media/sd"], True))
        layer.poll()
        self.assertEqual(self.got, ["/media/sd"])                                  # never twice

    def test_a_cancel_in_the_explorer_does_nothing(self):
        layer = self.start()
        self.child.code = EXIT_CANCELLED
        self.assertEqual(layer.poll(), "cancelled")
        self.assertEqual((self.got, self.failed, layer.closed), ([], [], True))

    def test_a_crash_is_reported(self):
        layer = self.start()
        self.child.code = -9
        layer.poll()
        self.assertEqual(self.failed, [True])

    def test_escape_closes_the_explorer_too(self):
        layer = self.start()
        self.assertEqual(layer.handle("nav.cancel"), CLOSE)
        self.assertTrue(self.child.terminated and layer.closed)
        self.assertEqual(self.got, [])

    def test_it_is_always_live_and_draws_in_every_skin(self):
        layer = self.start()
        self.assertTrue(layer.live)
        pygame.display.set_mode((64, 64))
        for key in skin_keys():
            for variant in skin_class(key).variants:
                with self.subTest(skin=key, variant=variant):
                    layer.draw(Painter(pygame.Surface((800, 480)), make_skin(key, variant), make_metrics(800, 480, 160)))


if __name__ == "__main__":
    unittest.main()
