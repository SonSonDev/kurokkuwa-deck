import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_explorer import opener

GIO = """Default application for “image/jpeg”: eom.desktop
Registered applications:
\teom.desktop
\tfirefox.desktop
\tghost.desktop
Recommended applications:
\teom.desktop
\tfirefox.desktop
"""


class OpenerTests(unittest.TestCase):
    def test_mime(self):
        self.assertEqual(opener.mime_of("a.jpg"), "image/jpeg")
        self.assertEqual(opener.mime_of("a.toml"), "text/plain") if opener.mimetypes.guess_type("a.toml")[0] is None else None
        self.assertEqual(opener.mime_of("weird.zzz9"), "application/octet-stream")

    def test_parse_gio(self):
        d, ids = opener.parse_gio_mime(GIO)
        self.assertEqual((d, ids), ("eom.desktop", ["eom.desktop", "firefox.desktop", "ghost.desktop"]))
        self.assertEqual(opener.parse_gio_mime("No default applications for “x/y”\n"), ("", []))
        self.assertEqual(opener.parse_gio_mime(""), ("", []))

    def test_apps_for_skips_entries_without_a_desktop_file(self):
        with tempfile.TemporaryDirectory() as t:
            for n, name in (("eom.desktop", "Eye of MATE"), ("firefox.desktop", "")):
                Path(t, n).write_text("[Desktop Entry]\n" + (f"Name={name}\n" if name else ""))
            apps = opener.apps_for("a.jpg", lambda c: (0, GIO), (t,))
        self.assertEqual([(a.desktop_id, a.name) for a in apps], [("eom.desktop", "Eye of MATE"), ("firefox.desktop", "firefox")])

    def test_commands(self):
        got = []
        self.assertEqual(opener.open_default("/x/a.jpg", got.append), "")
        self.assertEqual(opener.open_with(opener.App("e.desktop", "E", "/p/e.desktop"), ["/a", "/b"], got.append), "")
        self.assertEqual(got, [["xdg-open", "/x/a.jpg"], ["gio", "launch", "/p/e.desktop", "/a", "/b"]])
        def fail(cmd): raise FileNotFoundError(2, "No such file")
        self.assertEqual(opener.open_default("/x", fail), "No such file")


class OpenAppTests(LayoutCase):
    def setUp(self):
        super().setUp()
        self.started = []
        self.app.nav.spawn = self.started.append
        self.app.nav.run_gio = lambda cmd: (0, GIO)

    def test_enter_on_a_file_opens_it_with_the_default_application(self):
        self.app.settings_store.set("explorer.builtin_viewers", False)
        self.app.browser.focus_name("file01.txt")
        self.press("enter")
        self.assertEqual(self.started, [["xdg-open", str(self.home / "file01.txt")]])
        self.assertIn("Opening", self.app._toast)

    def test_open_with_lists_applications_and_launches_the_chosen_one(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "eom.desktop").write_text("[Desktop Entry]\nName=Eye\n")
            real = opener.apps_for
            opener.apps_for = lambda name, run=None, dirs=(t,): real(name, run, dirs)
            self.addCleanup(setattr, opener, "apps_for", real)
            self.app.browser.focus_name("file02.txt")
            self.press("shift+enter")
            layer = self.app.layers[-1]
            self.assertEqual([r.label for r in layer._rows()], ["Eye"])
            self.press("enter")
        self.assertEqual(self.started[0][:2], ["gio", "launch"])
        self.assertEqual(self.started[0][-1], str(self.home / "file02.txt"))

    def test_open_with_on_a_folder_explains(self):
        self.app.browser.focus_name("alpha")
        self.press("shift+enter")
        self.assertIn("Choose a file", self.app._toast)

    def test_show_every_file_of_a_type(self):
        from PIL import Image
        Image.new("RGB", (4, 4)).save(self.home / "alpha" / "deep.png")
        self.press("ctrl+shift+k")
        self.press("enter")                                   # first entry: pictures
        b = self.app.browser
        b.results.source.wait()
        self.app.draw()
        self.assertEqual([e.name for e in b.entries], ["deep.png"])
        self.assertIn("Pictures", b.results.title)
        self.press("escape")
        self.assertIsNone(b.results)


if __name__ == "__main__":
    unittest.main()
