import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from kurokkuwa_core.actions import Action, Context
from kurokkuwa_core.keymap import Keymap
from kurokkuwa_core import status as status_module
from kurokkuwa_core.status import battery_percent, battery_text, status_text
from kurokkuwa_ui import fonts
from kurokkuwa_ui.itemview import columns_for, draw_items, viewport_for
from kurokkuwa_ui.layers import CLOSE, HelpLayer, MenuItem, MenuLayer
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_keys
from kurokkuwa_ui.views import RowView


class StatusTests(unittest.TestCase):
    def test_battery_is_found_without_a_hard_coded_name(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name, kind, cap in (("AC", "Mains", "1"), ("axp20x-battery", "Battery", "82\n")):
                (root / name).mkdir()
                (root / name / "type").write_text(kind + "\n")
                (root / name / "capacity").write_text(cap)
            self.assertEqual(battery_percent(root), 82)
            self.assertTrue(status_text(0, root).endswith("· 82 %"))

    def test_charging_is_marked(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "bat").mkdir()
            (root / "bat" / "type").write_text("Battery\n")
            (root / "bat" / "capacity").write_text("40\n")
            (root / "bat" / "status").write_text("Charging\n")
            self.assertEqual(battery_text(root), "40 % +")
            (root / "bat" / "status").write_text("Discharging\n")
            self.assertEqual(battery_text(root), "40 %")

    def test_batt_command_wins_over_the_chip_gauge(self):
        from unittest import mock
        out = mock.Mock(stdout='{"pct": 38, "charging": false}')
        with mock.patch.object(status_module.subprocess, "run", return_value=out):
            self.assertEqual(status_module._from_batt(), (38, False))
        with mock.patch.object(status_module.subprocess, "run", side_effect=OSError):
            self.assertIsNone(status_module._from_batt())

    def test_no_battery(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(battery_percent(Path(d)))
            self.assertNotIn("%", status_text(0, Path(d)))
        self.assertIsNone(battery_percent(Path("/definitely/not/here")))


class FontTests(unittest.TestCase):
    def test_bundled_families_are_present(self):
        for family in fonts.BUNDLED:
            self.assertTrue(fonts.is_bundled(family), family)

    def test_missing_family_falls_back_instead_of_failing(self):
        font = fonts.load_font("no-such-family", False, 20)
        self.assertGreater(font.size("abc")[0], 0)

    def test_glyph_detection_works(self):
        font = fonts.load_font("space-mono", False, 30)
        self.assertTrue(fonts.has_glyphs(font, "abc…"))
        self.assertFalse(fonts.has_glyphs(font, ""))


class PainterTests(unittest.TestCase):
    def painter(self):
        m = make_metrics(1280, 720, 295)
        return Painter(pygame.Surface((1280, 720)), make_skin("silkscreen"), m)

    def test_fit_never_exceeds_the_width_and_keeps_the_extension(self):
        p = self.painter()
        name = "holiday-2026-08-12-beach-sunset-panorama.jpg"
        for width in (60, 150, 400):
            for mode in ("end", "middle"):
                fitted = p.fit(name, "body", width, mode=mode)
                self.assertLessEqual(p.text_w(fitted, "body"), width, (width, mode))
        self.assertTrue(p.fit(name, "body", 300, mode="middle").endswith(".jpg"))
        self.assertEqual(p.fit("short", "body", 500), "short")
        self.assertEqual(p.fit("anything", "body", 0).replace("…", ""), "")

    def test_text_returns_its_rectangle(self):
        p = self.painter()
        r = p.text("Hello", "body", (255, 255, 255), (100, 100), anchor="center")
        self.assertEqual(r.center, (100, 100))


class ItemViewTests(unittest.TestCase):
    def test_columns_follow_the_size_class_for_every_skin(self):
        self.assertTrue(columns_for(make_metrics(720, 1280, 295)).compact)
        wide = columns_for(make_metrics(1280, 720, 295))
        self.assertEqual((wide.compact, wide.size, wide.date, wide.kind), (False, True, True, False))
        self.assertTrue(columns_for(make_metrics(1920, 1080, 96)).kind)

    def test_viewport_rows_fit_the_body(self):
        for key in skin_keys():
            skin = make_skin(key)
            for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (800, 480, 160)):
                m = make_metrics(w, h, ppi)
                lay = skin.layout(m)
                lst, grid = viewport_for(skin, m, "list"), viewport_for(skin, m, "grid")
                self.assertLessEqual(lst.rows * lay.row_h, lay.body.h)
                self.assertLessEqual(grid.rows * lay.tile, lay.body.h)
                self.assertLessEqual(grid.columns * lay.tile, lay.body.w)
                self.assertGreaterEqual(min(lst.rows, grid.rows, grid.columns), 1)

    def test_draw_items_for_list_and_grid(self):
        views = [RowView(i, f"f{i}.txt", f"f{i}", ".txt", "text", False, "1 B", "2026-01-01", "1 B", i == 1) for i in range(6)]
        for key in skin_keys():
            for view in ("list", "grid"):
                m = make_metrics(1280, 720, 295)
                p = Painter(pygame.Surface((1280, 720)), make_skin(key), m)
                draw_items(p, views, viewport_for(p.skin, m, view), view, 0, 60)


class LayerTests(unittest.TestCase):
    def test_a_menu_with_a_validate_finishes_on_it_from_any_row_and_one_without_ignores_the_key(self):
        ran = []
        layer = MenuLayer("T", [MenuItem("a"), MenuItem("b")])
        self.assertIsNone(layer.handle("ui.validate"))
        layer.validate = lambda: ran.append("done")
        layer.cursor = 1
        self.assertEqual(layer.handle("ui.validate"), CLOSE)
        layer.after_close()
        self.assertEqual(ran, ["done"])

    def test_menu_navigation_and_after_close(self):
        ran = []
        layer = MenuLayer("T", [MenuItem("a", run=lambda: ran.append("a")), MenuItem("b", run=lambda: ran.append("b"))])
        layer.handle("nav.down")
        self.assertEqual(layer.handle("ui.confirm"), CLOSE)
        self.assertEqual(ran, [])          # not run inside the layer
        layer.after_close()
        self.assertEqual(ran, ["b"])
        self.assertEqual(layer.handle("nav.cancel"), CLOSE)
        layer.handle("nav.first")
        layer.handle("nav.up")
        self.assertEqual(layer.cursor, 0)

    def test_help_groups_by_context_with_its_label(self):
        ctx = {"g": Context(None, "App"), "b": Context("g", "Files")}
        km = Keymap([Action("a.one", "One", "g", ("f1",)), Action("b.two", "Two", "b", ("f2",))], ctx)
        km.set_keys("a.one", ["f9"])
        rows = HelpLayer(km, "b").rows
        self.assertEqual([(r.kind, r.label) for r in rows], [("header", "Files"), ("action", "Two"), ("header", "App"), ("action", "One")])
        self.assertTrue(rows[3].customized)
        self.assertEqual(rows[3].keys, "F9")


if __name__ == "__main__":
    unittest.main()
