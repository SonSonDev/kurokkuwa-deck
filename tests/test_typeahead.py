"""The type-ahead layer: a line, a strip of chips and a list that follows the typing; what the rows mean belongs to the model."""
import unittest

import pygame

from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_keys
from kurokkuwa_ui.typeahead import TypeAheadLayer
from kurokkuwa_ui.views import ChipsView, MenuRow

WORDS = ("artist:ann", "artist:bob", "female:glasses", "holiday")


class Model:
    def __init__(self):
        self.chip, self.picked, self.edits, self.reply = 0, [], [], None

    def rows(self, text):
        spaces = [None, "artist", "female"]
        want = spaces[self.chip]
        return [MenuRow(w, "", mark="sign", checked=w in self.picked) for w in WORDS
                if text.lower() in w.lower() and (want is None or w.startswith(want + ":"))]

    def chips(self):
        return ChipsView(("All", "artist", "female"), self.chip)

    def step(self, delta):
        self.chip = (self.chip + delta) % 3

    def edited(self, text):
        self.edits.append(text)

    def pick(self, index, text):
        row = self.rows(text)[index]
        self.picked.append(row.label)
        return self.reply

    def complete(self, text):
        return "artist:" if text == "a" else text

    def note(self, text):
        return f"{len(self.rows(text))} found"


class Behaviour(unittest.TestCase):
    def make(self):
        self.model = Model()
        return TypeAheadLayer("Tags", "Start of the tag", self.model)

    def test_typing_filters_the_rows_and_puts_the_cursor_back_on_the_first(self):
        layer = self.make()
        layer.cursor = 2
        layer.type_text("gl")
        self.assertEqual([r.label for r in layer._rows], ["female:glasses"])
        self.assertEqual((layer.cursor, self.model.edits[-1]), (0, "gl"))

    def test_left_and_right_change_the_chip_and_not_the_text_cursor(self):
        layer = self.make()
        layer.type_text("a")
        layer.raw_chord("right")
        self.assertEqual((self.model.chip, [r.label for r in layer._rows]), (1, ["artist:ann", "artist:bob"]))
        layer.raw_chord("left")
        layer.raw_chord("left")
        self.assertEqual(self.model.chip, 2)
        self.assertEqual(layer.field.cursor, 1)

    def test_up_and_down_move_inside_the_list_and_stop_at_its_ends(self):
        layer = self.make()
        layer.raw_chord("up")
        self.assertEqual(layer.cursor, 0)
        for _ in range(9):
            layer.raw_chord("down")
        self.assertEqual(layer.cursor, 3)

    def test_enter_picks_the_row_under_the_cursor_and_closes(self):
        layer = self.make()
        layer.raw_chord("down")
        layer.raw_chord("enter")
        self.assertEqual((self.model.picked, layer.closed), (["artist:bob"], True))

    def test_a_model_may_keep_the_layer_open_or_refuse_with_a_text(self):
        layer = self.make()
        self.model.reply = ""
        layer.raw_chord("enter")
        self.assertFalse(layer.closed)
        self.model.reply = "Not that one"
        layer.raw_chord("enter")
        self.assertEqual((layer.closed, layer.error), (False, "Not that one"))
        layer.type_text("h")                                              # typing again clears the error
        self.assertEqual(layer.error, "")

    def test_tab_completes_and_escape_closes_without_picking(self):
        layer = self.make()
        layer.type_text("a")
        layer.raw_chord("tab")
        self.assertEqual(layer.field.value, "artist:")
        layer.raw_chord("escape")
        self.assertEqual((layer.closed, self.model.picked), (True, []))

    def test_enter_on_an_empty_list_does_nothing(self):
        layer = self.make()
        layer.type_text("zzzz")
        layer.raw_chord("enter")
        self.assertEqual((layer.closed, self.model.picked), (False, []))


class Refresh(unittest.TestCase):
    def test_rows_are_read_again_when_the_model_changes_by_itself_and_the_cursor_stays(self):
        model = Model()
        layer = TypeAheadLayer("Add", "Type", model)
        layer.raw_chord("down")
        model.chip = 1                                   # an answer came in: fewer rows now
        layer.refresh()
        self.assertEqual([r.label for r in layer._rows], ["artist:ann", "artist:bob"])
        self.assertEqual(layer.cursor, 1)
        model.chip = 2
        layer.refresh()
        self.assertEqual(layer.cursor, 0)                # one row left: the cursor is kept inside


class SetText(unittest.TestCase):
    def test_the_line_can_be_replaced_and_the_model_hears_of_it(self):
        model = Model()
        layer = TypeAheadLayer("Add", "Type", model)
        layer.type_text("hol")
        layer.set_text("")
        self.assertEqual((layer.field.value, model.edits[-1]), ("", ""))


class Validate(unittest.TestCase):
    def test_ctrl_enter_and_start_finish_a_multiple_choice_from_any_row_when_the_model_has_one(self):
        class Checked(Model):
            def validate(self, text):
                self.picked.append("validated")
                return None
        for chord in ("ctrl+enter", "pause"):
            model = Checked()
            layer = TypeAheadLayer("Add", "Type", model)
            layer.raw_chord("down")
            layer.raw_chord(chord)
            self.assertTrue(layer.closed)
            self.assertEqual(model.picked, ["validated"])

    def test_without_a_validate_the_keys_do_nothing_and_an_error_keeps_the_layer_open(self):
        layer = TypeAheadLayer("Add", "Type", Model())
        layer.raw_chord("ctrl+enter")
        self.assertFalse(layer.closed)

        class Refusing(Model):
            def validate(self, text):
                return "Choose something"
        layer = TypeAheadLayer("Add", "Type", Refusing())
        layer.raw_chord("ctrl+enter")
        self.assertEqual((layer.closed, layer.error), (False, "Choose something"))


class Drawing(unittest.TestCase):
    def test_every_skin_draws_it_at_every_size_with_awkward_text(self):
        for key in skin_keys():
            for w, h, ppi in ((1280, 720, 295), (800, 480, 160), (720, 1280, 295), (320, 240, 96)):
                with self.subTest(skin=key, size=(w, h)):
                    skin = make_skin(key)
                    surface = pygame.Surface((w, h))
                    p = Painter(surface, skin, make_metrics(w, h, ppi))
                    layer = TypeAheadLayer("Tags " * 12, "Start " * 20, Model(), "x" * 60)
                    layer.draw(p)
                    layer.model.reply = "An error " * 30
                    layer.raw_chord("enter")
                    layer.draw(p)
                    layer.type_text("zzzz")
                    layer.draw(p)


if __name__ == "__main__":
    unittest.main()
