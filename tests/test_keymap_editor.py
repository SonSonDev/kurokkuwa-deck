import unittest

from kurokkuwa_core.keymap import Keymap
from kurokkuwa_core.keymap_editor import KeymapEditor
from kurokkuwa_explorer.actions import ACTIONS, CONTEXTS


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.saved = []
        self.km = Keymap(ACTIONS, CONTEXTS)
        self.ed = KeymapEditor(self.km, lambda k: self.saved.append(k.to_dict()))

    def select(self, action_id):
        self.ed.cursor = [a.id for a in self.ed.actions].index(action_id)

    def test_grouped_by_context_in_registry_order(self):
        ids = [a.id for a in self.ed.actions]
        self.assertEqual(ids[0], "app.help")
        self.assertLess(ids.index("nav.up"), ids.index("browser.open"))
        self.assertEqual(set(ids), set(self.km.actions))

    def test_rebind_replaces_and_saves(self):
        self.select("file.copy")
        self.ed.begin_capture()
        self.assertTrue(self.ed.wants_raw_keys)
        self.ed.raw_chord("f9")
        self.assertEqual((self.ed.mode, self.km.keys_for("file.copy")), ("browse", ("f9",)))
        self.assertEqual(len(self.saved), 1)

    def test_add_keeps_existing(self):
        self.select("file.copy")
        self.ed.begin_capture(add=True)
        self.ed.raw_chord("f9")
        self.assertEqual(self.km.keys_for("file.copy"), ("ctrl+c", "f9"))

    def test_escape_cancels_capture(self):
        self.select("file.copy")
        self.ed.begin_capture()
        self.ed.raw_chord("escape")
        self.assertEqual((self.ed.mode, self.km.keys_for("file.copy"), self.saved), ("browse", ("ctrl+c",), []))

    def test_conflict_asks_then_takes(self):
        self.select("file.copy")
        self.ed.begin_capture()
        self.ed.raw_chord("ctrl+x")  # belongs to "file.cut"
        self.assertEqual(self.ed.mode, "confirm")
        self.assertIn("Cut", self.ed.message)
        self.assertEqual(self.km.keys_for("file.copy"), ("ctrl+c",))  # nothing changed yet
        self.ed.raw_chord("enter")
        self.assertEqual(self.km.keys_for("file.copy"), ("ctrl+x",))
        self.assertEqual(self.km.keys_for("file.cut"), ())
        self.assertEqual(self.ed.mode, "browse")

    def test_conflict_declined(self):
        self.select("file.copy")
        self.ed.begin_capture()
        self.ed.raw_chord("ctrl+x")
        self.ed.raw_chord("escape")
        self.assertEqual((self.ed.mode, self.km.keys_for("file.copy"), self.km.keys_for("file.cut")),
                         ("browse", ("ctrl+c",), ("ctrl+x",)))

    def test_reserved_chord_message(self):
        self.select("file.copy")
        self.ed.begin_capture()
        self.ed.raw_chord("ctrl+alt+h")
        self.assertEqual(self.ed.mode, "browse")
        self.assertIn("reserved", self.ed.message)

    def test_clear_reset_and_reset_all(self):
        self.select("file.copy")
        self.ed.clear()
        self.assertEqual(self.km.keys_for("file.copy"), ())
        self.ed.reset()
        self.assertEqual(self.km.keys_for("file.copy"), ("ctrl+c",))
        self.ed.clear()
        self.ed.reset_all()
        self.assertFalse(self.km.is_customized("file.copy"))

    def test_save_failure_is_reported(self):
        def boom(_):
            raise OSError("disk full")
        ed = KeymapEditor(Keymap(ACTIONS, CONTEXTS), boom)
        ed.clear()
        self.assertIn("disk full", ed.message)

    def test_cursor_is_clamped(self):
        self.ed.move(-5)
        self.assertEqual(self.ed.cursor, 0)
        self.ed.last()
        self.assertEqual(self.ed.cursor, len(self.ed.actions) - 1)


if __name__ == "__main__":
    unittest.main()
