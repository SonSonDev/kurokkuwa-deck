"""Contract every skin must satisfy. It runs on every registered skin and variant, so a new skin is checked for free."""
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame
from dataclasses import replace

from kurokkuwa_ui.fonts import has_glyphs, load_font
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import TYPE_ROLES, contrast_ratio, make_skin, skin_class, skin_keys
from kurokkuwa_ui.views import AppView, ChipsView, Columns, FooterView, HeaderView, HelpRow, HomeHeaderView, MenuRow, RowView

SIZES = ((1280, 720, 295), (720, 1280, 295), (800, 480, 160), (1920, 1080, 96), (320, 240, 96))
LONG = "a-very-long-file-name-" * 8 + "end.tar.gz"
COMPACT = Columns(compact=True, size=False, date=False, kind=False)


def row(i=0, name="photo.jpg", **kw):
    stem, ext = (name.rsplit(".", 1)[0], "." + name.rsplit(".", 1)[1]) if "." in name else (name, "")
    return RowView(i, name, stem, ext, "image", False, "3.4 MB", "2026-08-12", "3.4 MB  ·  2026-08-12", **kw)


def app(name="Notes", **kw):
    return AppView(0, name, kw.pop("icon", None), **kw)


def changed(a, b) -> int:
    """How many pixels differ visibly between two pixel arrays."""
    return int((abs(a - b).sum(axis=2) > 40).sum())


class SkinContract(unittest.TestCase):
    def for_each_skin(self, check):
        """Run `check(skin)` for every registered skin and variant, each as its own sub-test."""
        for key in skin_keys():
            for variant in skin_class(key).variants:
                with self.subTest(skin=key, variant=variant):
                    check(make_skin(key, variant))

    def painter(self, skin, w=1280, h=720, ppi=295):
        surface = pygame.Surface((w, h))
        return Painter(surface, skin, make_metrics(w, h, ppi)), surface

    def test_the_load_line_stays_in_its_rectangle_and_shows_the_progress(self):
        def check(skin):
            p, surface = self.painter(skin, 400, 100, 160)
            rect = pygame.Rect(20, 40, 300, 3)
            for fraction, t in ((0.0, 0), (0.5, 0), (1.0, 0), (None, 0.0), (None, 0.37), (None, 0.99)):
                surface.fill((0, 0, 0))
                skin.paint_load_line(p, rect, fraction, t)
                outside = surface.copy()
                outside.fill((0, 0, 0), rect)
                self.assertEqual(pygame.transform.average_color(outside)[:3], (0, 0, 0), (fraction, t))   # nothing leaks out
            surface.fill((0, 0, 0))
            skin.paint_load_line(p, rect, 0.5)
            self.assertEqual(surface.get_at((rect.x + 10, rect.y + 1))[:3], skin.palette.accent)          # the filled part
            self.assertEqual(surface.get_at((rect.right - 10, rect.y + 1))[:3], skin.palette.line)        # the rest of the track
        self.for_each_skin(check)

    # --- declaration
    def test_registry_is_consistent(self):
        keys = skin_keys()
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue({"silkscreen", "phosphor", "swiss"} <= set(keys))
        for k in keys:
            cls = skin_class(k)
            self.assertTrue(cls.label.strip())
            self.assertIn(cls.default_variant, cls.variants)

    def test_unknown_skin_or_variant_falls_back(self):
        self.assertEqual(make_skin("nope").key, "silkscreen")
        self.assertEqual(make_skin("swiss", "nope").variant, "light")

    def test_type_roles_and_fonts_are_complete(self):
        def check(skin):
            for role in TYPE_ROLES:
                style = skin.type[role]
                self.assertIn(style.family, skin.fonts, role)
                self.assertGreater(style.units, 5)
        self.for_each_skin(check)

    def test_every_font_has_the_glyphs_the_skin_draws(self):
        def check(skin):
            for role, style in skin.type.items():
                for bold in (False, True):
                    font = load_font(skin.fonts[style.family], bold, 30)
                    missing = [c for c in skin.required_glyphs if not has_glyphs(font, c)]
                    self.assertEqual(missing, [], f"{role} bold={bold} {skin.fonts[style.family]}")
        self.for_each_skin(check)

    # --- readability
    def test_the_tag_colours_are_readable_and_distinct(self):
        """The eight palette slots a tag namespace can take: each readable on the background, all different from one another."""
        def check(sk):
            colours = [sk.tag_colour(i) for i in range(sk.tag_slots)]
            for i, c in enumerate(colours):
                self.assertGreaterEqual(contrast_ratio(c, sk.palette.bg), 3.0, f"slot {i} on the background")
            self.assertEqual(len(set(colours)), sk.tag_slots, "the slots must differ")
            self.assertEqual(sk.tag_colour(sk.tag_slots + 2), sk.tag_colour(2), "a slot number wraps round")
            self.assertEqual(sk.tag_colour(None), sk.palette.dim)
        self.for_each_skin(check)

    def test_contrast(self):
        def check(skin):
            p = skin.palette
            self.assertGreaterEqual(contrast_ratio(p.text, p.bg), 4.5, "text on background")
            self.assertGreaterEqual(contrast_ratio(p.dim, p.bg), 4.5, "secondary text on background")
            self.assertGreaterEqual(contrast_ratio(p.accent, p.bg), 3.0, "accent on background")
            fbg, ffg = skin.focus_colors()
            self.assertGreaterEqual(contrast_ratio(ffg, fbg), 4.5, "text on the focused item")
            if not skin.inverse_focus:  # inverse skins draw everything on the focused item in `ffg`
                self.assertGreaterEqual(contrast_ratio(p.dim, fbg), 4.5, "secondary text on the focused item")
            if skin.inverse_focus:
                self.assertGreaterEqual(contrast_ratio(p.on_accent, p.accent), 4.5, "text on accent")
            sbg, sfg = skin.selected_colors()
            self.assertGreaterEqual(contrast_ratio(sfg, sbg or p.bg), 4.5, "text on a selected item")
        self.for_each_skin(check)

    # --- geometry
    def test_layout_fits_every_size(self):
        def check(skin):
            for w, h, ppi in SIZES[:4]:
                lay = skin.layout(make_metrics(w, h, ppi))
                self.assertGreater(lay.body.h, lay.row_h, f"{w}x{h}: room for at least one row")
                self.assertEqual(lay.body.bottom + lay.footer_h, h)
        self.for_each_skin(check)

    # --- states stay distinguishable (a focus that cannot be seen is a bug)
    def row_pixels(self, skin, cols=Columns(), **state):
        p, surface = self.painter(skin)
        rect = pygame.Rect(0, 200, 1280, skin.layout(p.m).row_h)
        skin.paint_background(p)
        if state.get("selected"):
            cols = replace(cols, marking=True)           # the explorer shows the mark column as soon as something is selected
        skin.paint_row(p, rect, row(**state), cols)
        return pygame.surfarray.array3d(surface.subsurface(rect)).astype(int)

    def test_focus_and_selection_are_visible_and_different(self):
        def check(skin):
            for cols in (Columns(), COMPACT):
                plain, focus = self.row_pixels(skin, cols), self.row_pixels(skin, cols, focused=True)
                picked, both = self.row_pixels(skin, cols, selected=True), self.row_pixels(skin, cols, focused=True, selected=True)
                self.assertGreater(changed(plain, focus), 2000, "focus must be unmistakable")
                self.assertGreater(changed(plain, picked), 40, "selection must show")
                self.assertGreater(changed(focus, picked), 2000, "focus and selection must differ")
                self.assertGreater(changed(focus, both), 20, "selection must still show on the focused row")
        self.for_each_skin(check)

    def test_the_mark_column_exists_only_when_something_is_selected(self):
        def check(skin):
            p, _ = self.painter(skin)
            rect = pygame.Rect(0, 0, 1280, skin.layout(p.m).row_h)
            for compact in (False, True):
                name_x = lambda marking: skin._cols(p, rect, Columns(compact=compact, marking=marking))[1][0]
                self.assertLessEqual(name_x(False), name_x(True))
                if skin.key in ("swiss", "phosphor"):
                    self.assertLess(name_x(False), name_x(True), "no empty column on the left when nothing is selected")
            off, on = self.row_pixels(skin, Columns()), self.row_pixels(skin, Columns(marking=True))
            if skin.key == "swiss":
                self.assertGreater(changed(off, on), 20, "the empty circles appear with a selection")
        self.for_each_skin(check)

    def test_a_cut_item_looks_different_in_list_and_grid(self):
        def check(skin):
            for focused in (False, True):
                plain = self.row_pixels(skin, focused=focused)
                self.assertGreater(changed(plain, self.row_pixels(skin, focused=focused, cut=True)), 40, f"focused={focused}")
            p, surface = self.painter(skin)
            rect = pygame.Rect(0, 100, skin.layout(p.m).tile, skin.layout(p.m).tile)
            shots = []
            for cut in (False, True):
                skin.paint_background(p)
                skin.paint_tile(p, rect, row(cut=cut))
                shots.append(pygame.surfarray.array3d(surface.subsurface(rect)).astype(int))
            self.assertGreater(changed(*shots), 40)
        self.for_each_skin(check)

    def test_long_names_never_reach_the_right_edge(self):
        def check(skin):
            for cols in (Columns(), COMPACT):
                for focused in (False, True):
                    px = {}
                    for label, name in (("short", "a.txt"), ("long", LONG)):
                        p, surface = self.painter(skin)
                        rect = pygame.Rect(0, 100, 1280, skin.layout(p.m).row_h)
                        skin.paint_background(p)
                        skin.paint_row(p, rect, row(name=name, focused=focused), cols)
                        px[label] = pygame.surfarray.array3d(surface.subsurface(pygame.Rect(1262, 100, 14, rect.h))).tolist()
                    self.assertEqual(px["short"], px["long"], f"compact={cols.compact} focused={focused}")
        self.for_each_skin(check)

    def test_layer_rows_show_their_labels(self):
        """A label that is cut to nothing (a layout bug) must fail: compare with an empty label."""
        def check(skin):
            for builder in (lambda t, f: MenuRow(t, "", None, f), lambda t, f: MenuRow(t, "Ctrl+X", True, f),
                            lambda t, f: HelpRow("action", t, "Ctrl+X", False, f), lambda t, f: HelpRow("header", t)):
                for focused in (False, True):
                    px = {}
                    for text in ("", "Rename the file"):
                        p, surface = self.painter(skin)
                        rect = pygame.Rect(0, 100, 700, skin.layer_row_u and p.m.px(skin.layer_row_u))
                        skin.paint_background(p)
                        for paint in (skin.paint_menu_row, skin.paint_help_row):
                            if (paint == skin.paint_menu_row) == isinstance(builder(text, focused), MenuRow):
                                paint(p, rect, builder(text, focused))
                        px[text] = pygame.surfarray.array3d(surface.subsurface(rect)).astype(int)
                    self.assertGreater(changed(px[""], px["Rename the file"]), 100, "the label must be drawn")
        self.for_each_skin(check)

    # --- home screen (launcher)
    def test_home_layout_fits_every_size(self):
        def check(skin):
            for w, h, ppi in SIZES[:4]:
                m = make_metrics(w, h, ppi)
                lay = skin.home_layout(m)
                self.assertGreaterEqual(min(lay.cols, lay.rows), 1)
                self.assertLessEqual(lay.x + lay.cols * lay.cell_w, w, f"{w}x{h}: columns inside the screen")
                self.assertLessEqual(lay.y + lay.rows * lay.cell_h, h - m.px(skin.footer_u), f"{w}x{h}: rows above the footer")
                self.assertGreaterEqual(lay.cols * lay.rows, 4, f"{w}x{h}: room for a handful of apps")
        self.for_each_skin(check)

    def app_pixels(self, skin, **state):
        p, surface = self.painter(skin)
        lay = skin.home_layout(p.m)
        rect = pygame.Rect(*lay.cell(0, 0))
        skin.paint_background(p)
        skin.paint_app(p, rect, app(**state))
        return pygame.surfarray.array3d(surface.subsurface(rect)).astype(int)

    def test_home_focus_running_and_moving_are_visible(self):
        def check(skin):
            plain, focus = self.app_pixels(skin), self.app_pixels(skin, focused=True)
            self.assertGreater(changed(plain, focus), 1500, "focus must be unmistakable")
            self.assertGreater(changed(plain, self.app_pixels(skin, running=True)), 20, "running must show")
            self.assertGreater(changed(plain, self.app_pixels(skin, moving=True)), 100, "moving must show")
            self.assertGreater(changed(plain, self.app_pixels(skin, starting=True, spin=40)), 60, "loading must show")
            self.assertGreater(changed(focus, self.app_pixels(skin, focused=True, running=True)), 20, "running shows on focus too")
        self.for_each_skin(check)

    def test_home_long_names_stay_inside_their_cell(self):
        def check(skin):
            for focused in (False, True):
                px = {}
                for label, name in (("short", "A"), ("long", LONG)):
                    p, surface = self.painter(skin)
                    lay = skin.home_layout(p.m)
                    rect = pygame.Rect(*lay.cell(0, 0))
                    skin.paint_background(p)
                    skin.paint_app(p, rect, app(name=name, focused=focused, running=True))
                    px[label] = pygame.surfarray.array3d(surface.subsurface(pygame.Rect(rect.right - 3, rect.y, 6, rect.h))).tolist()
                self.assertEqual(px["short"], px["long"], f"focused={focused}")
        self.for_each_skin(check)

    def test_home_draws_everywhere(self):
        icon = pygame.Surface((64, 48), pygame.SRCALPHA)
        icon.fill((200, 80, 20, 255))
        header = HomeHeaderView("Kurokkuwa · Home", "Applications", "14:27", "Sat 28 Nov", "83 %  ·  2 running", ("Notes", "Browser"))

        def check(skin):
            for w, h, ppi in SIZES:
                p, _ = self.painter(skin, w, h, ppi)
                lay = skin.home_layout(p.m)
                skin.paint_background(p)
                for hv in (header, HomeHeaderView("", "", "", "", ""), HomeHeaderView(LONG, LONG, LONG, LONG, LONG, (LONG,) * 6)):
                    skin.paint_home_header(p, pygame.Rect(0, 0, w, h - p.m.px(skin.footer_u)), hv)
                for name in ("", "x", "é à ç", LONG):
                    for state in ({}, {"focused": True}, {"icon": icon}, {"icon": icon, "focused": True, "running": True},
                                  {"starting": True, "spin": 200}, {"moving": True, "focused": True}, {"special": "quit"}):
                        skin.paint_app(p, pygame.Rect(*lay.cell(0, 0)), app(name=name, **state))
                skin.paint_progress(p, p.rect, 0.4, LONG)
                skin.paint_progress(p, p.rect, 0, "")
        self.for_each_skin(check)

    # --- everything draws, at every size, with awkward content
    def test_every_component_draws_at_every_size(self):
        awkward = ("", "x", "é à ç ñ — …", LONG)

        def check(skin):
            for w, h, ppi in SIZES:
                p, _ = self.painter(skin, w, h, ppi)
                lay = skin.layout(p.m)
                header = pygame.Rect(0, 0, w, max(1, lay.header_h))
                tile = pygame.Rect(0, 0, lay.tile, lay.tile)
                skin.paint_background(p)
                for text in awkward:
                    skin.paint_header(p, header, HeaderView(text, text, (text, text), text, True))
                    skin.paint_header(p, header, HeaderView("Kurokkuwa", "14:27", (), text))
                    skin.paint_footer(p, pygame.Rect(0, h - lay.footer_h, w, lay.footer_h), FooterView("?", text, text, text))
                    skin.paint_message(p, lay.body, text, text)
                    for cols in (Columns(), COMPACT, Columns(kind=True), Columns(size=False, date=False, kind=False),
                                 Columns(size=True, date=False, kind=False), Columns(size=False, date=True, kind=True)):
                        skin.paint_row(p, pygame.Rect(0, 0, w, lay.row_h), row(name=text or "x", focused=True, selected=True), cols)
                        skin.paint_col_heads(p, pygame.Rect(0, 0, w, max(1, lay.col_head_h or 20)), cols) if lay.col_head_h else None
                    for focused in (True, False):
                        skin.paint_tile(p, tile, row(name=text or "x", selected=True, focused=focused))
                    skin.paint_menu_row(p, pygame.Rect(0, 0, w, 40), MenuRow(text, text, True, True))
                    for mark, checked, excluded in (("box", True, False), ("box", False, False), ("sign", True, False), ("sign", True, True), ("sign", False, False)):
                        skin.paint_menu_row(p, pygame.Rect(0, 0, w, 40), MenuRow(text, text, checked, mark != "box", mark, excluded))
                    skin.paint_chips(p, pygame.Rect(0, 0, w, 40), ChipsView((text, "artist", "female", text), 3, (None, 0, 1, None)))
                    skin.paint_help_row(p, pygame.Rect(0, 0, w, 40), HelpRow("action", text, text, True, True))
                    skin.paint_help_row(p, pygame.Rect(0, 0, w, 40), HelpRow("header", text))
                    skin.paint_banner(p, pygame.Rect(0, 0, w, 40), text, True)
                if lay.col_head_h:
                    skin.paint_col_heads(p, pygame.Rect(0, lay.header_h, w, lay.col_head_h), Columns(kind=True))
                self.assertGreater(skin.paint_panel(p, skin.panel_rect(p.m), LONG).w, 0)
                skin.paint_scrollbar(p, lay.body, 3, 5, 50)
                skin.paint_foreground(p)
        self.for_each_skin(check)


class ChipsAndMarks(unittest.TestCase):
    """The strip of chips and the box and sign marks: drawn by every skin, readable, and the active chip always in view."""

    def paint(self, key, view, rect_w=600, row=None):
        skin = make_skin(key)
        surface = pygame.Surface((rect_w, 60))
        p = Painter(surface, skin, make_metrics(rect_w, 60, 160))
        surface.fill(skin.palette.bg)
        if view is not None:
            skin.paint_chips(p, pygame.Rect(0, 0, rect_w, 40), view)
        if row is not None:
            skin.paint_menu_row(p, pygame.Rect(0, 0, rect_w, 40), row)
        return surface

    def test_the_strip_draws_something_in_every_skin(self):
        blank = {k: pygame.image.tostring(self.paint(k, None), "RGB") for k in skin_keys()}
        for key in skin_keys():
            with self.subTest(skin=key):
                view = ChipsView(("All", "artist", "female", "group"), 1)
                self.assertNotEqual(pygame.image.tostring(self.paint(key, view), "RGB"), blank[key])

    def test_the_active_chip_is_drawn_in_the_accent_and_the_others_are_not(self):
        for key in skin_keys():
            with self.subTest(skin=key):
                skin = make_skin(key)
                first = self.paint(key, ChipsView(("All", "artist", "female"), 0))
                last = self.paint(key, ChipsView(("All", "artist", "female"), 2))
                self.assertNotEqual(pygame.image.tostring(first, "RGB"), pygame.image.tostring(last, "RGB"))
                self.assertTrue(any(first.get_at((x, 20))[:3] == tuple(skin.palette.accent) for x in range(60)))

    def test_a_long_strip_keeps_the_active_chip_in_view(self):
        view = ChipsView(tuple(f"namespace-{i}" for i in range(30)), 25)
        for key in skin_keys():
            with self.subTest(skin=key):
                surface = self.paint(key, view, rect_w=320)
                accent = tuple(make_skin(key).palette.accent)
                self.assertTrue(any(surface.get_at((x, 20))[:3] == accent for x in range(320)))

    def test_the_marks_of_a_row_differ_by_state(self):
        for key in skin_keys():
            with self.subTest(skin=key):
                look = lambda **kw: pygame.image.tostring(self.paint(key, None, row=MenuRow("tag", **kw)), "RGB")
                self.assertNotEqual(look(checked=True, mark="box"), look(checked=False, mark="box"))
                self.assertNotEqual(look(checked=True, mark="sign"), look(checked=True, mark="sign", excluded=True))
                self.assertNotEqual(look(checked=True, mark="sign"), look(checked=False, mark="sign"))
                self.assertNotEqual(look(checked=True, mark="box"), look(checked=True, mark="sign"))


if __name__ == "__main__":
    unittest.main()
