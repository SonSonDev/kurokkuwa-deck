"""File operations through the whole explorer: keys in, files changed on disk, dialogs shown. Temporary folders only."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kurokkuwa_explorer.app import App
from kurokkuwa_explorer.fileops import Answer, Conflict, Decision, OpResult
from kurokkuwa_explorer.job_layers import JobLayer
from kurokkuwa_explorer.jobs import Job
from kurokkuwa_explorer.trash import Trash
from kurokkuwa_ui.dialogs import TextInputLayer
from kurokkuwa_ui.skin import skin_class, skin_keys


# ------------------------------------------------------------------------------ the job runner
class JobTests(unittest.TestCase):
    def test_a_job_runs_in_a_thread_and_reports_progress(self):
        from kurokkuwa_explorer.fileops import Progress
        def work(ctx):
            ctx.progress(Progress(total_files=2, done_files=1, current="a"))
            return OpResult(done=[(Path("a"), Path("b"))])
        job = Job("t", work).start()
        self.assertTrue(job.wait())
        self.assertEqual(job.result.done, [(Path("a"), Path("b"))])
        self.assertEqual((job.progress.current, job.progress.done_files), ("a", 1))
        self.assertIsNone(job.error)

    def test_a_conflict_waits_for_the_answer(self):
        c = Conflict(Path("/s/a"), Path("/d/a"), False, False)
        got = []
        job = Job("t", lambda ctx: (got.append(ctx.ask(c)), OpResult())[1]).start()
        for _ in range(200):
            if job.conflict:
                break
            time.sleep(0.01)
        self.assertEqual(job.conflict, c)
        self.assertFalse(job.done)
        job.answer(Answer(Decision.SKIP, remember=True))
        self.assertTrue(job.wait())
        self.assertEqual(got, [Answer(Decision.SKIP, True)])
        self.assertIsNone(job.conflict)

    def test_cancel_ends_a_wait_with_cancel(self):
        c = Conflict(Path("/s/a"), Path("/d/a"), False, False)
        got = []
        job = Job("t", lambda ctx: (got.append(ctx.ask(c).decision), OpResult())[1]).start()
        for _ in range(200):
            if job.conflict:
                break
            time.sleep(0.01)
        job.cancel()
        self.assertTrue(job.wait())
        self.assertEqual(got, [Decision.CANCEL])

    def test_a_bug_in_the_work_becomes_a_failed_job(self):
        def boom(ctx):
            raise RuntimeError("bug")
        job = Job("t", boom).start()
        self.assertTrue(job.wait())
        self.assertIn("bug", str(job.error))
        self.assertEqual(len(job.result.failed), 1)


# ------------------------------------------------------------------------------ the explorer
class ExplorerOps(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        for d in ("a-folder", "b-folder"):
            (self.home / d).mkdir(parents=True)
        (self.home / "one.txt").write_text("one")
        (self.home / "two.txt").write_text("two")
        (self.home / "a-folder" / "inner.txt").write_text("inner")
        self.screen = pygame.display.set_mode((1280, 720))
        self.trash = Trash(self.root / "Trash", uid=1000)
        self.app = App(self.screen, start_dir=str(self.home), cfg_dir=self.root / "c", shared_dir=self.root / "s", ppi=295, trash=self.trash)
        self.app.draw()

    def press(self, *chords):
        for c in chords:
            self.app.on_chord(c)
        self.app.draw()

    def type(self, text):
        self.app.on_text(text)

    def settle(self, timeout=8.0):
        end = time.monotonic() + timeout
        while self.app.files.busy and time.monotonic() < end:
            self.app.files.tick()
            time.sleep(0.01)
        self.app.files.tick()
        self.app.draw()
        self.assertFalse(self.app.files.busy, "the operation did not finish")

    def wait_for(self, predicate, timeout=5.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.files.tick()
            if predicate():
                return True
            time.sleep(0.01)
        return False

    def names(self):
        return [e.name for e in self.app.browser.entries]

    def goto(self, name):
        self.app.browser.focus_name(name)

    def enter(self, name):
        self.goto(name)
        self.press("enter")

    # --- clipboard
    def test_copy_then_paste_elsewhere(self):
        self.goto("one.txt")
        self.press("ctrl+c")
        self.assertIn("1 item copied", self.app._toast)
        self.enter("b-folder")
        self.press("ctrl+v")
        self.settle()
        self.assertEqual((self.home / "b-folder" / "one.txt").read_text(), "one")
        self.assertTrue((self.home / "one.txt").exists())
        self.assertIn("1 item copied", self.app._toast)
        self.assertEqual([os.path.basename(p) for p in self.app.browser.selected], ["one.txt"])   # the pasted item is selected

    def test_cut_moves_dims_and_clears_the_clipboard(self):
        self.app.browser.select_paths([str(self.home / "one.txt"), str(self.home / "two.txt")])
        self.press("ctrl+x")
        self.assertEqual(len(self.app.files.cut_paths), 2)
        self.app.draw()
        self.enter("b-folder")
        self.press("ctrl+v")
        self.settle()
        self.assertEqual(sorted(os.listdir(self.home / "b-folder")), ["one.txt", "two.txt"])
        self.assertFalse((self.home / "one.txt").exists())
        self.assertEqual(self.app.files.cut_paths, set())
        self.assertIn("2 items moved", self.app._toast)

    def test_paste_with_an_empty_clipboard_and_while_busy(self):
        self.press("ctrl+v")
        self.assertIn("Nothing to paste", self.app._toast)

    def test_a_name_clash_asks_and_keep_both_loses_nothing(self):
        (self.home / "b-folder" / "one.txt").write_text("OLD")
        self.goto("one.txt")
        self.press("ctrl+c")
        self.enter("b-folder")
        self.press("ctrl+v")
        self.assertTrue(self.wait_for(lambda: self.app.layers and self.app.layers[-1].context == "dialog"))
        dialog = self.app.layers[-1]
        self.assertIn("one.txt", dialog.title)
        self.assertEqual(dialog.cursor, 1)                  # "Keep both" is the preselected, loss-free answer
        self.app.draw()
        self.press("enter")
        self.settle()
        self.assertEqual((self.home / "b-folder" / "one.txt").read_text(), "OLD")
        self.assertEqual((self.home / "b-folder" / "one (1).txt").read_text(), "one")

    def test_replace_and_do_this_for_all(self):
        for n in ("one.txt", "two.txt"):
            (self.home / "b-folder" / n).write_text("OLD")
        self.app.browser.select_paths([str(self.home / "one.txt"), str(self.home / "two.txt")])
        self.press("ctrl+c")
        self.enter("b-folder")
        self.press("ctrl+v")
        self.assertTrue(self.wait_for(lambda: self.app.layers and self.app.layers[-1].context == "dialog"))
        layer = self.app.layers[-1]
        layer.cursor = 0                                    # Replace
        layer.handle("nav.right")                           # toggle "do this for all"
        self.press("enter")
        self.settle()                                        # no second question
        self.assertEqual((self.home / "b-folder" / "one.txt").read_text(), "one")
        self.assertEqual((self.home / "b-folder" / "two.txt").read_text(), "two")

    def test_escape_in_the_conflict_cancels_the_operation(self):
        (self.home / "b-folder" / "one.txt").write_text("OLD")
        self.goto("one.txt")
        self.press("ctrl+c")
        self.enter("b-folder")
        self.press("ctrl+v")
        self.assertTrue(self.wait_for(lambda: self.app.layers and self.app.layers[-1].context == "dialog"))
        self.press("escape")
        self.settle()
        self.assertEqual((self.home / "b-folder" / "one.txt").read_text(), "OLD")
        self.assertIn("Cancelled", self.app._toast)

    def test_the_conflict_setting_can_answer_for_you(self):
        for setting, expected in (("keep_both", ["one (1).txt", "one.txt"]), ("skip", ["one.txt"])):
            with self.subTest(setting):
                folder = self.home / f"target-{setting}"
                folder.mkdir()
                (folder / "one.txt").write_text("OLD")
                self.app.settings_store.set("files.on_conflict", setting)
                self.app.browser._go(str(self.home))
                self.goto("one.txt")
                self.press("ctrl+c")
                self.app.browser._go(str(folder))
                self.press("ctrl+v")
                self.settle()
                self.assertEqual(sorted(os.listdir(folder)), expected)
                self.assertFalse([l for l in self.app.layers if l.context == "dialog"], "no question was asked")

    def test_progress_layer_when_asked_for(self):
        self.app.settings_store.set("files.progress", "always")
        self.goto("one.txt")
        self.press("ctrl+c")
        self.enter("b-folder")
        self.press("ctrl+v")
        shown = any(isinstance(l, JobLayer) for l in self.app.layers)
        self.app.draw()
        self.settle()
        self.assertTrue(shown, "the progress layer was shown for this operation")
        self.assertFalse([l for l in self.app.layers if isinstance(l, JobLayer)])    # gone when the job ended

    def test_a_second_operation_is_refused_while_one_runs(self):
        (self.home / "b-folder" / "one.txt").write_text("OLD")
        self.goto("one.txt")
        self.press("ctrl+c")
        self.enter("b-folder")
        self.press("ctrl+v")                                 # blocks on the conflict question
        self.assertTrue(self.wait_for(lambda: self.app.layers and self.app.layers[-1].context == "dialog"))   # the question is up
        self.app.files.handle("file.paste")                  # (the question is modal on screen: call the action directly)
        self.assertIn("Another operation", self.app._toast)
        self.press("escape")
        self.settle()

    # --- rename and create
    def test_rename_with_validation(self):
        self.goto("one.txt")
        self.press("f2")
        dialog = self.app.layers[-1]
        self.assertIsInstance(dialog, TextInputLayer)
        self.assertEqual(dialog.field.selection, (0, 3))     # the stem is selected: typing replaces it
        self.type("two")                                     # "two.txt" exists
        self.assertIn("already exists", dialog.error)
        self.press("enter")
        self.assertEqual(self.app.layers[-1], dialog)         # refused, still open
        self.type("x")
        self.press("enter")
        self.assertEqual(self.app.layers, [])
        self.assertTrue((self.home / "twox.txt").exists())
        self.assertFalse((self.home / "one.txt").exists())
        self.assertEqual(self.app.browser.current.name, "twox.txt")

    def test_rename_rejects_bad_names_and_keeping_the_same_name_is_fine(self):
        self.goto("one.txt")
        self.press("f2")
        dialog = self.app.layers[-1]
        dialog.field.set("a/b")
        dialog.type_text("")
        self.assertTrue(dialog.validate("a/b"))
        dialog.field.set("")
        self.assertTrue(dialog.validate(""))
        self.assertEqual(dialog.validate("one.txt"), "")
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_rename_with_nothing_selected_explains(self):
        self.app.browser.set_filter("zzzz-no-match")
        self.press("f2")
        self.assertEqual(self.app.layers, [])
        self.assertIn("Nothing to rename", self.app._toast)

    def test_several_items_open_the_batch_rename_chooser(self):
        self.app.browser.handle("select.all")
        self.press("f2")
        self.assertEqual(self.app.layers[-1].context, "dialog")
        self.assertIn("Number them", [r.label for r in self.app.layers[-1]._rows()])

    def test_new_folder_and_new_file(self):
        self.press("ctrl+shift+n")
        dialog = self.app.layers[-1]
        self.assertEqual(dialog.field.value, "New folder")
        self.type("Photos")
        self.press("enter")
        self.assertTrue((self.home / "Photos").is_dir())
        self.assertEqual(self.app.browser.current.name, "Photos")
        self.press("ctrl+n")
        self.assertEqual(self.app.layers[-1].field.value, "New file.txt")
        self.assertEqual(self.app.layers[-1].field.selection, (0, 8))
        self.type("notes")
        self.press("enter")
        self.assertTrue((self.home / "notes.txt").is_file())
        self.press("ctrl+shift+n")                            # the default name is free ("New folder")
        self.type("Photos")                                    # replaces the selection: a name that exists
        self.assertIn("already exists", self.app.layers[-1].error)

    # --- trash and delete
    def test_trash_asks_then_moves_to_the_trash(self):
        self.goto("one.txt")
        self.press("delete")
        dialog = self.app.layers[-1]
        self.assertEqual(dialog.context, "dialog")
        self.assertEqual(dialog.cursor, 0)
        self.press("enter")
        self.settle()
        self.assertFalse((self.home / "one.txt").exists())
        self.assertEqual([e.name for e in self.trash.entries()], ["one.txt"])
        self.assertIn("moved to the trash", self.app._toast)
        self.assertNotIn("one.txt", self.names())

    def test_trash_can_be_cancelled(self):
        self.goto("one.txt")
        self.press("delete", "escape")
        self.assertFalse(self.app.files.busy)
        self.assertTrue((self.home / "one.txt").exists())

    def test_the_trash_confirmation_follows_the_setting(self):
        self.app.settings_store.set("files.confirm_trash", "never")
        self.goto("one.txt")
        self.press("delete")
        self.assertFalse([l for l in self.app.layers if l.context == "dialog"])
        self.settle()
        self.assertFalse((self.home / "one.txt").exists())
        self.app.settings_store.set("files.confirm_trash", "several")
        self.goto("two.txt")
        self.press("delete")                                   # one item: no question
        self.settle()
        self.assertFalse((self.home / "two.txt").exists())
        self.app.browser.handle("select.all")
        self.press("delete")                                   # several: a question
        self.assertTrue([l for l in self.app.layers if l.context == "dialog"])
        self.press("escape")
        self.assertTrue((self.home / "a-folder").exists())

    def test_delete_for_good_defaults_to_cancel(self):
        self.goto("one.txt")
        self.press("shift+delete")
        self.assertEqual(self.app.layers[-1].cursor, 0)
        self.press("enter")                                    # Cancel
        self.assertTrue((self.home / "one.txt").exists())
        self.press("shift+delete", "down", "enter")            # "Delete for good"
        self.settle()
        self.assertFalse((self.home / "one.txt").exists())
        self.assertEqual(self.trash.entries(), [])

    def test_trashing_a_folder_and_restoring_it(self):
        self.app.settings_store.set("files.confirm_trash", "never")
        self.goto("a-folder")
        self.press("delete")
        self.settle()
        [entry] = self.trash.entries()
        self.assertTrue(entry.is_dir)
        self.trash.restore(entry)
        self.assertTrue((self.home / "a-folder" / "inner.txt").exists())

    # --- copy path and properties
    def test_copy_path_feeds_the_rename_field(self):
        self.goto("one.txt")
        self.press("ctrl+shift+c")
        self.assertEqual(self.app.files.text_clipboard[0], str(self.home / "one.txt"))
        self.goto("two.txt")
        self.press("f2")
        self.app.layers[-1].field.set("")
        self.press("ctrl+v")
        self.assertEqual(self.app.layers[-1].field.value, str(self.home / "one.txt"))
        self.assertTrue(self.app.layers[-1].error)               # a path is not a valid name

    def test_properties_measure_in_the_background(self):
        (self.home / "a-folder" / "big").write_bytes(b"x" * 5000)
        self.goto("a-folder")
        self.press("alt+enter")
        layer = self.app.layers[-1]
        self.assertTrue(layer.live)
        self.assertTrue(self.wait_for(lambda: not any(r.hint == "measuring…" for r in layer._rows())))
        rows = {r.label: r.hint for r in layer._rows()}
        self.assertEqual(rows["Name"], "a-folder")
        self.assertEqual(rows["Type"], "Folder")
        self.assertIn("5.0 kB", rows["Size"])
        self.assertIn("2 files", rows["Size"])
        self.assertTrue(rows["Permissions"].startswith("d"))
        self.assertIn("Free space", rows)
        self.app.draw()
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_properties_of_a_selection_and_of_a_dangling_link(self):
        os.symlink("nowhere", self.home / "dangling")
        self.app.browser.reload()
        self.goto("dangling")
        self.press("alt+enter")
        self.assertEqual({r.label: r.hint for r in self.app.layers[-1]._rows()}["Points to"], "nowhere")
        self.press("escape")
        self.app.browser.handle("select.all")
        self.press("alt+enter")
        self.assertIn("items", {r.label: r.hint for r in self.app.layers[-1]._rows()}["Selection"])

    # --- the dialogs look right everywhere
    def test_every_dialog_draws_with_every_skin(self):
        (self.home / "b-folder" / "one.txt").write_text("OLD")
        for key in skin_keys():
            for variant in skin_class(key).variants:
                self.app._set_look(key, variant)
                for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (320, 240, 96)):
                    self.app.screen = pygame.display.set_mode((w, h))
                    self.app.ppi = ppi
                    self.app._apply_appearance()
                    self.goto("one.txt")
                    for chords in (["f2"], ["ctrl+shift+n"], ["delete"], ["shift+delete"], ["alt+enter"]):
                        self.press(*chords)
                        self.app.layers.clear()


if __name__ == "__main__":
    unittest.main()


class BatchAndUndoTests(ExplorerOps):
    def pick_mode(self, index):
        self.app.browser.handle("select.all")
        self.press("f2")
        for _ in range(index):
            self.press("down")
        self.press("enter")

    def test_numbering_with_a_live_hint_then_undo(self):
        names_before = sorted(e.name for e in self.app.browser.entries if not e.is_dir)
        self.pick_mode(0)
        dialog = self.app.layers[-1]
        self.type("Trip-{n:02}")
        self.assertIn("→", dialog.hint)
        self.press("enter")
        after = sorted(e.name for e in self.app.browser.entries if not e.is_dir)
        self.assertTrue(all(n.startswith("Trip-") for n in after), after)
        self.assertEqual(len(after), len(names_before))
        self.press("ctrl+z")
        self.assertEqual(sorted(e.name for e in self.app.browser.entries if not e.is_dir), names_before)
        self.assertIn("Rename undone", self.app._toast)

    def test_a_pattern_that_clashes_keeps_the_dialog_open(self):
        self.pick_mode(0)
        self.type("same")
        dialog = self.app.layers[-1]
        self.assertNotEqual(dialog.error, "")
        self.press("enter")
        self.assertFalse(dialog.closed)

    def test_case_modes_apply_at_once(self):
        self.app.browser.handle("select.all")
        self.press("f2")
        for _ in range(3):
            self.press("down")
        self.press("enter")                                   # UPPER CASE
        self.assertTrue(any(e.name.split(".")[0].isupper() for e in self.app.browser.entries if not e.is_dir))

    def test_undo_with_nothing_to_undo(self):
        self.press("ctrl+z")
        self.assertIn("Nothing to undo", self.app._toast)

    def test_undo_brings_back_a_trashed_item(self):
        name = next(e.name for e in self.app.browser.entries if not e.is_dir)
        self.app.browser.focus_name(name)
        self.app.settings_store.set("files.confirm_trash", "never")
        self.press("delete")
        self.settle()
        self.assertNotIn(name, [e.name for e in self.app.browser.entries])
        self.press("ctrl+z")
        self.assertIn(name, [e.name for e in self.app.browser.entries])
