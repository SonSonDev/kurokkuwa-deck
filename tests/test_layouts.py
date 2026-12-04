"""Panes, the preview and the two-list layout, through the whole explorer."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kurokkuwa_explorer.app import App
from kurokkuwa_explorer.trash import Trash
from kurokkuwa_ui.itemview import columns_for_width
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys
from kurokkuwa_ui.views import PreviewView


class LayoutCase(unittest.TestCase):
    SIZE = (1280, 720, 295)

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        self.home = self.root / "home"
        for d in ("alpha", "beta", "gamma"):
            (self.home / d).mkdir(parents=True)
        (self.home / "alpha" / "inner.txt").write_text("inner file")
        for i in range(40):
            (self.home / f"file{i:02d}.txt").write_text(f"content of file {i}\nsecond line")
        self.screen = pygame.display.set_mode(self.SIZE[:2])
        self.app = App(self.screen, start_dir=str(self.home), cfg_dir=self.root / "c", shared_dir=self.root / "s", ppi=self.SIZE[2],
                       trash=Trash(self.root / "Trash", uid=1000))
        self.app.settings_store.set("explorer.preview_delay", 0)
        self.addCleanup(self.app.shutdown)       # no worker thread may still write when the folder is removed

    def kinds(self):
        return [g.spec.kind for g in self.app.geometry()]

    def layout(self, name):
        self.app.settings_store.set("explorer.layout", name)
        self.app.draw()

    def settle_preview(self):
        for _ in range(100):
            self.app.draw()
            if self.app.browser.current is None or self.app.preview.get(self.app.browser.current.path) is not None:
                break
            self.app.preview.wait_idle(0.1)
        self.app.draw()

    def press(self, *chords):
        for c in chords:
            self.app.on_chord(c)
        self.app.draw()


class LayoutChoiceTests(LayoutCase):
    def test_the_layouts_and_auto(self):
        self.assertEqual(self.kinds(), ["list", "preview"])            # auto on the uConsole's 696 units
        for name, kinds in (("single", ["list"]), ("preview", ["list", "preview"]), ("columns", ["parent", "list", "preview"]),
                            ("dual", ["list", "list2"])):
            self.layout(name)
            self.assertEqual(self.kinds(), kinds, name)

    def test_a_narrow_window_falls_back_to_a_single_list(self):
        self.app.screen = pygame.display.set_mode((720, 1280))
        self.app._apply_appearance()
        for name in ("auto", "columns", "dual", "preview"):
            self.layout(name)
            self.assertEqual(self.kinds(), ["list"], name)

    def test_a_very_wide_window_picks_three_columns(self):
        self.app.screen = pygame.display.set_mode((1920, 1080))
        self.app.ppi = 96
        self.app._apply_appearance()
        self.app.draw()
        self.assertEqual(self.kinds(), ["parent", "list", "preview"])

    def test_the_proportions_setting_moves_the_divider(self):
        self.layout("preview")
        balanced = self.app.geometry()[0].rect.w
        self.app.settings_store.set("explorer.proportions", "wide_list")
        self.assertGreater(self.app.geometry()[0].rect.w, balanced)
        self.app.settings_store.set("explorer.proportions", "wide_preview")
        self.assertLess(self.app.geometry()[0].rect.w, balanced)

    def test_the_layout_key_cycles_through_every_layout_and_is_saved(self):
        seen = []
        for _ in range(5):
            self.press("ctrl+shift+l")
            seen.append(self.app.settings_store.get("explorer.layout"))
        self.assertEqual(seen, ["single", "preview", "columns", "dual", "auto"])
        self.assertIn("Layout:", self.app._toast)
        self.assertTrue((self.root / "s" / "settings.json").exists() or self.app.settings_store.is_default("explorer.layout"))

    def test_panes_cover_the_content_area_without_gaps(self):
        for name in ("single", "preview", "columns", "dual"):
            self.layout(name)
            geoms = self.app.geometry()
            content = self.app.skin.content_rect(self.app.metrics)
            self.assertEqual(geoms[0].rect.left, content.left)
            self.assertEqual(geoms[-1].rect.right, content.right)
            for a, b in zip(geoms, geoms[1:]):
                self.assertEqual(a.rect.right, b.rect.left)
            for g in geoms:
                self.assertTrue(content.contains(g.rect) and g.rect.contains(g.inner))

    def test_columns_follow_the_width_of_each_pane(self):
        m = make_metrics(1280, 720, 295)
        wide, mid, narrow = columns_for_width(m, 1650), columns_for_width(m, 900), columns_for_width(m, 400)
        self.assertEqual((wide.kind, wide.size, wide.date, wide.compact), (True, True, True, False))
        self.assertEqual((mid.kind, mid.size, mid.date, mid.compact), (False, True, True, False))
        self.assertTrue(narrow.compact)
        self.layout("preview")
        self.assertTrue(self.app.geometry()[0].cols.compact)             # 55 % of 696 units: two-line rows
        self.layout("single")
        self.assertFalse(self.app.geometry()[0].cols.compact)            # the whole width: columns


class PreviewTests(LayoutCase):
    def test_the_preview_follows_the_cursor(self):
        self.layout("preview")
        self.app.browser.focus_name("file03.txt")
        self.settle_preview()
        view = self.app._preview_view(self.app.geometry())
        self.assertEqual((view.kind, view.title), ("text", "file03.txt"))
        self.assertEqual(view.text[0], "content of file 3")
        self.app.browser.focus_name("alpha")
        self.settle_preview()
        view = self.app._preview_view(self.app.geometry())
        self.assertEqual((view.kind, view.text), ("folder", ("inner.txt",)))

    def test_no_preview_is_computed_in_the_single_layout(self):
        self.layout("single")
        self.app.browser.focus_name("file03.txt")
        self.app.draw()
        self.assertEqual(self.app.preview.builds, 0)

    def test_the_delay_is_respected(self):
        self.layout("preview")
        self.app.preview.wait_idle()
        before = self.app.preview.builds                   # the item under the cursor when the layout appeared
        self.app.settings_store.set("explorer.preview_delay", 1000)
        self.app.browser.focus_name("file04.txt")
        self.app.draw()
        self.app.preview.wait_idle(0.2)
        self.assertEqual(self.app._preview_view(self.app.geometry()).kind, "loading")
        self.assertEqual(self.app.preview.builds, before)

    def test_picture_previews_can_be_turned_off(self):
        from PIL import Image
        Image.new("RGB", (40, 40), (255, 0, 0)).save(self.home / "pic.png")
        self.app.browser.reload()
        self.layout("preview")
        self.app.browser.focus_name("pic.png")
        self.settle_preview()
        self.assertEqual(self.app._preview_view(self.app.geometry()).kind, "image")
        self.app.settings_store.set("explorer.preview_images", False)
        self.app.browser.focus_name("pic.png")
        self.settle_preview()
        view = self.app._preview_view(self.app.geometry())
        self.assertEqual((view.kind, view.note), ("info", "Picture previews are turned off"))

    def test_an_empty_folder_and_a_vanished_item_do_not_break_the_pane(self):
        (self.home / "empty").mkdir()
        self.app.browser.reload()
        self.layout("preview")
        self.app.browser.focus_name("empty")
        self.settle_preview()
        self.assertEqual(self.app._preview_view(self.app.geometry()).note, "This folder is empty")
        os.rmdir(self.home / "empty")
        self.app.draw()


class ColumnsLayoutTests(LayoutCase):
    def test_the_parent_column_shows_the_folder_above_with_the_current_one_marked(self):
        self.app.browser._go(str(self.home / "alpha"))
        self.layout("columns")
        parent = self.app.geometry()[0]
        path, entries = self.app.parent_column.entries(self.app.browser.path, False, self.app.browser.sort)
        self.assertEqual(path, str(self.home))
        self.assertIn("alpha", [e.name for e in entries])
        self.assertEqual(parent.cols.compact, False)
        self.assertFalse(parent.cols.size)

    def test_left_goes_up_and_right_goes_in_with_the_next_level_visible(self):
        self.layout("columns")
        self.app.browser.focus_name("alpha")
        self.press("right")
        self.assertEqual(self.app.browser.path, str(self.home / "alpha"))
        self.press("left")
        self.assertEqual((self.app.browser.path, self.app.browser.current.name), (str(self.home), "alpha"))

    def test_the_root_has_no_parent_column_content(self):
        self.app.browser._go("/")
        self.layout("columns")
        self.assertEqual(self.app.parent_column.entries("/", False, self.app.browser.sort), (None, ()))

    def test_paging_uses_the_rows_of_the_pane(self):
        self.layout("single")
        single = self.app.viewport().rows
        self.layout("columns")
        compact_rows = self.app.viewport().rows
        self.assertLess(compact_rows, single)                          # two-line rows are taller
        self.press("pagedown")
        self.assertEqual(self.app.browser.cursor, compact_rows)


class DualPaneTests(LayoutCase):
    def setUp(self):
        super().setUp()
        self.layout("dual")

    def test_each_pane_has_its_own_folder_and_cursor(self):
        self.app.browser.focus_name("alpha")
        self.press("ctrl+tab")
        self.assertEqual(self.app.active, 1)
        self.app.browser.focus_name("beta")
        self.press("right")                                            # enters beta in the second pane
        self.assertEqual(self.app.browsers[1].path, str(self.home / "beta"))
        self.assertEqual(self.app.browsers[0].path, str(self.home))
        self.assertEqual(self.app.browsers[0].current.name, "alpha")
        self.press("ctrl+tab")
        self.assertEqual(self.app.active, 0)

    def test_the_active_pane_gets_the_keys_and_its_own_rows(self):
        self.press("ctrl+tab", "down", "down")
        self.assertEqual((self.app.browsers[0].cursor, self.app.browsers[1].cursor), (0, 2))

    def test_copy_to_the_other_pane(self):
        self.app.browsers[1]._go(str(self.home / "beta"))
        self.app.browser.focus_name("file01.txt")
        self.press("shift+f5")
        self.assertTrue(self.wait_done())
        self.assertEqual((self.home / "beta" / "file01.txt").read_text(), "content of file 1\nsecond line")
        self.assertTrue((self.home / "file01.txt").exists())
        self.assertEqual([e.name for e in self.app.browsers[1].entries], ["file01.txt"])     # the other pane shows it at once

    def test_move_to_the_other_pane_with_a_selection(self):
        self.app.browsers[1]._go(str(self.home / "gamma"))
        self.app.browser.select_paths([str(self.home / "file02.txt"), str(self.home / "file03.txt")])
        self.press("shift+f6")
        self.assertTrue(self.wait_done())
        self.assertEqual(sorted(os.listdir(self.home / "gamma")), ["file02.txt", "file03.txt"])
        self.assertFalse((self.home / "file02.txt").exists())
        self.assertNotIn("file02.txt", [e.name for e in self.app.browsers[0].entries])

    def test_without_two_lists_the_other_pane_actions_explain(self):
        self.layout("single")
        self.press("shift+f5")
        self.assertIn("Show two lists", self.app._toast)
        self.press("ctrl+tab")
        self.assertEqual(self.app.active, 0)

    def test_switching_back_to_one_list_returns_to_the_first_pane(self):
        self.press("ctrl+tab")
        self.layout("single")
        self.assertEqual(self.app.active, 0)

    def wait_done(self, timeout=8.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.files.tick()
            if not self.app.files.busy:
                self.app.draw()
                return True
            time.sleep(0.01)
        return False


class EverythingDrawsTests(LayoutCase):
    def test_every_layout_skin_and_size(self):
        for layout in ("auto", "single", "preview", "columns", "dual"):
            self.app.settings_store.set("explorer.layout", layout)
            for key in skin_keys():
                for variant in skin_class(key).variants:
                    self.app._set_look(key, variant)
                    for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (800, 480, 160), (1920, 1080, 96), (320, 240, 96)):
                        self.app.screen = pygame.display.set_mode((w, h))
                        self.app.ppi = ppi
                        self.app._apply_appearance()
                        self.app.draw()
                        self.press("v", "v")                                 # grid and back
        for name in ("file05.txt", "alpha"):
            self.app.browser.focus_name(name)
            self.settle_preview()


class SkinPaneHooksTests(unittest.TestCase):
    def draw(self, skin, w, h, ppi, fn):
        p = Painter(pygame.Surface((w, h)), skin, make_metrics(w, h, ppi))
        skin.paint_background(p)
        fn(p, p.skin)

    def test_pane_frames_and_every_kind_of_preview(self):
        big = pygame.Surface((300, 200))
        big.fill((10, 200, 10))
        previews = [PreviewView("empty"), PreviewView("loading", "x"), PreviewView("error", "x", note="Permission denied"),
                    PreviewView("text", "notes.md", "2 kB", (), tuple("line %d of a rather long text " % i * 3 for i in range(100)), None, "Showing the first 80 lines"),
                    PreviewView("image", "p.png", "3 MB", (("Dimensions", "900 × 600"), ("Format", "PNG")), (), big),
                    PreviewView("folder", "d", "40 items", (("Folders", "3"), ("Files", "37")), tuple("name%d.txt" % i for i in range(100)), None, "Showing the first 100 items"),
                    PreviewView("info", "blob.bin", "1 kB", (("Type", "File"),) * 20, (), None, "No preview for this type yet"),
                    PreviewView("text", "é" * 300, "", (), ("é" * 500,), None, "")]
        for key in skin_keys():
            for variant in skin_class(key).variants:
                skin = make_skin(key, variant)
                for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (320, 240, 96)):
                    def go(p, s):
                        rect = pygame.Rect(w // 3, s.header_u, w - w // 3, h - 2 * s.header_u).clip(p.rect)
                        for first in (True, False):
                            for title in ("", "Preview", "x" * 200):
                                inner = s.paint_pane_frame(p, rect, title, True, first)
                                self.assertTrue(rect.contains(inner) or inner.size == (0, 0) or inner.h > 0)
                        for v in previews:
                            s.paint_preview(p, rect, v)
                    self.draw(skin, w, h, ppi, go)

    def test_preview_text_never_leaves_its_pane(self):
        for key in skin_keys():
            skin = make_skin(key)
            for w, h, ppi in ((1280, 720, 295), (320, 240, 96)):
                rect = pygame.Rect(w // 2, 100 if h > 300 else 20, w // 2 - 30, h - 130 if h > 300 else h - 40)
                v = PreviewView("text", "t" * 300, "s" * 300, (("l" * 200, "v" * 200),), ("x" * 400,) * 80, None, "n" * 300)
                p = Painter(pygame.Surface((w, h)), skin, make_metrics(w, h, ppi))
                skin.paint_background(p)
                before = pygame.surfarray.array3d(p.surface).copy()
                skin.paint_preview(p, rect, v)
                after = pygame.surfarray.array3d(p.surface)
                diff = (abs(after.astype(int) - before.astype(int)).sum(axis=2) > 0)
                ys, xs = diff.nonzero()[1], diff.nonzero()[0]
                self.assertTrue(xs.min() >= rect.left and xs.max() <= rect.right, (key, w))
                self.assertTrue(ys.max() <= rect.bottom, (key, w))


class PreviewRedrawTests(LayoutCase):
    def test_a_preview_that_arrives_after_the_loading_frame_is_drawn_without_a_key_press(self):
        """The loop redraws while `_preview_busy()`. The preview may arrive just after "loading" was drawn: the app must
        still ask for one more frame, or the pane stays on "loading" until a key is pressed."""
        import unittest.mock as mock
        self.app.settings_store.set("explorer.layout", "preview")
        self.app.browser.focus_name("file01.txt")
        self.app.draw()
        self.settle_preview()                                            # the preview is ready and drawn
        self.assertFalse(self.app._preview_busy())
        with mock.patch.object(self.app.preview, "get", return_value=None):   # the frame being drawn saw it as not ready
            self.app.draw()
            self.assertTrue(self.app._preview_busy())
        self.assertTrue(self.app._preview_busy(), "the pane shows loading while the preview is ready: one more frame is needed")
        self.app.draw()
        self.assertFalse(self.app._preview_busy())


if __name__ == "__main__":
    unittest.main()
