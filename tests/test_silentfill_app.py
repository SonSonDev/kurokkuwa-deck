import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_silentfill.app import App
from kurokkuwa_silentfill.client import ApiError, Item
from kurokkuwa_silentfill.connection import Connection, load_connection
from kurokkuwa_silentfill.state import ListState
from kurokkuwa_ui.dialogs import TextInputLayer
from kurokkuwa_ui.metrics import Viewport


def item(i, kind="text", **kw):
    base = dict(id=f"id{i}", kind=kind, title=f"item {i}", body=f"body {i}", mime=None, size=None, number=i, preview=None,
                thumbnail=False, tags=(), pinned=False, created_at="2026-11-28T10:00:00+00:00", expires_at=None)
    return Item(**{**base, **kw})


class FakeClient:
    """Stands in for SilentFillClient: no network, records what the app asks."""
    calls: list = []
    items: list = []
    logged_in = False

    def __init__(self, origin, session=""):
        self.origin, self.session = origin, session
        self.logged_in = session == "good"

    def login(self, passphrase):
        FakeClient.calls.append(("login", passphrase))
        if passphrase != "right":
            raise ApiError(401, "Wrong passphrase.")
        self.logged_in, self.session = True, "good"

    def logout(self):
        FakeClient.calls.append(("logout",))

    def list_items(self, query="", tag=""):
        FakeClient.calls.append(("list", query, tag))
        if not self.logged_in:
            raise ApiError(401, "Sign in.")
        return [i for i in FakeClient.items if query in i.title]

    def default_ttl(self):
        return 3600

    def upload(self, path, ttl_seconds=None, progress=None, cancel=None, sleep=None):
        from kurokkuwa_silentfill.client import Cancelled
        FakeClient.calls.append(("upload", path.name, ttl_seconds))
        if path.name == "slow.bin":
            progress(5, 10)
            if not cancel.wait(5):
                raise AssertionError("never cancelled")
            raise Cancelled()
        progress(path.stat().st_size, path.stat().st_size)
        return item(98, "file", title=path.name)

    def create(self, content, ttl_seconds=None):
        FakeClient.calls.append(("create", content, ttl_seconds))
        return item(99)

    def delete(self, item_id):
        FakeClient.calls.append(("delete", item_id))

    def tags(self):
        return [{"tag": "work", "count": 1}]

    def download(self, item_id, folder, name, progress=None, cancel=None, size=0):
        FakeClient.calls.append(("download", item_id, name))
        target = folder / name
        target.write_text("data")
        return target

    def thumbnail(self, item_id):
        raise ApiError(404, "none")

    def text_preview(self, item_id):
        return "hello"


class AppTests(unittest.TestCase):
    def setUp(self):
        FakeClient.calls, FakeClient.items = [], [item(1), item(2, "link", body="https://example.org"), item(3, "file", title="a.txt", size=4)]
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = self.root / "cfg"
        self.screen = pygame.display.set_mode((1280, 720))
        conn = self.cfg / "connection.json"
        Connection("https://drive.example.org", "good").save(conn)
        self.app = App(self.screen, cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295, client_factory=FakeClient,
                       downloads=self.root / "dl")
        self.addCleanup(self.app.worker.stop)

    def settle(self):
        for _ in range(100):
            self.app.tick()
            if not self.app.worker.pending:
                break
            time.sleep(0.01)
        self.app.tick()

    def wait_until(self, condition):
        for _ in range(300):
            self.app.tick()
            if condition():
                return
            time.sleep(0.01)
        self.fail("timed out")

    def press(self, *chords):
        for c in chords:
            self.app.on_chord(c)
        self.settle()

    def start(self):
        self.app.start()
        self.settle()

    def test_start_loads_the_list_with_the_saved_session(self):
        self.start()
        self.assertEqual([i.id for i in self.app.state.shown], ["id1", "id2", "id3"])
        self.assertEqual(self.app.layers, [])

    def test_first_run_asks_for_the_address_then_the_passphrase(self):
        (self.cfg / "connection.json").unlink()
        app = App(self.screen, cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295, client_factory=FakeClient)
        self.addCleanup(app.worker.stop)
        app.start()
        self.assertIsInstance(app.layers[-1], TextInputLayer)
        app.layers[-1].field.set("drive.example.org/secret/")
        app.on_chord("enter")
        for _ in range(50):
            app.tick()
            time.sleep(0.01)
        self.assertEqual(load_connection(self.cfg / "connection.json").origin, "https://drive.example.org")
        self.assertEqual(len(app.layers), 1, "the passphrase prompt is open")

    def test_wrong_then_right_passphrase_keeps_only_the_session(self):
        Connection("https://drive.example.org", "").save(self.cfg / "connection.json")
        app = App(self.screen, cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295, client_factory=FakeClient)
        self.addCleanup(app.worker.stop)
        app.start()
        for _ in range(30):
            app.tick()
            time.sleep(0.01)
        for attempt, ok in (("bad", False), ("right", True)):
            layer = app.layers[-1]
            layer.field.set(attempt)
            app.on_chord("enter")
            for _ in range(50):
                app.tick()
                time.sleep(0.01)
            self.assertEqual(bool(app.layers), not ok)
        saved = (self.cfg / "connection.json").read_text()
        self.assertIn('"good"', saved)
        self.assertNotIn("right", saved)
        self.assertEqual(oct((self.cfg / "connection.json").stat().st_mode & 0o777), "0o600")
        self.assertEqual(len(app.state.shown), 3)

    def test_enter_copies_a_text_and_downloads_a_file(self):
        copied = []
        import kurokkuwa_silentfill.app as module
        original = module.copy_to_clipboard
        module.copy_to_clipboard = lambda text, *a, **k: copied.append(text)
        self.addCleanup(setattr, module, "copy_to_clipboard", original)
        self.start()
        self.press("enter")
        self.assertEqual(copied, ["body 1"])
        self.press("down", "down", "enter")
        self.wait_until(lambda: self.app.transfer is None)      # the download runs in its own thread
        self.assertEqual((self.root / "dl" / "a.txt").read_text(), "data")

    def test_delete_asks_first_and_removes_the_item(self):
        self.start()
        self.press("delete")
        self.assertEqual(len(self.app.layers), 1)
        self.press("down", "enter")                      # "Delete"
        self.assertIn(("delete", "id1"), FakeClient.calls)
        self.assertEqual([i.id for i in self.app.state.shown], ["id2", "id3"])

    def test_cancelling_the_confirmation_keeps_the_item(self):
        self.start()
        self.press("delete", "escape")
        self.assertNotIn(("delete", "id1"), FakeClient.calls)
        self.assertEqual(len(self.app.state.shown), 3)

    def test_filters_and_search(self):
        self.start()
        self.press("]")
        self.assertEqual(self.app.state.filter, "file")
        self.assertEqual([i.id for i in self.app.state.shown], ["id3"])
        self.press("[", "ctrl+f")
        self.app.layers[-1].field.set("2")
        self.press("enter")
        self.assertEqual(self.app.state.query, "2")
        self.assertEqual([i.id for i in self.app.state.shown], ["id2"])

    def test_every_state_renders_at_several_sizes(self):
        self.start()
        for size in ((1280, 720), (720, 1280), (800, 480), (1920, 1080)):
            self.app.screen = pygame.display.set_mode(size)
            self.app._apply_appearance()
            for chords in ((), ("down",), ("shift+/",), ("escape",), ("tab",), ("escape",)):
                self.press(*chords)
        self.assertEqual(self.app.layers, [])

    def test_session_ended_asks_for_the_passphrase_again(self):
        self.start()
        FakeClient.logged_in = False
        self.app.client.logged_in = False
        self.press("f5")
        self.assertEqual(len(self.app.layers), 1)

    def test_link_opening_refuses_anything_but_web_addresses(self):
        FakeClient.items = [item(1, "link", body="file:///etc/passwd")]
        self.start()
        import kurokkuwa_silentfill.app as module
        opened = []
        original = module.open_in_browser
        module.open_in_browser = lambda url, *a, **k: opened.append(url) or True
        self.addCleanup(setattr, module, "open_in_browser", original)
        self.press("ctrl+o")
        self.assertEqual(opened, [])


class UploadAppTests(AppTests):
    def send_path(self, name, content=b"data"):
        path = self.root / name
        path.write_bytes(content)
        self.press("ctrl+u")
        self.app.layers[-1].field.set(str(path))
        self.app.on_chord("enter")
        return path

    def test_upload_sends_the_file_with_the_default_lifetime_and_refreshes(self):
        self.start()
        self.send_path("notes.txt")
        self.wait_until(lambda: self.app.transfer is None and ("upload", "notes.txt", 3600) in FakeClient.calls)
        self.assertEqual(self.app.layers, [])
        self.wait_until(lambda: sum(1 for c in FakeClient.calls if c[0] == "list") >= 2)

    def test_bad_paths_are_explained_and_keep_the_dialog_open(self):
        self.start()
        for text, expected in (("/no/such/file", "No such file"), (str(self.root), "This is a folder")):
            self.press("ctrl+u")
            layer = self.app.layers[-1]
            layer.field.set(text)
            self.app.on_chord("enter")
            self.assertEqual(layer.error, expected)
            self.press("escape")
        empty = self.root / "empty.txt"
        empty.write_bytes(b"")
        self.press("ctrl+u")
        self.app.layers[-1].field.set(str(empty))
        self.app.on_chord("enter")
        self.assertEqual(self.app.layers[-1].error, "The file is empty")
        self.assertFalse([c for c in FakeClient.calls if c[0] == "upload"])

    def test_escape_cancels_a_running_upload(self):
        self.start()
        self.send_path("slow.bin")
        self.wait_until(lambda: self.app.transfer is not None and self.app.transfer.sent == 5)
        self.app.draw()                                   # the footer shows the progress
        self.press("escape")
        self.wait_until(lambda: self.app.transfer is None)
        self.assertIn("cancelled", self.app._toast.lower())

    def test_a_download_shows_its_progress_in_the_footer_and_frees_the_slot(self):
        from kurokkuwa_silentfill.transfer import TransferJob
        job = TransferJob("movie.mp4", down=True)
        self.start()
        self.app.transfer = job
        self.assertEqual(self.app._transfer_label(), "downloading movie.mp4 0 B")      # size unknown: the amount so far
        job.progress(512, 2048)
        self.assertEqual(self.app._transfer_label(), "downloading movie.mp4 25 %")
        job.down = False
        self.assertEqual(self.app._transfer_label(), "sending movie.mp4 25 %")
        self.app.transfer = None
        self.assertEqual(self.app._transfer_label(), "")

    def test_only_one_upload_at_a_time(self):
        self.start()
        self.send_path("slow.bin")
        self.wait_until(lambda: self.app.transfer is not None)
        self.send_path("other.txt")
        self.assertEqual([c for c in FakeClient.calls if c[0] == "upload"], [("upload", "slow.bin", 3600)])
        self.app.transfer.cancel.set()
        self.wait_until(lambda: self.app.transfer is None)


class LocalFilesTests(unittest.TestCase):
    def test_tab_completion(self):
        from kurokkuwa_silentfill.localfiles import complete_path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Photos").mkdir()
            (root / "Photo-notes.txt").write_text("x")
            (root / ".secret").write_text("x")
            (root / "Music").mkdir()
            self.assertEqual(complete_path(f"{root}/Ph"), f"{root}/Photo")
            self.assertEqual(complete_path(f"{root}/Mu"), f"{root}/Music/")
            self.assertEqual(complete_path(f"{root}/"), f"{root}/")        # several choices, nothing in common
            self.assertEqual(complete_path(f"{root}/.s"), f"{root}/.secret")
            self.assertEqual(complete_path(f"{root}/zzz"), f"{root}/zzz")


class ServerChangeTests(AppTests):
    def test_changing_the_server_drops_the_old_session(self):
        self.start()
        self.press("ctrl+shift+s")
        self.app.layers[-1].field.set("other.example.org/x")
        self.press("enter")
        saved = load_connection(self.cfg / "connection.json")
        self.assertEqual((saved.origin, saved.session), ("https://other.example.org", ""))
        self.assertEqual(len(self.app.layers), 1, "asks for the passphrase of the new server")

    def test_keeping_the_same_server_keeps_the_session(self):
        self.start()
        self.press("ctrl+shift+s", "enter")
        self.assertEqual(load_connection(self.cfg / "connection.json").session, "good")

    def test_server_option_with_another_address_forgets_the_session(self):
        app = App(self.screen, server="https://new.example.org/path", cfg_dir=self.cfg, shared_dir=self.cfg / "shared", ppi=295,
                  client_factory=FakeClient)
        self.addCleanup(app.worker.stop)
        self.assertEqual((app.connection.origin, app.connection.session), ("https://new.example.org", ""))


class FakeProc:
    def __init__(self, code=0, hang=False):
        import io
        self.stdin, self.code, self.hang, self.killed = io.BytesIO(), code, hang, False
        self.stdin.close = lambda: None

    def wait(self, timeout=None):
        if self.hang:
            import subprocess
            raise subprocess.TimeoutExpired("x", timeout)
        return self.code

    def kill(self):
        self.killed = True


class ClipboardTests(unittest.TestCase):
    def test_wayland_session_never_starts_xclip(self):
        """xclip under Wayland launches Xwayland, which hung and froze the device."""
        from kurokkuwa_silentfill.system import copy_to_clipboard, read_clipboard
        started = []

        def popen(cmd, **kw):
            started.append(cmd[0])
            raise FileNotFoundError
        env = {"WAYLAND_DISPLAY": "w", "DISPLAY": ":0"}
        self.assertEqual(copy_to_clipboard("x", env, popen), "wl-copy is not installed")
        self.assertEqual(read_clipboard(env, lambda cmd, **k: started.append(cmd[0]) or (_ for _ in ()).throw(OSError())), "")
        self.assertEqual(set(started), {"wl-copy", "wl-paste"})

    def test_plain_x_session_uses_xclip(self):
        from kurokkuwa_silentfill.system import copy_to_clipboard
        started = []
        self.assertIsNone(copy_to_clipboard("x", {"DISPLAY": ":0"}, lambda cmd, **k: started.append(cmd[0]) or FakeProc()))
        self.assertEqual(started, ["xclip"])

    def test_a_tool_that_never_answers_is_killed_and_reported(self):
        from kurokkuwa_silentfill.system import copy_to_clipboard
        proc = FakeProc(hang=True)
        self.assertEqual(copy_to_clipboard("x", {"DISPLAY": ":0"}, lambda *a, **k: proc), "xclip did not answer")
        self.assertTrue(proc.killed)

    def test_reasons(self):
        from kurokkuwa_silentfill.system import copy_to_clipboard
        self.assertEqual(copy_to_clipboard("x", {}), "no display")
        self.assertEqual(copy_to_clipboard("x", {"WAYLAND_DISPLAY": "w"}, lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError())),
                         "wl-copy is not installed")


class StateTests(unittest.TestCase):
    def test_the_cursor_follows_the_same_item_after_a_refresh(self):
        st = ListState()
        st.set_items([item(1), item(2), item(3)])
        st.cursor = 1
        st.set_items([item(0), item(1), item(2), item(3)])
        self.assertEqual(st.current.id, "id2")

    def test_cursor_stays_in_range_when_items_vanish(self):
        st = ListState()
        st.set_items([item(1), item(2), item(3)])
        st.cursor = 2
        st.set_items([item(1)])
        self.assertEqual(st.cursor, 0)
        st.set_items([])
        self.assertIsNone(st.current)

    def test_paging_and_ends(self):
        st = ListState()
        st.set_items([item(i) for i in range(30)])
        vp = Viewport(rows=8)
        st.move("nav.page_down", vp)
        self.assertEqual(st.cursor, 8)
        st.move("nav.last", vp)
        self.assertEqual((st.cursor, st.top), (29, 22))
        st.move("nav.first", vp)
        self.assertEqual((st.cursor, st.top), (0, 0))

    def test_pinned_filter(self):
        st = ListState()
        st.set_items([item(1), item(2, pinned=True)])
        st.set_filter("pinned")
        self.assertEqual([i.id for i in st.shown], ["id2"])


if __name__ == "__main__":
    unittest.main()
