import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core.textfield import TextField
from kurokkuwa_ui.dialogs import TextInputLayer, choice_layer
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys


class TextFieldTests(unittest.TestCase):
    def test_typing_and_deleting(self):
        f = TextField()
        f.insert("hello")
        f.handle_chord("left")
        f.handle_chord("left")
        f.insert("XY")
        self.assertEqual((f.value, f.cursor), ("helXYlo", 5))
        f.backspace()
        f.delete()
        self.assertEqual(f.value, "helXo")
        f.handle_chord("home")
        f.handle_chord("delete")
        self.assertEqual(f.value, "elXo")

    def test_control_characters_and_the_length_limit(self):
        f = TextField(max_len=5)
        f.insert("a\tb\nc\x00d")
        self.assertEqual(f.value, "abcd")
        f.insert("efgh")
        self.assertEqual(f.value, "abcde")

    def test_selection_is_replaced_by_typing(self):
        f = TextField()
        f.set("photo.jpg", select="stem")
        self.assertEqual(f.selection, (0, 5))
        f.insert("holiday")
        self.assertEqual(f.value, "holiday.jpg")
        f.set("noext", select="stem")
        self.assertEqual(f.selection, (0, 5))
        f.set(".hidden", select="stem")
        self.assertEqual(f.selection, (0, 7))                 # a leading dot is not an extension
        f.set("a.tar.gz", select="stem")
        self.assertEqual(f.selection, (0, 5))

    def test_shift_extends_and_arrows_collapse(self):
        f = TextField("abcdef")
        f.handle_chord("shift+left")
        f.handle_chord("shift+left")
        self.assertEqual(f.selection, (4, 6))
        f.handle_chord("left")
        self.assertEqual((f.selection, f.cursor), (None, 4))
        f.handle_chord("ctrl+a")
        self.assertEqual(f.selection, (0, 6))
        f.handle_chord("backspace")
        self.assertEqual(f.value, "")

    def test_word_moves(self):
        f = TextField("one two-three")
        f.handle_chord("ctrl+left")
        self.assertEqual(f.cursor, 8)
        f.handle_chord("ctrl+left")
        self.assertEqual(f.cursor, 4)
        f.handle_chord("ctrl+right")
        self.assertEqual(f.cursor, 7)
        f.handle_chord("ctrl+backspace")
        self.assertEqual(f.value, "one -three")

    def test_unknown_chords_are_not_consumed(self):
        self.assertFalse(TextField("x").handle_chord("ctrl+q"))
        self.assertFalse(TextField("x").handle_chord("f5"))


class TextInputLayerTests(unittest.TestCase):
    def test_submit_validate_and_cancel(self):
        got = []
        layer = TextInputLayer("Rename", "New name", "photo.jpg", lambda v: got.append(v),
                               validate=lambda v: "taken" if v == "taken.jpg" else "")
        layer.type_text("taken")                         # replaces the selected stem: "taken.jpg"
        self.assertEqual((layer.field.value, layer.error), ("taken.jpg", "taken"))
        layer.raw_chord("enter")
        self.assertEqual((got, layer.closed), ([], False))
        layer.type_text("x")
        layer.raw_chord("enter")
        self.assertEqual((got, layer.closed), (["takenx.jpg"], True))
        other = TextInputLayer("Rename", "New name", "a.txt", lambda v: got.append(v), select="end")
        other.raw_chord("escape")
        self.assertTrue(other.closed)
        self.assertEqual(got, ["takenx.jpg"])

    def test_an_error_from_submit_keeps_the_dialog_open(self):
        layer = TextInputLayer("New", "Name", "x", lambda v: "already exists")
        layer.raw_chord("enter")
        self.assertFalse(layer.closed)
        self.assertEqual(layer.error, "already exists")
        layer.type_text("y")                                   # typing clears the stale error
        self.assertEqual(layer.error, "")

    def test_a_validation_error_blocks_enter(self):
        calls = []
        layer = TextInputLayer("T", "P", "", lambda v: calls.append(v), validate=lambda v: "empty" if not v else "")
        layer.raw_chord("enter")
        self.assertEqual((calls, layer.closed), ([], False))
        layer.type_text("ok")
        layer.raw_chord("enter")
        self.assertEqual((calls, layer.closed), (["ok"], True))

    def test_draws_everywhere(self):
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (320, 240, 96)):
                    p = Painter(pygame.Surface((w, h)), make_skin(key, variant), make_metrics(w, h, ppi))
                    for value, err in (("", ""), ("photo.jpg", ""), ("x" * 300, "too long")):
                        layer = TextInputLayer("Rename", "New name", value, lambda v: None, validate=lambda v, e=err: e, max_len=400)
                        layer.field.handle_chord("shift+left")
                        layer.draw(p)
                    choice_layer("Delete?", ["3 items", "This cannot be undone."], ["Delete", "Cancel"], lambda i: None).draw(p)


class ChoiceLayerTests(unittest.TestCase):
    def test_enter_picks_and_escape_cancels(self):
        picks = []
        layer = choice_layer("T", ["line"], ["Yes", "No"], picks.append, cancel_index=1, default=1)
        self.assertEqual(layer.cursor, 1)                      # the safe option has the focus
        self.assertEqual(layer.handle("ui.confirm_dialog"), CLOSE)
        layer = choice_layer("T", ["line"], ["Yes", "No"], picks.append, cancel_index=1)
        layer.handle("nav.down")
        layer.handle("nav.up")
        self.assertEqual(layer.handle("nav.cancel"), CLOSE)
        self.assertEqual(picks, [1, 1])


if __name__ == "__main__":
    unittest.main()
