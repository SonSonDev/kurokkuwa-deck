"""The menu button over a viewer offers the viewer's own actions, those that do something now."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_turned_view import Reader


class Menu(unittest.TestCase):
    setUp, make, settle, press, go, open_reader = (Reader.setUp, Reader.make, Reader.settle, Reader.press, Reader.go,
                                                   Reader.open_reader)

    def ids(self, reader):
        return [a for _, ids in reader.menu_sections() for a in ids]

    def test_the_menu_over_the_reader_lists_its_actions_and_runs_them(self):
        app, reader = self.open_reader()
        self.press(app, "tab")
        menu = app.layers.top
        self.assertEqual([i.label for i in menu.items][:3], ["Reading", "Zoom", "Pages"])
        self.press(app, "enter")                                       # the Reading section
        self.assertEqual(app.layers.top.items[0].label, "Turn the reading view")
        self.press(app, "enter")                                       # its first entry
        self.assertEqual((reader.turned, app.layers.top), (True, reader))

    def test_escape_goes_back_to_the_sections_and_the_menu_button_closes(self):
        app, reader = self.open_reader()
        self.press(app, "tab", "enter", "escape")
        self.assertEqual(app.layers.top.key, "actions")
        self.press(app, "tab")
        self.assertEqual(app.layers.top, reader)

    def test_only_what_does_something_now(self):
        app, reader = self.open_reader()
        self.assertNotIn("comic.pairing", self.ids(reader))
        self.press(app, "l")                                           # two pages
        self.assertIn("comic.pairing", self.ids(reader))
        self.press(app, "l")                                           # a strip
        self.assertNotIn("viewer.rotate", self.ids(reader))
        self.press(app, "o")
        self.assertIn("comic.layout", self.ids(reader))                  # turned: one page or a strip
        for action in self.ids(reader):
            self.assertIn(action, app.keymap.actions)


if __name__ == "__main__":
    unittest.main()
