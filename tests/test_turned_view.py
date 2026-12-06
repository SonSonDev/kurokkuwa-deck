"""The turned reading view: one page on a window composed upright, directions as the reader sees them, nothing remembered."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_comics_app
from kurokkuwa_ui.layers import MenuItem, MenuLayer
from kurokkuwa_ui.turn import turned_chord, turned_motion

Base = next(v for v in vars(test_comics_app).values()
            if isinstance(v, type) and issubclass(v, unittest.TestCase) and hasattr(v, "test_the_sheet_reads_marks_and_starts_over"))


class Directions(unittest.TestCase):
    def test_keys_with_the_top_of_the_page_on_the_left(self):
        for key, meant in (("left", "up"), ("right", "down"), ("up", "right"), ("down", "left")):
            self.assertEqual(turned_chord(key, "left"), meant)
        self.assertEqual(turned_chord("ctrl+wheel+left", "left"), "ctrl+wheel+up")

    def test_the_other_side_is_the_opposite_and_other_keys_stay(self):
        for key, meant in (("right", "up"), ("left", "down"), ("up", "left"), ("down", "right")):
            self.assertEqual(turned_chord(key, "right"), meant)
        for chord in ("enter", "pagedown", "ctrl+c", "o", "+", "ctrl++"):
            self.assertEqual(turned_chord(chord, "left"), chord)
        self.assertEqual(turned_chord("left", ""), "left")

    def test_the_ball_follows_the_same_rule(self):
        axis = {(-1, 0): "left", (1, 0): "right", (0, -1): "up", (0, 1): "down"}
        for side in ("left", "right"):
            for motion, name in axis.items():
                self.assertEqual(axis[turned_motion(*motion, side)], turned_chord(name, side))

    def test_a_turned_picture_has_its_top_on_the_named_side(self):
        s = pygame.Surface((2, 4))
        s.fill((255, 0, 0), pygame.Rect(0, 0, 2, 1))                         # its top row
        for side, column in (("left", 0), ("right", 3)):
            t = pygame.transform.rotate(s, {"left": 90, "right": -90}[side])
            self.assertEqual((t.get_size(), t.get_at((column, 0))[:3]), ((4, 2), (255, 0, 0)))


class Reader(unittest.TestCase):
    setUp, make, settle, press, go = Base.setUp, Base.make, Base.settle, Base.press, Base.go

    def open_reader(self, layout="single"):
        app = self.make()
        self.settle(app)
        app.settings_store.set("comics.layout", layout)
        app.settings_store.set("comics_library.sheet", False)
        self.press(app, "enter")
        reader = app.layers.top
        self.addCleanup(lambda: reader.loader.stop())
        app.render()
        return app, reader

    def test_the_turned_view_has_its_own_smooth_page_turns(self):
        app, reader = self.open_reader()
        for upright, turned in ((True, False), (False, True)):
            app.settings_store.set("comics.smooth_turn", upright)
            app.settings_store.set("general.turn_smooth", turned)
            self.assertEqual(reader._turn_seconds() > 0, upright)
            reader.handle("comic.turn")
            self.assertEqual(reader._turn_seconds() > 0, turned)
            reader.handle("comic.turn")

    def test_a_layout_that_fits_stays_and_the_others_become_one_page_and_it_comes_back_on_the_same_page(self):
        for layout, turned in (("single", "single"), ("double", "single"), ("scroll", "scroll"), ("strip", "single")):
            app, reader = self.open_reader(layout)
            reader.go_to_page(2)
            page = reader.current_page()
            self.press(app, "o")
            app.render()
            self.assertEqual((reader.layout, reader.current_page(), reader.turn), (turned, page, "left"), layout)
            self.assertEqual((app.metrics.width < app.metrics.height, reader.viewport.size), (True, (720, 1280)), layout)
            self.press(app, "c")
            self.assertEqual(reader.layout, turned)                            # pairing means nothing here
            self.press(app, "o")
            app.render()
            self.assertEqual((reader.layout, reader.current_page(), reader.viewport.size), (layout, page, (1280, 720)), layout)
            self.press(app, "escape")
            app.tick()

    def test_the_turned_preferences_apply_while_turned_and_nothing_is_remembered(self):
        app, reader = self.open_reader("double")
        for key, value in (("turn_layout", "scroll"), ("turn_fit", "width"), ("turn_direction", "rtl")):
            app.settings_store.set("general." + key, value)
        self.press(app, "o")
        app.render()
        self.assertEqual((reader.layout, reader.state.mode, reader.rtl), ("scroll", "width", True))
        self.press(app, "l")                                                   # for this reading only
        self.assertEqual((reader.layout, app.settings_store.get("comics.layout")), ("single", "double"))
        self.press(app, "d")
        self.assertEqual(app.settings_store.get("comics.direction"), "ltr")
        self.press(app, "o")
        app.render()
        self.assertEqual((reader.layout, reader.rtl), ("double", False))       # upright as it was

    def test_one_page_is_forced_when_asked_and_upright_wins_when_the_choice_is_as_upright(self):
        app, reader = self.open_reader("scroll")
        app.settings_store.set("general.turn_layout", "single")
        self.press(app, "o")
        self.assertEqual((reader.layout, reader.rtl), ("single", False))
        self.press(app, "o")
        app.settings_store.set("general.turn_layout", "same")
        app.settings_store.set("general.turn_direction", "same")
        self.press(app, "o")
        self.assertEqual(reader.layout, "scroll")

    def test_the_arrows_follow_the_page_and_the_side_is_a_setting(self):
        app, reader = self.open_reader()
        seen = []
        real = reader.handle
        reader.handle = lambda action: seen.append(action) or real(action)
        self.press(app, "o", "left", "up")
        app.settings_store.set("general.turn_side", "right")
        self.press(app, "left")
        self.assertEqual(seen, ["comic.turn", "viewer.pan_up", "viewer.pan_right", "viewer.pan_down"])
        app.render()
        self.assertEqual(app.ball.turn, "right")

    def test_menus_above_the_reader_are_turned_too_and_closing_brings_the_window_back(self):
        app, reader = self.open_reader()
        self.press(app, "o")
        menu = MenuLayer("m", [MenuItem("a"), MenuItem("b")])
        app.layers.append(menu)
        app.render()
        self.assertTrue(app.metrics.width < app.metrics.height)
        self.press(app, "right")                                               # "down" for who reads it
        self.assertEqual(menu.cursor, 1)
        self.press(app, "escape", "escape")
        app.tick()
        app.render()
        self.assertEqual((app.view_turn(), app.metrics.width > app.metrics.height, app.ball.turn), ("", True, ""))

    def test_nothing_is_remembered(self):
        app, reader = self.open_reader()
        self.press(app, "o", "escape")
        app.tick()
        self.press(app, "enter")
        again = app.layers.top
        self.addCleanup(lambda: again.loader.stop())
        self.assertEqual((again.turned, again.turn), (False, ""))
