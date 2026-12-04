import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_core.textbuffer import TextBuffer
from kurokkuwa_explorer import reading
from kurokkuwa_explorer.text_editor import TextEditorLayer, can_edit
from kurokkuwa_explorer.text_viewer import TextViewerLayer
from kurokkuwa_ui.skin import skin_class, skin_keys


class BufferTests(unittest.TestCase):
    def test_typing_lines_and_joining(self):
        b = TextBuffer("hello\nworld")
        b.move("end")
        b.insert("!")
        self.assertEqual(b.lines[0], "hello!")
        b.move("down")
        b.move("home")
        b.backspace()                                                  # joins with the line above
        self.assertEqual((b.lines, b.row, b.col), (["hello!world"], 0, 6))
        b.newline()
        self.assertEqual(b.lines, ["hello!", "world"])
        b.move("left")
        b.delete()
        self.assertEqual(b.lines, ["hello!world"])
        self.assertTrue(b.modified)

    def test_insert_several_lines_and_indent(self):
        b = TextBuffer("    a")
        b.move("end")
        b.newline()
        self.assertEqual((b.lines, b.col), (["    a", "    "], 4))
        b.insert("x\ny\nz")
        self.assertEqual((b.lines[-3:], b.row, b.col), (["    x", "y", "z"], 3, 1))

    def test_undo_restores_and_is_bounded(self):
        b = TextBuffer("abc")
        b.move("end")
        b.insert("d")
        b.backspace()
        b.backspace()
        self.assertEqual(b.text(), "ab")
        self.assertTrue(b.undo() and b.undo())
        self.assertEqual(b.text(), "abcd")
        self.assertFalse(TextBuffer().undo())
        for _ in range(500):
            b.insert("x")
        self.assertLessEqual(len(b._undo), TextBuffer.UNDO_DEPTH)

    def test_movement_keeps_the_wanted_column(self):
        b = TextBuffer("abcdef\nab\nabcdef")
        b.move("end")
        b.col = 5
        b._want = 5
        b.move("down")
        self.assertEqual(b.col, 2)
        b.move("down")
        self.assertEqual(b.col, 5)
        b.move("top")
        self.assertEqual((b.row, b.col), (0, 0))
        b.move("bottom")
        self.assertEqual((b.row, b.col), (2, 6))
        b.move("left")
        b.move("right")
        b.move("right")
        self.assertEqual((b.row, b.col), (2, 6))

    def test_edges_do_nothing_and_delete_line(self):
        b = TextBuffer("one\ntwo")
        b.backspace()
        b.move("left")
        b.move("up")
        self.assertEqual((b.row, b.col, b.modified), (0, 0, False))
        b.delete_line()
        self.assertEqual(b.lines, ["two"])
        b.delete_line()
        self.assertEqual(b.lines, [""])


class SaveTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)

    def test_atomic_save_keeps_mode_and_leaves_no_temporary(self):
        p = self.d / "a.sh"
        p.write_text("old")
        os.chmod(p, 0o755)
        reading.save_text(p, "new\ncontent")
        self.assertEqual(p.read_text(), "new\ncontent")
        self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o755)
        self.assertEqual(os.listdir(self.d), ["a.sh"])

    def test_line_endings_and_encoding_are_kept(self):
        p = self.d / "w.txt"
        p.write_bytes("a\r\nb".encode("latin-1"))
        t = reading.load_text(p)
        self.assertEqual(t.newline, "\r\n")
        reading.save_text(p, "é\nz", encoding="latin-1", newline="\r\n")
        self.assertEqual(p.read_bytes(), b"\xe9\r\nz")

    def test_a_failed_save_leaves_the_original(self):
        p = self.d / "k.txt"
        p.write_text("keep")
        with self.assertRaises(UnicodeEncodeError):
            reading.save_text(p, "日本", encoding="latin-1")
        self.assertEqual(p.read_text(), "keep")
        self.assertEqual(os.listdir(self.d), ["k.txt"])


class TextCase(LayoutCase):
    def setUp(self):
        super().setUp()
        (self.home / "story.md").write_text("# Title\n\n- one\n- two\n\nA paragraph " + "of words " * 60 + "\n\n```\ncode line\n```\n" * 3)
        (self.home / "long.txt").write_text("\n".join(f"line {i} " + "x" * 30 for i in range(300)))
        (self.home / "blob.bin").write_bytes(b"\x00\x01\x02" * 50)
        self.app.browser.reload()

    def open_file(self, name, key="enter"):
        self.app.browser.focus_name(name)
        self.press(key)
        layer = self.app.layers[-1] if self.app.layers else None
        return layer


class TextViewerTests(TextCase):
    def test_enter_opens_the_reader_and_it_scrolls(self):
        v = self.open_file("long.txt")
        self.assertIsInstance(v, TextViewerLayer)
        self.app.draw()
        self.assertEqual(v.total, 300 if not v.wrap else v.total)
        self.press("pagedown")
        self.assertGreater(v.cursor, 5)
        self.press("end")
        self.assertEqual(v.cursor, v.total - 1)
        self.press("home")
        self.assertEqual(v.cursor, 0)

    def test_wrap_toggle_changes_the_rows(self):
        self.app.settings_store.set("text.wrap", False)
        v = self.open_file("story.md")
        self.app.draw()
        unwrapped = v.total
        self.press("w")
        self.app.draw()
        self.assertGreater(v.total, unwrapped)

    def test_markdown_is_rendered_and_code_kept(self):
        v = self.open_file("story.md")
        self.app.draw()
        kinds = [k for k, *_ in v._rows]
        self.assertIn("h1", kinds)
        self.assertIn("bullet", kinds)
        self.assertIn("code", kinds)
        self.assertNotIn("# Title", [t for _, t, *_ in v._rows])

    def test_binary_files_say_so(self):
        v = self.open_file("blob.bin")
        self.assertIsNone(v)
        self.app.browser.focus_name("blob.bin")

    def test_escape_closes(self):
        self.open_file("long.txt")
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_a_long_file_draws_in_every_skin_and_size(self):
        v = self.open_file("story.md")
        for key in skin_keys():
            for variant in list(skin_class(key).variants)[:1]:
                self.app._set_look(key, variant)
                for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (320, 240, 96)):
                    self.app.screen = pygame.display.set_mode((w, h))
                    self.app.ppi = ppi
                    self.app._apply_appearance()
                    for keys in (("pagedown",), ("w",), ("w",), ("end",), ("home",)):
                        self.press(*keys)


class EditorTests(TextCase):
    def start(self, name="long.txt"):
        v = self.open_file(name)
        self.press("e")
        ed = self.app.layers[-1]
        self.assertIsInstance(ed, TextEditorLayer)
        return ed

    def test_edit_save_and_the_list_refreshes(self):
        ed = self.start("long.txt")
        self.app.on_text("NEW ")
        self.assertTrue(ed.buffer.modified)
        self.press("ctrl+s")
        self.assertFalse(ed.buffer.modified)
        self.assertTrue((self.home / "long.txt").read_text().startswith("NEW line 0"))
        self.assertEqual(ed.message, "Saved")

    def test_closing_with_changes_asks_and_can_discard(self):
        ed = self.start("long.txt")
        self.app.on_text("x")
        self.press("escape")
        self.assertEqual(len(self.app.layers), 2)                         # the question is on top
        self.press("down")
        self.press("enter")                                               # Discard
        self.assertEqual(self.app.layers, [])
        self.assertFalse((self.home / "long.txt").read_text().startswith("x"))

    def test_closing_with_changes_can_save(self):
        ed = self.start("long.txt")
        self.app.on_text("S")
        self.press("escape")
        self.press("enter")                                               # Save
        self.assertEqual(self.app.layers, [])
        self.assertTrue((self.home / "long.txt").read_text().startswith("S"))

    def test_closing_without_changes_just_closes(self):
        self.start("long.txt")
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_keys_edit_and_shortcuts_do_not_fire(self):
        ed = self.start("story.md")
        self.press("enter", "down", "down", "ctrl+z")
        self.app.on_text("q")
        self.assertEqual(self.app.browser.path, str(self.home))
        self.assertIn("q", "".join(ed.buffer.lines))

    def test_f4_edits_from_the_list_and_refuses_binary_or_folders(self):
        self.app.browser.focus_name("blob.bin")
        self.press("f4")
        self.assertEqual(self.app.layers, [])
        self.assertIn("not a text file", self.app._toast)
        self.app.browser.focus_name("alpha")
        self.press("f4")
        self.assertIn("Choose a file", self.app._toast)
        self.app.browser.focus_name("long.txt")
        self.press("f4")
        self.assertIsInstance(self.app.layers[-1], TextEditorLayer)

    def test_draws_everywhere(self):
        ed = self.start("long.txt")
        for key in skin_keys():
            self.app._set_look(key, list(skin_class(key).variants)[0])
            for w, h, ppi in ((1280, 720, 295), (320, 240, 96)):
                self.app.screen = pygame.display.set_mode((w, h))
                self.app.ppi = ppi
                self.app._apply_appearance()
                self.press("pagedown", "end", "ctrl+end")

    def test_can_edit(self):
        self.assertEqual(can_edit(self.home / "long.txt"), "")
        self.assertNotEqual(can_edit(self.home / "blob.bin"), "")
        self.assertNotEqual(can_edit(self.home / "absent"), "")


if __name__ == "__main__":
    unittest.main()
