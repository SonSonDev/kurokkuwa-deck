"""The explorer asked to choose media for another app: the rules (Picker) and the whole thing in the real app and command line."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_files.app import App
from kurokkuwa_files.picking import ALLOWED, Picker
from kurokkuwa_files.trash import Trash
from kurokkuwa_media.filekinds import kind_of
from kurokkuwa_media.pick import EXIT_CANCELLED, EXIT_CHOSEN, PickRequest, read_result

SRC = Path(__file__).resolve().parent.parent / "src"


def entry(path, is_dir=False):
    return SimpleNamespace(path=path, name=os.path.basename(path), is_dir=is_dir, kind="other" if is_dir else kind_of(path))


class FakeBrowser:
    def __init__(self, entries, path="/lib", cursor=0):
        self.entries, self.path, self.cursor = entries, path, cursor
        self.selected, self.filter, self.results, self.toggled = set(), "", None, 0

    @property
    def current(self):
        return self.entries[self.cursor] if self.entries else None

    def handle(self, action, vp):
        if action == "select.toggle":
            self.toggled += 1
            self.selected ^= {self.current.path}


class PickerRules(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.result = Path(tmp.name) / "r.json"
        self.toasts = []
        self.entries = [entry("/lib/sub", True), entry("/lib/a.cbz"), entry("/lib/b.cbz"), entry("/lib/pic.jpg")]

    def picker(self, **kw):
        return Picker(PickRequest(**kw), self.result, "/lib")

    def ask(self, picker, action, browser):
        return picker.intercept(action, browser, self.toasts.append)

    def test_a_single_comic_is_chosen_with_enter(self):
        p = self.picker(kind="comic")
        b = FakeBrowser(self.entries, cursor=1)
        self.assertTrue(self.ask(p, "browser.open", b))
        self.assertEqual((p.outcome, p.exit_code, read_result(self.result)), ("chosen", EXIT_CHOSEN, ["/lib/a.cbz"]))

    def test_a_file_of_another_kind_is_refused_and_a_folder_is_entered(self):
        p = self.picker(kind="comic")
        self.assertTrue(self.ask(p, "browser.open", FakeBrowser(self.entries, cursor=3)))
        self.assertEqual((p.outcome, len(self.toasts)), (None, 1))
        self.assertFalse(self.ask(p, "browser.open", FakeBrowser(self.entries, cursor=0)))     # False: the app enters the folder

    def test_several_files_are_selected_with_enter_and_confirmed_with_start(self):
        p = self.picker(kind="comic", multiple=True)
        b = FakeBrowser(self.entries, cursor=1)
        self.ask(p, "browser.open", b)
        b.cursor = 2
        self.ask(p, "browser.open", b)
        self.assertEqual((p.outcome, b.toggled), (None, 2))
        self.ask(p, "pick.confirm", b)
        self.assertEqual(read_result(self.result), ["/lib/a.cbz", "/lib/b.cbz"])

    def test_confirm_with_nothing_selected_takes_the_file_under_the_cursor_or_says_so(self):
        p = self.picker(kind="comic", multiple=True)
        self.ask(p, "pick.confirm", FakeBrowser(self.entries, cursor=3))                      # a picture: not wanted
        self.assertEqual((p.outcome, self.toasts[-1]), (None, "Nothing to choose here"))
        self.ask(p, "pick.confirm", FakeBrowser(self.entries, cursor=2))
        self.assertEqual(read_result(self.result), ["/lib/b.cbz"])

    def test_selected_files_of_the_wrong_kind_are_left_out(self):
        p = self.picker(kind="comic", multiple=True)
        b = FakeBrowser(self.entries, cursor=1)
        b.selected = {"/lib/a.cbz", "/lib/pic.jpg", "/lib/sub"}
        self.ask(p, "pick.confirm", b)
        self.assertEqual(read_result(self.result), ["/lib/a.cbz"])

    def test_folders_mode_chooses_the_folder_under_the_cursor_or_the_current_one(self):
        p = self.picker(dirs=True)
        self.ask(p, "pick.confirm", FakeBrowser(self.entries, cursor=0))
        self.assertEqual(read_result(self.result), ["/lib/sub"])
        p2 = self.picker(dirs=True)
        self.ask(p2, "pick.confirm", FakeBrowser(self.entries, cursor=1))                     # on a file: the folder itself
        self.assertEqual(read_result(self.result), ["/lib"])

    def test_enter_chooses_a_folder_and_right_goes_in(self):
        p = self.picker(dirs=True)
        self.assertFalse(self.ask(p, "nav.right", FakeBrowser(self.entries, cursor=0)))        # the browser goes in
        self.assertTrue(self.ask(p, "browser.open", FakeBrowser(self.entries, cursor=0)))
        self.assertEqual(read_result(self.result), ["/lib/sub"])

    def test_enter_in_an_empty_folder_chooses_it_and_on_a_file_says_no(self):
        p = self.picker(dirs=True)
        self.ask(p, "browser.open", FakeBrowser([], cursor=0))
        self.assertEqual(read_result(self.result), ["/lib"])
        p2 = self.picker(dirs=True)
        toasts = []
        p2.intercept("browser.open", FakeBrowser(self.entries, cursor=1), toasts.append)
        self.assertEqual((toasts, p2.outcome), (["Not what is asked for"], None))

    def test_several_folders_are_ticked_with_enter_and_confirmed(self):
        p = self.picker(dirs=True, multiple=True)
        b = FakeBrowser(self.entries, cursor=0)
        self.ask(p, "browser.open", b)
        self.assertEqual((b.toggled, p.outcome), (1, None))
        b.selected = {"/lib/sub"}
        self.ask(p, "pick.confirm", b)
        self.assertEqual(read_result(self.result), ["/lib/sub"])

    def test_the_vault_can_be_opened_while_choosing(self):
        self.assertFalse(self.ask(self.picker(dirs=True), "vault.toggle", FakeBrowser(self.entries)))     # left to the application

    def test_escape_goes_up_then_cancels_at_the_start_folder(self):
        p = self.picker()
        self.assertFalse(self.ask(p, "nav.cancel", FakeBrowser(self.entries, path="/lib/sub")))   # up one folder
        busy = FakeBrowser(self.entries)
        busy.selected = {"/lib/a.cbz"}
        self.assertFalse(self.ask(p, "nav.cancel", busy))                                        # first clears the selection
        self.assertTrue(self.ask(p, "nav.cancel", FakeBrowser(self.entries, path="/lib")))
        self.assertEqual((p.outcome, p.exit_code), ("cancelled", EXIT_CANCELLED))
        self.assertFalse(self.result.exists())

    def test_nothing_that_changes_files_is_allowed(self):
        for action in ("file.delete", "file.rename", "browser.new_folder", "browser.new_file", "file.cut", "file.paste",
                       "app.menu", "browser.gallery", "browser.edit", "app.settings", "app.keymap", "browser.trash_view"):
            self.assertNotIn(action, ALLOWED, action)
            p = self.picker()
            self.assertTrue(self.ask(p, action, FakeBrowser(self.entries)), action)
            self.assertEqual(p.outcome, None)
        self.assertEqual(len(self.toasts), 12)

    def test_selecting_needs_the_multiple_mode(self):
        p = self.picker()
        self.assertTrue(self.ask(p, "select.toggle", FakeBrowser(self.entries)))
        self.assertEqual(self.toasts, ["Not available while choosing"])
        self.assertFalse(self.ask(self.picker(multiple=True), "select.toggle", FakeBrowser(self.entries)))

    def test_what_cannot_be_chosen_is_dimmed(self):
        p = self.picker(kind="comic")
        self.assertEqual(p.dimmed(self.entries), {"/lib/pic.jpg"})
        self.assertEqual(self.picker(dirs=True).dimmed(self.entries), {"/lib/a.cbz", "/lib/b.cbz", "/lib/pic.jpg"})

    def test_banners_and_hints(self):
        self.assertEqual(self.picker(kind="comic").banner(), "Choose a comic")
        self.assertEqual(self.picker(kind="image", multiple=True).banner(), "Choose pictures")
        self.assertEqual(self.picker().banner(), "Choose a file")
        self.assertEqual(self.picker(dirs=True).banner(), "Choose a folder")
        self.assertNotIn("Start", self.picker(dirs=True).hint())             # that button goes home: the hint does not name it

    def test_a_finished_picker_ignores_everything_else(self):
        p = self.picker()
        p.cancel()
        self.assertTrue(self.ask(p, "browser.open", FakeBrowser(self.entries, cursor=1)))
        self.assertFalse(self.result.exists())


class PickInTheApp(LayoutCase):
    def app_for(self, **request):
        self.result = self.root / "result.json"
        app = App(self.screen, start_dir=str(self.home), cfg_dir=self.root / "c2", shared_dir=self.root / "s2", ppi=self.SIZE[2],
                  trash=Trash(self.root / "Trash", uid=1000), pick=PickRequest(**request), pick_result=self.result)
        self.addCleanup(app.preview.stop)
        app.settings_store.set("explorer.preview_delay", 0)
        return app

    def test_choosing_a_file_ends_the_app_with_the_result_and_exit_code_0(self):
        (self.home / "book.cbz").write_bytes(b"x")
        app = self.app_for(kind="comic")
        app.draw()
        self.assertEqual(app.picker.banner(), "Choose a comic")
        app.browser.focus_name("book.cbz")
        app.on_chord("enter")
        self.assertFalse(app.running)
        self.assertEqual((app.exit_code, read_result(self.result)), (EXIT_CHOSEN, [str(self.home / "book.cbz")]))

    def test_enter_on_a_folder_goes_in_and_escape_comes_back_then_cancels(self):
        app = self.app_for(kind="comic")
        app.browser.focus_name("alpha")
        app.on_chord("enter")
        self.assertTrue(app.browser.path.endswith("alpha"))
        app.on_chord("escape")
        self.assertEqual(app.browser.path, str(self.home))
        self.assertTrue(app.running)
        app.on_chord("escape")
        self.assertFalse(app.running)
        self.assertEqual(app.exit_code, EXIT_CANCELLED)
        self.assertFalse(self.result.exists())

    def test_the_actions_that_change_files_do_nothing(self):
        app = self.app_for(kind="comic")
        before = sorted(os.listdir(self.home))
        for chord in ("delete", "f2", "ctrl+shift+n", "ctrl+x", "ctrl+g"):
            app.on_chord(chord)
        self.assertEqual((sorted(os.listdir(self.home)), app.layers, app.running), (before, [], True))

    def test_closing_the_window_without_choosing_is_a_cancellation(self):
        app = self.app_for(kind="comic")
        self.assertEqual(app.exit_code, EXIT_CANCELLED)

    def test_start_chooses_the_folder_in_folder_mode_and_draws_the_banner(self):
        app = self.app_for(dirs=True)
        app.draw()
        app.browser.focus_name("beta")
        app.on_chord("pause")                                                                  # the Start button
        self.assertEqual((app.exit_code, read_result(self.result)), (EXIT_CHOSEN, [str(self.home / "beta")]))

    def test_the_confirm_key_does_nothing_in_a_normal_run(self):
        self.app.on_chord("pause")
        self.assertTrue(self.app.running)
        self.assertEqual(self.app.layers, [])


class CommandLine(unittest.TestCase):
    """The real command line: arguments are checked before any window opens."""
    def run_cli(self, *args):
        env = {**os.environ, "PYTHONPATH": str(SRC), "SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}
        return subprocess.run([sys.executable, "-m", "kurokkuwa_files", *args], env=env, capture_output=True, text=True, timeout=60)

    def test_pick_needs_a_result_file(self):
        r = self.run_cli("--pick")
        self.assertEqual(r.returncode, 2)
        self.assertIn("--result", r.stderr)

    def test_an_unknown_kind_or_a_missing_start_folder_is_refused(self):
        self.assertEqual(self.run_cli("--pick", "--result", "/tmp/x.json", "--kind", "books").returncode, 2)
        r = self.run_cli("--pick", "--result", "/tmp/x.json", "--start", "/no/such/folder")
        self.assertEqual(r.returncode, 2)
        self.assertIn("not a folder", r.stderr)


class WindowIdentity(unittest.TestCase):
    """Each entry of the launcher that starts the explorer gets its own window class and title: the launcher follows apps by
    class, and an explorer kept in the background must not be taken for the Gallery."""
    def args(self, *argv):
        import argparse
        ns = argparse.Namespace(gallery=False, pick=False, wm_class=None, title=None)
        for a in argv:
            if a.startswith("--") and "=" not in a:
                setattr(ns, a[2:].replace("-", "_"), True)
        for a in argv:
            if a.startswith("--wm-class="):
                ns.wm_class = a.split("=", 1)[1]
            if a.startswith("--title="):
                ns.title = a.split("=", 1)[1]
        return ns

    def test_each_purpose_has_its_own_class(self):
        from kurokkuwa_files.__main__ import window_identity
        classes = {window_identity(self.args())[0], window_identity(self.args("--gallery"))[0], window_identity(self.args("--pick"))[0]}
        self.assertEqual(len(classes), 3)
        self.assertEqual(window_identity(self.args())[0], "kurokkuwa-files")                 # the explorer keeps its own
        self.assertEqual(window_identity(self.args("--gallery")), ("kurokkuwa-gallery", "Kurokkuwa Gallery"))

    def test_an_explicit_class_and_title_win(self):
        from kurokkuwa_files.__main__ import window_identity
        self.assertEqual(window_identity(self.args("--gallery", "--wm-class=kurokkuwa-comics", "--title=Kurokkuwa Comics")),
                         ("kurokkuwa-comics", "Kurokkuwa Comics"))


if __name__ == "__main__":
    unittest.main()
