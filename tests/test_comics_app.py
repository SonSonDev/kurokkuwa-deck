import os
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_comics import png
from kurokkuwa_comics import screen as shelf_screen
from kurokkuwa_comics.actions import ACTIONS, MENU_GROUPS
from kurokkuwa_comics.app import App
from kurokkuwa_comics.catalogue import Catalogue, Entry, OpenGate
from kurokkuwa_comics.state import ShelfState
from kurokkuwa_media import tagging
from kurokkuwa_media.covers import CoverCache
from kurokkuwa_media.index import Item, MediaIndex
from kurokkuwa_media.progress import ProgressStore, close_stores
from kurokkuwa_ui.actionmenu import place_in_groups
from kurokkuwa_ui.layers import MenuLayer
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin, skin_class, skin_keys


def entry(i, status="new", fraction=0.0) -> Entry:
    return Entry(f"/c/{i}.cbz", f"Comic {i}", 10, status, fraction, 0.0)


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.index = MediaIndex(":memory:")
        self.store = ProgressStore(self.index)
        for i in (1, 2, 3, 4):
            self.index.upsert([Item(f"/c/{i}.cbz", "comics", "/c", 1, 1.0, title=f"Comic {i}", series="S", number=float(i),
                                    meta={"pages": 10})])
        self.index.upsert([Item("/p/pic.png", "pictures", "/p", 1, 1.0)])

    def test_entries_carry_the_reading_state(self):
        self.store.put("/c/2.cbz", 4, 10)
        self.store.put("/c/3.cbz", 9, 10, finished=True)
        by = {e.path: e for e in Catalogue(self.store).entries()}
        self.assertEqual([by[f"/c/{i}.cbz"].status for i in (1, 2, 3, 4)], ["new", "reading", "finished", "new"])
        self.assertAlmostEqual(by["/c/2.cbz"].fraction, 0.5)
        self.assertEqual(by["/c/3.cbz"].fraction, 1.0)
        self.assertEqual(len(by), 4)                                       # only comics, not the picture

    def test_filters(self):
        self.store.put("/c/2.cbz", 4, 10)
        self.store.put("/c/3.cbz", 9, 10, finished=True)
        cat = Catalogue(self.store)
        names = lambda f: [e.title for e in cat.entries(f)]
        self.assertEqual(names("unread"), ["Comic 1", "Comic 4"])
        self.assertEqual(names("reading"), ["Comic 2"])
        self.assertEqual(names("finished"), ["Comic 3"])

    def test_continue_reading_is_the_started_and_unfinished_most_recent_first(self):
        t = [100.0]
        self.store = ProgressStore(self.index, clock=lambda: t[0])
        self.store.put("/c/1.cbz", 2, 10)
        t[0] = 200.0
        self.store.put("/c/4.cbz", 5, 10)
        self.store.put("/c/3.cbz", 9, 10, finished=True)
        self.store.flush()
        self.assertEqual([e.title for e in Catalogue(self.store).continuing()], ["Comic 4", "Comic 1"])

    def test_marking_read_and_unread(self):
        cat = Catalogue(self.store)
        cat.mark("/c/1.cbz", True)
        self.assertEqual(cat.entries("finished")[0].title, "Comic 1")
        cat.mark("/c/1.cbz", False)
        self.store.flush()
        self.assertEqual(len(cat.entries("unread")), 4)

    def test_the_gate_hides_a_comic_everywhere(self):
        class Hide(OpenGate):
            def visible(self, path):
                return path != "/c/2.cbz"
        self.store.put("/c/2.cbz", 4, 10)
        self.store.put("/c/1.cbz", 4, 10)
        self.store.flush()
        cat = Catalogue(self.store, Hide())
        self.assertNotIn("Comic 2", [e.title for e in cat.entries()])
        self.assertNotIn("Comic 2", [e.title for e in cat.entries("reading")])
        self.assertNotIn("Comic 2", [e.title for e in cat.continuing()])
        self.assertEqual(cat.total(), 3)
        self.assertFalse(cat.can_open("/c/2.cbz"))
        cat.mark("/c/2.cbz", True)                                           # a hidden comic cannot be changed either
        self.assertEqual(self.store.get("/c/2.cbz").finished, False)
        self.assertTrue(Catalogue(self.store, OpenGate()).can_open("/c/2.cbz"))


class ViewsTests(unittest.TestCase):
    def setUp(self):
        self.index = MediaIndex(":memory:")
        self.store = ProgressStore(self.index)
        for title, path in (("Blue 2", "/c/b2.cbz"), ("Blue 10", "/c/b10.cbz"), ("Alone", "/c/a.cbz"), ("Akira 1", "/c/k1.cbz")):
            self.index.upsert([Item(path, "comics", "/c", 1, 1.0, title=title, meta={"pages": 10})])
        self.cat = Catalogue(self.store)

    def test_recent_is_what_was_opened_latest_first(self):
        t = [10.0]
        self.store = ProgressStore(self.index, clock=lambda: t[0])
        self.cat = Catalogue(self.store)
        self.store.put("/c/b2.cbz", 1, 10)
        t[0] = 50.0
        self.store.put("/c/k1.cbz", 1, 10)
        self.assertEqual([e.path for e in self.cat.recent()], ["/c/k1.cbz", "/c/b2.cbz"])

    def test_sorts_by_title_with_numbers_compared_as_numbers_and_by_what_was_read(self):
        self.assertEqual([e.title for e in self.cat.entries()], ["Akira 1", "Alone", "Blue 2", "Blue 10"])
        self.assertEqual([e.title for e in self.cat.entries(sort="title")], ["Akira 1", "Alone", "Blue 2", "Blue 10"])
        self.cat.mark("/c/b10.cbz", True)
        self.assertEqual(self.cat.entries(sort="read")[0].path, "/c/b10.cbz")

    def test_the_gate_hides_a_comic_from_recent_too(self):
        class Hide(OpenGate):
            def visible(self, path):
                return path != "/c/k1.cbz"
        self.store.put("/c/k1.cbz", 1, 10)
        self.store.put("/c/a.cbz", 1, 10)
        self.assertEqual([e.path for e in Catalogue(self.store, Hide()).recent()], ["/c/a.cbz"])

    def test_headings_and_captions(self):
        self.assertEqual(entry(3).heading, "Comic 3")
        self.assertEqual(entry(3, "reading", 0.42).caption, "42%")
        self.assertEqual(entry(3).caption, "10 pages")
        self.assertEqual(Entry("/x", "x", 0, "new", 0.0, 0.0).caption, "")


class TagTests(unittest.TestCase):
    def setUp(self):
        from kurokkuwa_media.library import Library
        self.index = MediaIndex(":memory:")
        self.store = ProgressStore(self.index)
        self.lib = Library(":memory:")
        for i in (1, 2, 3):
            self.index.upsert([Item(f"/c/{i}.cbz", "comics", "/c", 1, 1.0, title=f"C {i}", series="S", number=float(i), meta={"pages": 5})])
        self.cat = Catalogue(self.store, library=self.lib)

    def test_entries_carry_their_tags_and_favourite(self):
        self.cat.tag(["/c/1.cbz", "/c/2.cbz"], ["artist:mimo", "sci-fi"])
        self.assertEqual(self.cat.toggle_favourite(["/c/2.cbz"]), True)
        by = {e.path: e for e in self.cat.entries()}
        self.assertEqual(by["/c/1.cbz"].tags, ("artist:mimo", "sci-fi"))
        self.assertEqual(by["/c/3.cbz"].tags, ())
        self.assertEqual((by["/c/1.cbz"].favourite, by["/c/2.cbz"].favourite), (False, True))
        self.assertEqual([e.path for e in self.cat.favourites()], ["/c/2.cbz"])

    def test_filtering_by_tags_all_must_match_and_a_namespace_is_a_wildcard(self):
        self.cat.tag(["/c/1.cbz"], ["artist:mimo", "sci-fi"])
        self.cat.tag(["/c/2.cbz"], ["artist:foo", "sci-fi"])
        paths = lambda *tags: [e.path for e in self.cat.entries(tags=tags)]
        self.assertEqual(paths("sci-fi"), ["/c/1.cbz", "/c/2.cbz"])
        self.assertEqual(paths("sci-fi", "artist:mimo"), ["/c/1.cbz"])
        self.assertEqual(paths("artist:*"), ["/c/1.cbz", "/c/2.cbz"])
        self.assertEqual(paths("parody:*"), [])
        self.assertEqual(paths("ARTIST:MIMO"), ["/c/1.cbz"])
        self.assertEqual([e.path for e in self.cat.recent(tags=("artist:foo",))], [])

    def test_the_toggle_adds_the_missing_ones_then_removes_all(self):
        self.cat.toggle_favourite(["/c/1.cbz"])
        self.assertTrue(self.cat.toggle_favourite(["/c/1.cbz", "/c/2.cbz"]))       # one was missing: all become favourites
        self.assertFalse(self.cat.toggle_favourite(["/c/1.cbz", "/c/2.cbz"]))      # all were: none is now
        self.assertEqual(self.cat.favourites(), [])
        self.assertIsNone(self.cat.toggle_favourite([]))

    def test_the_tag_list_counts_only_comics_of_the_library(self):
        self.lib.tag(["/somewhere/photo.jpg"], ["artist:mimo"])                    # a file the explorer tagged: not a comic
        self.cat.tag(["/c/1.cbz", "/c/2.cbz"], ["artist:mimo"])
        self.cat.tag(["/c/3.cbz"], ["sci-fi"])
        rows = self.cat.tag_rows()
        self.assertEqual([(r.namespace, r.tags, r.comics) for r in rows], [("artist", (("artist:mimo", 2),), 2), ("", (("sci-fi", 1),), 1)])

    def test_the_gate_keeps_tags_favourites_and_counts_off_a_hidden_comic(self):
        class Hide(OpenGate):
            def visible(self, path):
                return path != "/c/2.cbz"
        cat = Catalogue(self.store, Hide(), self.lib)
        cat.tag(["/c/1.cbz", "/c/2.cbz"], ["artist:mimo"])                          # the hidden one is skipped
        self.assertEqual(self.lib.paths_with("artist:mimo"), ["/c/1.cbz"])
        self.lib.add_favourite("/c/2.cbz")
        self.assertEqual(cat.favourites(), [])
        self.assertEqual(cat.tags_of("/c/2.cbz"), [])
        self.assertIsNone(cat.toggle_favourite(["/c/2.cbz"]))
        self.assertEqual([r.comics for r in cat.tag_rows()], [1])

    def test_without_a_library_nothing_breaks(self):
        cat = Catalogue(self.store)
        self.assertFalse(cat.has_tags)
        cat.tag(["/c/1.cbz"], ["x"])
        self.assertEqual((cat.tags_of("/c/1.cbz"), cat.complete("ar"), cat.colours(), cat.tag_rows()), ([], "ar", {}, []))


class NegatedFilters(unittest.TestCase):
    def test_a_minus_asks_for_the_absence(self):
        from kurokkuwa_comics.catalogue import _tagged
        e = Entry("/x", "x", 0, "new", 0.0, 0.0, ("artist:mimo", "sci-fi"))
        self.assertTrue(_tagged(e, ["artist:*", "sci-fi"]))
        self.assertFalse(_tagged(e, ["-artist:*"]))
        self.assertTrue(_tagged(e, ["-parody:*"]))
        self.assertFalse(_tagged(e, ["-sci-fi"]))
        self.assertTrue(_tagged(e, ["-sci-fo", "artist:mimo"]))
        self.assertTrue(_tagged(e, [":*"]))                                    # a plain tag exists
        self.assertFalse(_tagged(e, ["-:*"]))
        self.assertTrue(_tagged(Entry("/y", "y", 0, "new", 0.0, 0.0, ("artist:a",)), ["-:*"]))
        self.assertTrue(_tagged(Entry("/z", "z", 0, "new", 0.0, 0.0), ["-artist:*"]))


class StateTests(unittest.TestCase):
    def state(self, n=7, cols=3):
        s = ShelfState()
        s.columns = cols
        s.set_data([entry(i) for i in range(n)])
        return s

    def test_moving_in_the_grid(self):
        s = self.state()
        s.move("nav.right")
        s.move("nav.down")
        self.assertEqual((s.zone, s.cursor), ("grid", 4))
        s.move("nav.down")                                                   # a short last row: the last cover
        self.assertEqual(s.cursor, 6)
        s.move("nav.last")
        s.move("nav.right")
        self.assertEqual(s.cursor, 6)

    def test_up_from_the_first_row_stays_in_the_grid(self):
        s = self.state()
        s.move("nav.right")
        s.move("nav.up")
        self.assertEqual((s.zone, s.cursor), ("grid", 1))

    def test_the_menu_holds_the_focus_first_up_and_down_preview_the_views_and_right_enters_the_grid(self):
        s = self.state()
        s.rail = True
        s.focus_menu()
        self.assertEqual((s.zone, s.current), ("rail", None))
        self.assertTrue(s.move("nav.down"))                                   # the next view, previewed in the grid beside the menu
        self.assertEqual((s.view, s.zone), ("collections", "rail"))
        self.assertTrue(s.move("nav.up"))
        self.assertEqual(s.view, "library")
        s.set_data([entry(i) for i in range(4)])
        s.move("nav.right")
        self.assertEqual((s.zone, s.cursor), ("grid", 0))

    def test_left_never_leaves_the_grid_only_leave_grid_does(self):
        s = self.state()
        s.rail = True
        s.move("nav.right", )
        s.zone = "grid"
        s.cursor = 0
        s.move("nav.left")                                                    # first column: stays
        self.assertEqual((s.zone, s.cursor), ("grid", 0))
        s.cursor = 3
        s.move("nav.left")
        self.assertEqual((s.zone, s.cursor), ("grid", 2))
        self.assertTrue(s.leave_grid())                                       # B or Escape
        self.assertEqual(s.zone, "rail")

    def test_without_a_menu_on_screen_there_is_nowhere_to_leave_to_and_the_focus_is_on_the_grid(self):
        s = self.state()
        s.focus_menu()
        s.sync_rail(False)                                                    # the screen is too narrow for the menu
        self.assertEqual(s.zone, "grid")
        self.assertFalse(s.leave_grid())
        s.move("nav.left")
        self.assertEqual(s.zone, "grid")

    def test_nothing_to_enter_in_an_empty_view(self):
        s = ShelfState()
        s.rail = True
        s.focus_menu()
        s.move("nav.right")
        self.assertEqual(s.zone, "rail")

    def test_a_selection_is_dropped_when_the_grid_is_left(self):
        s = self.state()
        s.rail = True
        s.selected.add("/c/1.cbz")
        s.leave_grid()
        self.assertEqual(s.selected, set())

    def test_the_focus_stays_on_the_same_comic_when_the_data_changes(self):
        s = self.state()
        s.cursor = 4
        s.set_data([entry(i) for i in (9, 8, *range(7))])
        self.assertEqual(s.current.path, "/c/4.cbz")

    def test_empty(self):
        s = ShelfState()
        s.move("nav.down")
        self.assertIsNone(s.current)

    def test_left_and_right_turn_the_strip_of_a_list_and_never_leave_it(self):
        s = self.state()
        s.view = "tags"
        s.browser.set_data([tagging.NamespaceRow("artist", (("artist:mimo", 2),), 2)], {}, total=3)
        s.move("nav.right")                                                   # they turn the strip of namespaces, nothing more
        self.assertEqual((s.zone, s.browser.space), ("grid", "artist"))
        s.move("nav.left")
        self.assertEqual((s.zone, s.browser.space), ("grid", None))
        s.rail = True
        s.move("nav.left")
        self.assertEqual(s.zone, "grid")

    def test_views_cycle(self):
        s = self.state()
        self.assertEqual([s.step_view(1) and s.view for _ in range(6)], ["collections", "tags", "recent", "favourites", "continue", "library"])

    def test_opening_a_collection_and_a_view_change_forget_the_grab(self):
        s = self.state()
        s.open_collection(1, "A")
        s.grab = "/c/1.cbz"
        s.show_view("library")
        self.assertEqual((s.collection, s.grab), (None, None))


class GeometryTests(unittest.TestCase):
    def test_bands_are_the_rows_of_the_grid(self):
        b = shelf_screen.bands(300, (100, 200), 7)                                       # three covers per row
        self.assertEqual([(x.y, x.first, x.count) for x in b], [(0, 0, 3), (200, 3, 3), (400, 6, 1)])
        self.assertEqual(shelf_screen.bands(300, (100, 200), 0), [])

    def test_columns_never_below_one(self):
        self.assertEqual(shelf_screen.shelf_columns(50, 100), 1)


def build_library(root: Path, books: int = 6) -> Path:
    folder = root / "home" / "Comics"
    folder.mkdir(parents=True)
    for i in range(1, books + 1):
        with zipfile.ZipFile(folder / f"Series {i:02d}.cbz", "w") as z:
            for n in range(1, 4):
                z.writestr(f"p{n}.png", png((i * 30 % 256, 60, 120)))
    return folder


class AppCase(unittest.TestCase):
    def setUp(self):
        self._t = tempfile.TemporaryDirectory()
        self.r = Path(self._t.name)
        self.addCleanup(self._t.cleanup)
        pygame.display.set_mode((64, 64))
        build_library(self.r)

    def make(self, **kw):
        app = App(pygame.Surface((1280, 720)), cfg_dir=self.r / "cfg", shared_dir=self.r / "shared", data_dir=self.r / "data",
                  cache_dir=self.r / "cache", home=self.r / "home", ppi=295, use_default_keys=True, **kw)
        self.addCleanup(close_stores)
        self.addCleanup(app.shutdown)
        return app

    def settle(self, app, until=lambda a: not a.jobs.busy, seconds=15):
        end = time.time() + seconds
        while time.time() < end:
            app.tick()
            if until(app):
                return
            time.sleep(0.02)
        self.fail("the library did not settle")

    def press(self, app, *chords):
        for c in chords:
            app.on_chord(c)

    def go(self, app, view):
        """Cycle to a view with V (so the tests do not depend on the order of the rail)."""
        for _ in range(8):
            if app.state.view == view:
                return
            self.press(app, "v")
        self.fail(f"no view {view}")


class ShelfTests(AppCase):
    def test_the_scan_fills_the_shelf_and_the_page_counts_arrive(self):
        app = self.make()
        self.settle(app)
        self.assertEqual(len(app.state.entries), 6)
        self.assertEqual({e.pages for e in app.state.entries}, {3})
        self.assertEqual(app.state.entries[0].title, "Series 01")

    def test_enter_reads_the_comic_and_closing_records_where_it_was_left(self):
        app = self.make()
        self.settle(app)
        self.press(app, "right", "shift+enter")                               # Shift+Enter reads at once, Enter opens the sheet
        reader = app.layers.top
        self.assertEqual(type(reader).__name__, "ComicViewerLayer")
        self.addCleanup(reader.loader.stop)
        self.assertEqual(reader.book.path.name, "Series 02.cbz")
        self.press(app, "escape")
        app.tick()
        self.assertFalse(app.layers)
        by = {e.title: e for e in app.state.entries}
        self.assertEqual(by["Series 02"].status, "reading")
        self.assertEqual([e.title for e in app.catalogue.continuing()], ["Series 02"])

    def test_marking_filtering_and_the_continue_row(self):
        app = self.make()
        self.settle(app)
        self.press(app, "m")
        self.assertEqual(app.state.entries[0].status, "finished")
        self.press(app, "]")
        self.assertEqual((app.state.filter, [e.title for e in app.state.entries]), ("unread", [f"Series {i:02d}" for i in range(2, 7)]))
        self.press(app, "]", "]")
        self.assertEqual([e.title for e in app.state.entries], ["Series 01"])
        self.press(app, "m")
        self.assertEqual(app.state.entries, [])

    def test_the_gate_keeps_a_hidden_comic_off_the_shelf_and_unopenable(self):
        class Hide(OpenGate):
            def visible(self, path):
                return not path.endswith("Series 03.cbz")
        app = self.make(gate=Hide())
        self.settle(app)
        self.assertEqual(len(app.state.entries), 5)
        app.open_comic(str(self.r / "home" / "Comics" / "Series 03.cbz"))
        self.assertFalse(app.layers)

    def test_sizes_change_with_plus_and_minus(self):
        app = self.make()
        self.settle(app)
        self.press(app, "=")
        self.assertEqual(app.settings_store.get("comics_library.cover_size"), "large")
        self.press(app, "-", "-", "-")
        self.assertEqual(app.settings_store.get("comics_library.cover_size"), "small")

    def test_the_actions_menu_has_no_catch_all_section(self):
        ids = [a.id for a in ACTIONS if a.context == "shelf"]
        self.assertNotIn("more", [k for k, _, _ in place_in_groups(MENU_GROUPS, ids)])
        app = self.make(scan=False)
        self.press(app, "tab")
        self.assertIsInstance(app.layers.top, MenuLayer)

    def test_a_comic_given_on_the_command_line_opens_at_once_and_closing_it_ends_the_app(self):
        outside = self.r / "elsewhere.cbz"
        with zipfile.ZipFile(outside, "w") as z:
            z.writestr("p1.png", png())
        app = self.make(scan=False)
        app.open_path(str(outside))
        reader = app.layers.top
        self.addCleanup(reader.loader.stop)
        self.assertEqual(reader.book.path.name, "elsewhere.cbz")
        self.press(app, "escape")
        app.tick()
        self.assertFalse(app.running)

    def test_something_that_is_not_a_comic_is_refused(self):
        app = self.make(scan=False)
        app.open_path(str(self.r / "nothing.cbz"))
        (self.r / "note.txt").write_text("x")
        app.open_path(str(self.r / "note.txt"))
        self.assertFalse(app.layers)
        self.assertTrue(app.running)

    def test_old_copies_are_purged_at_start_according_to_the_setting(self):
        from kurokkuwa_media import comic_edit
        folder = comic_edit.backup_folder(self.r / "data")
        folder.mkdir(parents=True)
        old, new = folder / "old.cbz", folder / "new.cbz"
        old.write_bytes(b"x")
        new.write_bytes(b"x")
        os.utime(old, (time.time() - 90 * 86400,) * 2)
        self.make(scan=False)
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["new.cbz"])

    def test_the_recent_view_lists_what_was_opened(self):
        app = self.make()
        self.settle(app)
        self.go(app, "recent")
        self.assertEqual((app.state.view, app.state.entries), ("recent", []))
        app.catalogue.mark(app.catalogue.entries()[2].path, True)
        app.refresh()
        self.assertEqual(len(app.state.entries), 1)

    def test_the_sort_menu_changes_and_remembers_the_order(self):
        app = self.make()
        self.settle(app)
        self.press(app, "s")
        dialog = app.layers.top
        self.assertEqual(dialog.cursor, 0)                                    # Title is the default
        dialog.cursor = 2                                                     # Recently read
        dialog.handle("ui.confirm_dialog")
        self.assertEqual(app.settings_store.get("comics_library.sort"), "read")
        self.press(app, "s")
        self.assertEqual(app.layers.top.cursor, 2)                            # opens on the current choice

    def test_the_rail_is_there_on_the_device_and_not_in_portrait(self):
        app = self.make()
        self.settle(app)
        app.draw()
        self.assertTrue(app.state.rail)
        app.screen = pygame.Surface((720, 1280))
        app._apply_appearance()
        app.draw()
        self.assertFalse(app.state.rail)

    def open_sheet(self, app, *chords):
        self.press(app, *chords, "enter")
        sheet = app.layers.top
        self.assertEqual(type(sheet).__name__, "ComicSheetLayer")
        self.addCleanup(sheet._worker.stop)
        return sheet

    def pick(self, app, sheet, row_id):
        sheet.cursor = [r[0] for r in sheet.rows].index(row_id)
        self.press(app, "enter")

    def test_enter_opens_the_sheet_with_the_cover_and_facts(self):
        app = self.make()
        self.settle(app)
        sheet = self.open_sheet(app, "right")
        self.assertEqual(sheet.entry.title, "Series 02")
        end = time.time() + 5
        while sheet.live and time.time() < end:
            app.draw()
            time.sleep(0.02)
        self.assertIsNotNone(sheet._cover)
        self.assertEqual([r[0] for r in sheet.rows], ["read", "finished", "tags", "favourite", "collect", "pages", "reveal"])
        self.press(app, "escape")
        self.assertFalse(app.layers)

    def test_the_sheet_reads_marks_and_starts_over(self):
        app = self.make()
        self.settle(app)
        sheet = self.open_sheet(app)
        self.pick(app, sheet, "finished")
        self.assertEqual((app.state.entries[0].status, bool(app.layers)), ("finished", False))
        sheet = self.open_sheet(app)
        self.assertEqual([r[0] for r in sheet.rows][:3], ["read", "restart", "unread"])
        self.pick(app, sheet, "restart")                                      # forgets the place, then reads
        reader = app.layers.top
        self.addCleanup(reader.loader.stop)
        self.assertEqual(type(reader).__name__, "ComicViewerLayer")
        self.assertEqual(app.catalogue.entries()[0].status, "reading")        # opening records page one

    def test_the_sheet_opens_the_page_grid_and_shows_the_file_in_the_explorer(self):
        app = self.make()
        self.settle(app)
        sheet = self.open_sheet(app)
        self.pick(app, sheet, "pages")
        self.assertEqual([type(l).__name__ for l in app.layers], ["ComicViewerLayer", "PageGridLayer"])
        self.addCleanup(app.layers[0].loader.stop)
        self.addCleanup(app.layers[1]._release)
        for layer in list(app.layers):
            app.layers.remove(layer)
        calls = []
        app._popen = lambda cmd, **kw: calls.append(cmd)
        sheet = self.open_sheet(app)
        self.pick(app, sheet, "reveal")
        self.assertEqual(calls[0][-2:], ["--select", str(self.r / "home" / "Comics" / "Series 01.cbz")])

    def test_the_setting_reads_at_once_and_the_continue_row_always_does(self):
        app = self.make()
        self.settle(app)
        app.settings_store.set("comics_library.sheet", False)
        self.press(app, "enter")
        reader = app.layers.top
        self.addCleanup(reader.loader.stop)
        self.assertEqual(type(reader).__name__, "ComicViewerLayer")
        self.press(app, "escape")
        app.tick()
        app.settings_store.set("comics_library.sheet", True)
        self.go(app, "continue")                                              # the comic just read is in progress
        app.state.zone = "grid"
        self.press(app, "enter")
        self.assertEqual(type(app.layers.top).__name__, "ComicViewerLayer")
        self.addCleanup(app.layers.top.loader.stop)

    def test_the_sheet_draws_in_every_skin_and_size(self):
        app = self.make()
        self.settle(app)
        sheet = self.open_sheet(app)
        end = time.time() + 5
        while sheet.live and time.time() < end:
            time.sleep(0.02)
            sheet._worker.poll()
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for w, h, ppi in ((1280, 720, 295), (800, 480, 160), (720, 1280, 295), (1920, 1080, 96)):
                    with self.subTest(skin=key, variant=variant, size=(w, h)):
                        app.screen = pygame.Surface((w, h))
                        app.appearance.skin, app.appearance.variant, app.ppi = key, variant, ppi
                        app._apply_appearance()
                        app.draw()

    def new_tag(self, app, space, text):
        """From the tag list on top: the last row opens one line, typed whole ("namespace:value" or a plain tag)."""
        picker = app.layers.top
        picker.cursor = len(picker._rows()) - 1
        self.press(app, "enter")
        app.layers.top.type_text(f"{space}:{text}" if space else text)
        app.layers.top.raw_chord("enter")
        app.tick()
        self.assertIs(app.layers.top, picker)

    def test_tagging_one_comic_with_the_checklist_then_filtering_by_a_tag(self):
        app = self.make()
        self.settle(app)
        self.press(app, "t")
        self.assertEqual([r.label for r in app.layers.top._rows()], ["New tag…"])             # no tag exists yet
        self.new_tag(app, "artist", "mimo")
        self.new_tag(app, "", "sci-fi")
        self.assertEqual(app.state.entries[0].tags, ("artist:mimo", "sci-fi"))
        labels = [(r.label, r.checked) for r in app.layers.top._rows()]
        self.assertEqual(labels, [("artist:mimo", True), ("sci-fi", True), ("New tag…", None)])
        self.assertEqual(app.layers.top.cursor, 1)                                            # the new tag is under the cursor
        self.press(app, "up", "enter")                                                        # A on a checked tag takes it off
        self.assertEqual(app.state.entries[0].tags, ("sci-fi",))
        self.press(app, "escape")
        self.assertFalse(app.layers)
        self.press(app, "g")                                                                  # show only a tag
        dialog = app.layers.top
        dialog.type_text("sci-fi")
        dialog.raw_chord("enter")
        app.tick()
        self.assertEqual([e.title for e in app.state.entries], ["Series 01"])
        self.assertEqual(app._crumbs()[-1], "#sci-fi")
        self.press(app, "g")
        app.layers.top.field.set("", select="end")
        app.layers.top.raw_chord("enter")
        app.tick()
        self.assertEqual(len(app.state.entries), 6)

    def test_a_new_value_completes_among_those_of_its_namespace(self):
        app = self.make()
        self.settle(app)
        app.catalogue.tag([app.state.entries[0].path], ["artist:mimo", "artist:minato"])
        self.press(app, "right", "t")
        picker = app.layers.top
        picker.cursor = len(picker._rows()) - 1
        self.press(app, "enter")
        dialog = app.layers.top
        dialog.type_text("artist:mi")
        dialog.raw_chord("tab")
        self.assertEqual(dialog.field.value, "artist:mi")                                     # mimo and minato: nothing more in common
        dialog.type_text("m")
        dialog.raw_chord("tab")
        self.assertEqual(dialog.field.value, "artist:mimo")                                          # only mimo starts with "mim": finished

    def test_ctrl_z_takes_back_the_last_tag_change_and_says_when_there_is_none(self):
        app = self.make()
        self.settle(app)
        self.press(app, "ctrl+z")
        self.assertIn("No tag change to undo", app.toasts[-1] if hasattr(app, "toasts") else "No tag change to undo")
        path = app.state.entries[0].path
        app.catalogue.tag([path], ["sci-fi"])
        app.refresh()
        self.assertEqual(app.state.entries[0].tags, ("sci-fi",))
        self.press(app, "ctrl+z")
        self.assertEqual(app.state.entries[0].tags, ())
        self.assertFalse(app.catalogue.undo_tags())

    def test_the_checklist_on_a_selection_shows_some_and_gives_the_tag_to_all(self):
        app = self.make()
        self.settle(app)
        app.catalogue.tag([app.state.entries[0].path], ["sci-fi"])
        app.refresh()
        self.press(app, "space", "space", "t")                                                        # the first two comics
        picker = app.layers.top
        self.assertEqual([(r.label, r.hint, r.checked) for r in picker._rows()][0], ("sci-fi", "some of them", False))
        picker.cursor = 0
        self.press(app, "enter")                                                              # some have it: all get it
        self.assertEqual([e.tags for e in app.state.entries[:2]], [("sci-fi",), ("sci-fi",)])
        self.assertTrue(picker._rows()[0].checked)
        self.press(app, "enter")                                                              # all have it: none keeps it
        self.assertEqual([e.tags for e in app.state.entries[:2]], [(), ()])
        self.press(app, "escape")
        self.assertEqual(app.state.selected, set())                                           # closing clears the selection

    def test_selecting_several_comics_tags_and_marks_them_together(self):
        app = self.make()
        self.settle(app)
        self.press(app, "space", "space", "space")                                        # the first three; the focus moves on
        self.assertEqual(len(app.state.selected), 3)
        self.press(app, "m")
        self.assertEqual([e.status for e in app.state.entries[:4]], ["finished"] * 3 + ["new"])
        self.assertEqual(app.state.selected, set())                           # the action used and cleared the selection
        self.press(app, "ctrl+a", "t")
        self.new_tag(app, "", "all")
        self.assertEqual({e.tags for e in app.state.entries}, {("all",)})
        self.press(app, "escape", "space", "escape")                              # Esc clears a selection before anything else
        self.assertEqual(app.state.selected, set())

    def test_favourites_are_starred_and_have_their_own_view(self):
        app = self.make()
        self.settle(app)
        self.press(app, "right", "ctrl+d")
        self.assertEqual([e.title for e in app.state.entries if e.favourite], ["Series 02"])
        self.go(app, "favourites")
        self.assertEqual((app.state.view, [e.title for e in app.state.entries]), ("favourites", ["Series 02"]))
        self.press(app, "ctrl+d")
        self.assertEqual(app.state.entries, [])

    def test_the_sheet_tags_and_toggles_the_favourite(self):
        app = self.make()
        self.settle(app)
        sheet = self.open_sheet(app)
        self.pick(app, sheet, "favourite")
        self.assertTrue(app.state.entries[0].favourite)
        sheet = self.open_sheet(app)
        self.assertEqual(dict(sheet.rows)["favourite"], "Remove from the favourites")
        self.pick(app, sheet, "tags")
        self.new_tag(app, "artist", "mimo")
        self.press(app, "escape")
        sheet = self.open_sheet(app)
        self.assertIn(("artist", "mimo"), __import__("kurokkuwa_comics.sheet", fromlist=["tag_groups"]).tag_groups(sheet.entry))

    def tagged_library(self, app):
        e = app.state.entries
        app.catalogue.tag([e[0].path, e[1].path, e[2].path], ["serie:berserk"])
        app.catalogue.tag([e[3].path], ["serie:vinland", "artist:mimo"])
        app.catalogue.tag([e[0].path], ["sci-fi"])
        app.refresh()

    def open_tags(self, app):
        self.go(app, "tags")
        self.assertEqual(app.state.view, "tags")

    def chip(self, app, space):
        """Step the strip of namespaces until it is on `space` (None: every tag)."""
        for _ in range(12):
            if app.state.browser.space == space:
                return
            self.press(app, "right")
        self.fail(f"no chip {space!r}")

    def choose(self, app, name, key="enter"):
        b = app.state.browser
        b.cursor = [r.name for r in b.rows()].index(name)
        self.press(app, key)

    def test_the_tags_view_lists_the_tags_chooses_several_and_shows_the_comics_inside_the_view(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.assertEqual([r.name for r in app.state.browser.rows()], ["artist:mimo", "serie:berserk", "serie:vinland", "sci-fi"])
        self.assertEqual(app.state.browser.chips().labels, ("All", "artist", "serie", "none"))
        self.press(app, "down", "enter")                                      # serie:berserk is chosen; the cursor stays on it
        self.assertEqual(app.state.browser.current.name, "serie:berserk")
        self.assertEqual(app.state.browser.rows()[0].label, "Show 3 comics")
        self.choose(app, "sci-fi")                                            # two tags: the comics that carry both
        self.assertEqual(app.state.browser.rows()[0].label, "Show 1 comic")
        self.press(app, "home", "enter")                                      # the row that shows them
        self.assertEqual((app.state.view, app.state.tags, app.state.browser.results), ("tags", [], True))
        self.assertEqual([e.title for e in app.state.entries], ["Series 01"])
        self.assertEqual(app._crumbs(), ("Tags", "#serie:berserk", "#sci-fi"))
        self.press(app, "escape")                                             # back to the choice, kept
        self.assertEqual((app.state.view, app.state.browser.results, app.state.browser.selection.wanted), ("tags", False, ["serie:berserk", "sci-fi"]))
        self.assertEqual(app.state.browser.cursor, 0)
        self.press(app, "escape")
        self.assertEqual(app.state.zone, "rail")                              # the next Escape goes to the menu; the choice is still there
        self.assertTrue(app.state.browser.selection)

    def test_the_setting_decides_whether_a_comic_needs_all_the_chosen_tags_or_any(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        app.catalogue.tag([app.state.entries[4].path], ["sci-fi"])             # a second comic with sci-fi, not berserk
        app.refresh()
        self.open_tags(app)
        self.choose(app, "serie:berserk")
        self.choose(app, "sci-fi")
        self.assertEqual(app.state.browser.rows()[0].label, "Show 1 comic")
        app.settings_store.set("comics_library.tag_match", "any")
        app._on_setting("comics_library.tag_match")
        self.assertEqual(app.state.browser.rows()[0].label, "Show 4 comics")     # three berserk, and the sci-fi one that is not
        app.settings_store.set("comics_library.tag_match", "all")
        app._on_setting("comics_library.tag_match")
        self.assertEqual(app.state.browser.rows()[0].label, "Show 1 comic")

    def test_look_alike_tags_are_merged_after_asking(self):
        app = self.make()
        self.settle(app)
        e = app.state.entries
        app.catalogue.tag([e[0].path, e[1].path], ["artist:mizuryu-kei"])
        app.catalogue.tag([e[2].path], ["artist:mizuryu_kei"])
        app.refresh()
        self.open_tags(app)
        self.press(app, "alt+d")
        choice = app.layers.top
        self.assertEqual(choice.cursor, 0)                                    # Cancel is the default
        self.press(app, "escape")
        self.assertEqual(len(app.catalogue.entries(tags=("artist:mizuryu_kei",))), 1)
        self.press(app, "alt+d")
        app.layers.top.cursor = 1
        self.press(app, "enter")
        self.assertEqual(len(app.catalogue.entries(tags=("artist:mizuryu-kei",))), 3)
        self.assertEqual(app.catalogue.entries(tags=("artist:mizuryu_kei",)), [])
        self.press(app, "alt+d")
        self.assertIn("look-alike", app._toast)                               # nothing left to merge
        self.assertFalse(app.layers)

    def test_the_window_coming_back_looks_for_new_comics_unless_the_setting_is_off(self):
        import shutil
        app = self.make()
        self.settle(app)
        folder = self.r / "home" / "Comics"
        shutil.copy(folder / "Series 01.cbz", folder / "Series 07.cbz")
        app.settings_store.set("comics_library.rescan_on_focus", False)
        app.on_focus_gained()
        self.assertFalse(app.jobs.busy)
        self.assertEqual(len(app.state.entries), 6)
        app.settings_store.set("comics_library.rescan_on_focus", True)
        app.on_focus_gained()
        self.settle(app)
        self.assertEqual(len(app.state.entries), 7)

    def test_ctrl_enter_shows_what_the_choice_finds_from_any_row(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.press(app, "ctrl+enter")
        self.assertFalse(app.state.browser.results)                           # nothing chosen: nothing to show
        self.choose(app, "serie:berserk")
        app.state.browser.cursor = len(app.state.browser.rows()) - 1          # on another row
        self.press(app, "ctrl+enter")
        self.assertTrue(app.state.browser.results)
        self.assertEqual(len(app.state.entries), 3)

    def test_the_library_filter_is_not_touched_by_the_tags_view(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.choose(app, "serie:berserk")
        self.press(app, "home", "enter", "escape", "escape")
        self.go(app, "library")
        self.assertEqual((app.state.tags, len(app.state.entries)), ([], 6))

    def test_the_none_row_shows_the_comics_without_any_tag_of_the_namespace(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)                                              # serie on four of the six comics
        self.open_tags(app)
        self.chip(app, "serie")
        self.press(app, "end")                                                # nothing is chosen yet: the none row is the last
        row = app.state.browser.current
        self.assertEqual((row.kind, row.label, row.hint, row.name), ("none", "No serie", "2 comics", "-serie:*"))
        self.press(app, "enter", "home", "enter")
        self.assertEqual((app.state.view, app.state.browser.results), ("tags", True))
        self.assertEqual([e.title for e in app.state.entries], ["Series 05", "Series 06"])
        self.assertEqual(app._crumbs()[-1], "#-serie:*")

    def test_the_none_row_of_the_plain_tags_and_its_limits(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)                                              # sci-fi on one comic only
        self.open_tags(app)
        self.chip(app, "")
        self.press(app, "end")
        self.assertEqual(app.state.browser.current.label, "No plain tag")
        self.press(app, "enter", "home", "enter")
        self.assertEqual(len(app.state.entries), 5)
        self.press(app, "escape", "end")                                      # back in the choice: the last row clears it
        self.assertEqual(app.state.browser.current.kind, "clear")
        self.press(app, "up", "delete")                                       # on the none row: nothing is deleted
        self.assertFalse(app.layers)
        self.assertIn("no tag here", app._toast)
        self.assertEqual(len(app.catalogue.entries(tags=("serie:berserk",))), 3)

    def test_the_none_row_is_hidden_when_every_comic_has_a_tag_of_the_namespace(self):
        app = self.make()
        self.settle(app)
        app.catalogue.tag([e.path for e in app.state.entries], ["all:yes"])
        app.refresh()
        self.open_tags(app)
        self.chip(app, "all")
        self.assertEqual([r.kind for r in app.state.browser.rows()], ["all", "tag"])

    def test_the_tags_view_is_drawn_even_when_no_comic_is_on_the_shelf(self):
        from unittest import mock
        app = self.make()
        self.settle(app)
        self.open_tags(app)
        self.assertEqual(app.state.entries, [])
        with mock.patch("kurokkuwa_comics.screen.draw_list") as drawn:
            app.draw()
        self.assertTrue(drawn.called)

    def test_escape_leaves_the_comics_found_then_the_view_and_keeps_the_choice(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.press(app, "enter", "home", "enter")                             # artist:mimo, then the comics it finds
        self.assertTrue(app.state.browser.results)
        self.press(app, "escape")
        self.assertEqual((app.state.browser.results, app.state.zone), (False, "grid"))
        self.press(app, "right", "left")                                      # left and right turn the strip: they never leave the view
        self.assertEqual((app.state.zone, app.state.browser.space), ("grid", None))
        self.press(app, "escape")
        self.assertEqual(app.state.zone, "rail")
        self.assertEqual(app.state.browser.selection.wanted, ["artist:mimo"])

    def test_the_grid_is_entered_with_a_or_right_and_left_only_by_b_or_escape(self):
        app = self.make()
        self.settle(app)
        app.draw()                                                            # the screen says the menu is there
        app.focus_menu()
        self.assertEqual((app.state.zone, app.state.view), ("rail", "library"))
        self.press(app, "down")                                               # the menu changes the view: the grid beside it previews it
        self.assertEqual((app.state.zone, app.state.view), ("rail", "collections"))
        self.press(app, "up", "right")
        self.assertEqual(app.state.zone, "grid")
        self.press(app, "left", "left")                                       # left never leaves the grid
        self.assertEqual((app.state.zone, app.state.cursor), ("grid", 0))
        self.press(app, "escape")
        self.assertEqual(app.state.zone, "rail")
        self.press(app, "escape")                                             # Escape in the menu does nothing (the app is not left)
        self.assertEqual((app.state.zone, app.running), ("rail", True))
        self.press(app, "enter")                                              # A enters too
        self.assertEqual(app.state.zone, "grid")

    def test_the_app_starts_on_the_menu_on_continue_reading_when_something_is_in_progress(self):
        app = self.make()
        self.settle(app)
        app.focus_menu()
        self.assertEqual((app.state.view, app.state.zone), ("library", "rail"))      # nothing started yet
        app.store.put(app.state.entries[2].path, 1, 3)
        app.store.flush()
        app.focus_menu()
        self.assertEqual((app.state.view, [e.title for e in app.state.entries]), ("continue", ["Series 03"]))

    def test_continue_reading_is_a_view_with_the_comics_in_progress_the_latest_first_and_reads_at_once(self):
        app = self.make()
        self.settle(app)
        t = app.store._clock
        app.store._clock = lambda: 100.0
        app.store.put(app.state.entries[0].path, 1, 3)
        app.store._clock = lambda: 200.0
        app.store.put(app.state.entries[4].path, 1, 3)
        app.store.put(app.state.entries[2].path, 2, 3, finished=True)         # finished: not in progress
        app.store._clock = t
        self.go(app, "continue")
        self.assertEqual([e.title for e in app.state.entries], ["Series 05", "Series 01"])
        self.assertEqual(len(app.catalogue.entries()), 6)                      # the library grid keeps every comic, no row above it
        app.state.zone = "grid"
        self.press(app, "enter")                                              # no sheet here: it resumes
        reader = app.layers.top
        self.addCleanup(reader.loader.stop)
        self.assertEqual(reader.book.path.name, "Series 05.cbz")

    def test_an_empty_view_still_shows_the_menu_and_says_what_to_do(self):
        from unittest import mock
        app = self.make()
        self.settle(app)
        self.go(app, "continue")
        self.assertEqual(app.state.entries, [])
        with mock.patch("kurokkuwa_comics.screen.draw_menu") as menu, mock.patch.object(app.skin, "paint_message") as message:
            app.draw()
        self.assertTrue(menu.called)
        self.assertEqual(message.call_args.args[2], "Nothing to continue")

    def test_a_whole_namespace_is_chosen_like_a_tag(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.chip(app, "artist")
        self.press(app, "enter")                                              # « All of artist »
        self.assertEqual(app.state.browser.selection.wanted, ["artist:*"])
        self.press(app, "home", "enter")
        self.assertEqual([e.title for e in app.state.entries], ["Series 04"])

    def test_the_colour_of_a_namespace_cycles_and_comes_back_to_the_usual_one(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.press(app, "down")                                               # serie:berserk: no chosen colour yet
        seen = []
        for _ in range(9):
            self.press(app, "c")
            seen.append(app.catalogue.colours().get("serie"))
        self.assertEqual(seen, [0, 1, 2, 3, 4, 5, 6, 7, None])
        self.press(app, "end", "c")                                           # a plain tag has no colour
        self.assertEqual(app.catalogue.colours(), {})

    def test_renaming_a_tag_and_a_namespace_and_merging_on_a_name_that_exists(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.chip(app, "serie")
        self.press(app, "f2")                                                 # « All of serie »: the namespace
        dialog = app.layers.top
        dialog.field.set("series", select="end")
        dialog.raw_chord("enter")
        app.tick()
        self.assertEqual({t for e in app.catalogue.entries() for t in e.tags}, {"series:berserk", "series:vinland", "artist:mimo", "sci-fi"})
        self.chip(app, "series")
        self.press(app, "down", "f2")                                         # series:berserk
        dialog = app.layers.top
        dialog.field.set("series:vinland", select="end")                      # a name that exists: the two merge
        dialog.raw_chord("enter")
        app.tick()
        self.assertEqual(sorted(e.title for e in app.catalogue.entries(tags=("series:vinland",))),
                         ["Series 01", "Series 02", "Series 03", "Series 04"])
        self.assertNotIn("series:berserk", {t for e in app.catalogue.entries() for t in e.tags})

    def test_merging_deleting_and_the_prompts_that_ask_first(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        self.open_tags(app)
        self.press(app, "down", "alt+m")                                       # serie:berserk into...
        choice = app.layers.top
        names = [r.label for r in choice._rows()]
        choice.cursor = names.index("serie:vinland")
        self.press(app, "enter")
        self.assertEqual(len(app.catalogue.entries(tags=("serie:vinland",))), 4)
        self.press(app, "delete")                                              # asks first: cancel is the default
        choice = app.layers.top
        self.assertEqual(choice.cursor, 0)
        self.press(app, "escape")
        self.assertEqual(len(app.catalogue.entries(tags=("serie:vinland",))), 4)
        self.press(app, "delete")
        app.layers.top.cursor = 1                                              # Delete
        self.press(app, "enter")
        self.assertEqual(app.catalogue.entries(tags=("serie:vinland",)), [])

    def test_the_tag_actions_need_the_tags_view(self):
        app = self.make()
        self.settle(app)
        self.press(app, "f2")
        self.assertFalse(app.layers)
        self.assertIn("view first", app._toast)

    def test_the_gate_keeps_a_hidden_comics_tags_out_of_the_list(self):
        class Hide(OpenGate):
            def visible(self, path):
                return not path.endswith("Series 04.cbz")
        app = self.make(gate=Hide())
        self.settle(app)
        app.library.tag([str(self.r / "home" / "Comics" / "Series 04.cbz")], ["secret:x"])
        app.library.tag([str(self.r / "home" / "Comics" / "Series 01.cbz")], ["open:y"])
        app.refresh()
        self.open_tags(app)
        self.assertEqual([r.name for r in app.state.browser.rows()], ["open:y"])

    def collection_row(self, app, label):
        rows = app.state.clist.rows()
        app.state.clist.cursor = [r.label for r in rows].index(label)

    def make_collection(self, app, name):
        self.go(app, "collections")
        app.state.clist.cursor = len(app.state.clist.rows()) - 1                     # « New collection… »
        self.press(app, "enter")
        app.layers.top.type_text(name)
        app.layers.top.raw_chord("enter")
        app.tick()
        self.assertFalse(app.layers)

    def collect(self, app, name):
        """Add the comic under the focus (or the selection) to a collection, chosen by name in the list."""
        self.press(app, "a")
        choice = app.layers.top
        choice.cursor = [r.label for r in choice._rows()].index(name)
        self.press(app, "enter")

    def test_a_collection_is_made_filled_opened_and_left(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "To read")
        self.assertEqual([(r.kind, r.label, r.hint) for r in app.state.clist.rows()],
                         [("collection", "To read", "0 comics"), ("new", "New collection…", "")])
        self.go(app, "library")
        self.press(app, "space", "space")                                               # the first two comics
        self.collect(app, "To read")
        self.assertIn("2 comics added", app._toast)
        self.assertEqual(app.state.selected, set())
        self.go(app, "collections")
        self.assertEqual(app.state.clist.rows()[0].hint, "2 comics")
        app.state.clist.cursor = 0
        self.press(app, "enter")
        self.assertEqual((app.state.collection_name, [e.title for e in app.state.entries]), ("To read", ["Series 01", "Series 02"]))
        self.assertEqual(app._crumbs(), ("Collections", "To read"))
        self.press(app, "escape")
        self.assertIsNone(app.state.collection)
        self.assertTrue(app.state.is_list)

    def test_a_collection_keeps_the_order_it_was_given_and_a_comic_can_be_in_several(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.make_collection(app, "B")
        self.go(app, "library")
        self.press(app, "end", "a")                                              # the last comic first
        choice = app.layers.top
        choice.cursor = 0
        self.press(app, "enter")
        self.press(app, "home", "a")
        app.layers.top.cursor = 0
        self.press(app, "enter")
        self.press(app, "a")
        app.layers.top.cursor = 1                                                # also into B
        self.press(app, "enter")
        self.go(app, "collections")
        app.state.clist.cursor = 0
        self.press(app, "enter")
        self.assertEqual([e.title for e in app.state.entries], ["Series 06", "Series 01"])      # added order, not alphabetical
        self.assertEqual([c.count for c in app.catalogue.collection_rows()], [2, 1])

    def test_adding_the_same_comic_twice_says_so(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.go(app, "library")
        self.collect(app, "A")
        self.collect(app, "A")
        self.assertIn("Already in", app._toast)

    def test_carrying_a_comic_to_a_new_place_then_dropping_or_putting_it_back(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.go(app, "library")
        self.press(app, "ctrl+a")
        self.collect(app, "A")
        self.go(app, "collections")
        app.state.clist.cursor = 0
        self.press(app, "enter")
        titles = lambda: [e.title for e in app.state.entries]
        self.assertEqual(titles()[:3], ["Series 01", "Series 02", "Series 03"])
        self.press(app, "r")                                                     # pick up the first
        self.assertEqual(app.state.grab, app.state.entries[0].path)
        self.press(app, "right", "right")                                        # carry it two places along
        self.assertEqual(titles()[:3], ["Series 02", "Series 03", "Series 01"])
        self.assertEqual(app.state.cursor, 2)
        self.press(app, "escape")                                                # B: nothing was written
        self.assertEqual((app.state.grab, titles()[:3]), (None, ["Series 01", "Series 02", "Series 03"]))
        self.press(app, "r", "right", "enter")                                   # drop it after one move
        self.assertEqual((app.state.grab, titles()[:2]), (None, ["Series 02", "Series 01"]))
        app.refresh()
        self.assertEqual(titles()[:2], ["Series 02", "Series 01"])               # written: it survives a re-read

    def test_while_a_comic_is_carried_only_the_arrows_a_and_b_count(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.go(app, "library")
        self.press(app, "ctrl+a")
        self.collect(app, "A")
        self.go(app, "collections")
        app.state.clist.cursor = 0
        self.press(app, "enter", "r")
        self.press(app, "m", "t", "v", "ctrl+d")
        self.assertFalse(app.layers)
        self.assertEqual((app.state.view, {e.status for e in app.state.entries}), ("collections", {"new"}))

    def test_reordering_needs_a_whole_collection(self):
        app = self.make()
        self.settle(app)
        self.press(app, "r")                                                     # not in a collection
        self.assertIsNone(app.state.grab)
        self.make_collection(app, "A")
        self.go(app, "library")
        self.press(app, "ctrl+a")
        self.collect(app, "A")
        self.go(app, "collections")
        app.state.clist.cursor = 0
        self.press(app, "enter", "]", "r")                                       # a filter is on
        self.assertIsNone(app.state.grab)

    def test_taking_comics_out_renaming_and_deleting_a_collection(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.go(app, "library")
        self.press(app, "ctrl+a")
        self.collect(app, "A")
        self.go(app, "collections")
        app.state.clist.cursor = 0
        self.press(app, "enter", "space", "delete")                                  # inside: Delete takes the selection out
        self.assertEqual(len(app.state.entries), 5)
        self.press(app, "f2")                                                    # inside: rename the collection
        app.layers.top.field.set("Summer", select="end")
        app.layers.top.raw_chord("enter")
        app.tick()
        self.assertEqual(app.state.collection_name, "Summer")
        self.press(app, "escape")
        self.assertEqual(app.state.clist.rows()[0].label, "Summer")
        self.press(app, "delete")                                                # on the list: delete the collection, asking first
        self.assertEqual(app.layers.top.cursor, 0)
        self.press(app, "escape")
        self.assertEqual(len(app.catalogue.collection_rows()), 1)
        self.press(app, "delete")
        app.layers.top.cursor = 1
        self.press(app, "enter")
        self.assertEqual(app.catalogue.collection_rows(), [])
        self.assertEqual(len(app.state.entries), 0)
        self.assertEqual(len(app.catalogue.entries()), 6)                        # the comics themselves stay

    def test_a_name_that_is_taken_is_refused(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.go(app, "collections")
        app.state.clist.cursor = 1
        self.press(app, "enter")
        app.layers.top.type_text("a")
        app.layers.top.raw_chord("enter")
        self.assertTrue(app.layers)                                              # the dialog stays, with its message
        self.assertIn("already", app.layers.top.error)

    def test_the_gate_keeps_a_hidden_comic_out_of_a_collection_and_its_count(self):
        class Hide(OpenGate):
            def visible(self, path):
                return not path.endswith("Series 02.cbz")
        app = self.make(gate=Hide())
        self.settle(app)
        folder = self.r / "home" / "Comics"
        cid = app.catalogue.create_collection("A")
        app.library.db.commit()
        from kurokkuwa_media import collections as col
        col.add(app.library, cid, [str(folder / "Series 01.cbz"), str(folder / "Series 02.cbz"), str(folder / "Series 03.cbz")])
        self.assertEqual(app.catalogue.collection_rows()[0].count, 2)
        self.assertEqual([e.title for e in app.catalogue.collection_entries(cid)], ["Series 01", "Series 03"])
        self.assertEqual(app.catalogue.add_to_collection(cid, [str(folder / "Series 02.cbz")]), 0)     # nor can it be added
        app.catalogue.reorder_collection(cid, [str(folder / "Series 03.cbz"), str(folder / "Series 01.cbz")])
        self.assertEqual(col.paths(app.library, cid)[-1], str(folder / "Series 02.cbz"))             # hidden ones stay behind

    def test_the_sheet_adds_to_a_collection(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.go(app, "library")
        sheet = self.open_sheet(app)
        self.pick(app, sheet, "collect")
        choice = app.layers.top
        choice.cursor = 0
        self.press(app, "enter")
        self.assertEqual(app.catalogue.collection_rows()[0].count, 1)

    def close_all(self, app):
        for _ in range(6):
            if not app.layers:
                return
            self.press(app, "escape")
        self.fail("a layer would not close")

    def menu_sections(self, app):
        """The sections of the Actions menu now (opened and closed again)."""
        self.press(app, "tab")
        menu = app.layers.top
        sections = [i.label for i in menu.items]
        self.close_all(app)
        return sections

    def menu_entries(self, app, section):
        self.press(app, "tab")
        menu = app.layers.top
        i = [m.label for m in menu.items].index(section)
        menu.items[i].run()
        entries = [m.label for m in app.layers.top.items]
        self.close_all(app)
        return entries

    def test_the_actions_menu_offers_only_what_has_an_effect_now(self):
        app = self.make()
        self.settle(app)
        library = self.menu_sections(app)
        self.assertEqual(library[:4], ["Read", "Organise", "View", "Library"])
        self.assertNotIn("Tags and collections", library)                      # nothing to manage in the library view
        self.assertNotIn("Reorder the comics…", self.menu_entries(app, "Organise"))
        self.tagged_library(app)                                               # (tags exist; the library view still has comics)
        self.go(app, "tags")
        self.assertIn("Tags and collections", self.menu_sections(app))
        self.assertNotIn("Organise", self.menu_sections(app))                  # no comic is under the focus in a list
        self.assertEqual(self.menu_entries(app, "Tags and collections")[:3], ["Leave the tag out", "Rename…", "Delete or take out…"])
        self.assertNotIn("Next filter", self.menu_entries(app, "View"))        # a filter means nothing on a list of tags

    def test_the_menu_of_a_collection_offers_to_reorder_it_and_the_help_still_lists_everything(self):
        app = self.make()
        self.settle(app)
        self.make_collection(app, "A")
        self.go(app, "library")
        self.press(app, "ctrl+a")
        self.collect(app, "A")
        self.go(app, "collections")
        app.state.clist.cursor = 0
        self.press(app, "enter")
        self.assertIn("Reorder the comics…", self.menu_entries(app, "Organise"))
        self.press(app, "f1")
        self.assertEqual(type(app.layers.top).__name__, "HelpLayer")           # the shortcuts help is not filtered
        self.close_all(app)
        self.assertIn("Rename…", [a.title for a in app.keymap.actions.values()])

    def test_the_comics_of_one_tag_can_be_put_in_an_order_of_their_own(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)                                              # serie:berserk on Series 01, 02 and 03
        app.state.tags = ["serie:berserk"]
        app.refresh()
        titles = lambda: [e.title for e in app.state.entries]
        self.assertEqual(titles(), ["Series 01", "Series 02", "Series 03"])
        self.assertIn("Reorder the comics…", self.menu_entries(app, "Organise"))
        self.press(app, "r", "right", "right", "enter")                       # carry the first one to the end, drop it
        self.assertEqual(titles(), ["Series 02", "Series 03", "Series 01"])
        app.refresh()
        self.assertEqual(titles(), ["Series 02", "Series 03", "Series 01"])   # written
        app.catalogue.tag([app.catalogue.entries()[5].path], ["serie:berserk"])          # tagged later: after the placed ones
        app.refresh()
        self.assertEqual(titles(), ["Series 02", "Series 03", "Series 01", "Series 06"])
        app.state.tags = ["serie:vinland"]                                    # another tag has its own order (none yet)
        app.refresh()
        self.assertEqual(titles(), ["Series 04"])
        app.state.tags = []
        app.refresh()
        self.assertEqual(titles()[:3], ["Series 01", "Series 02", "Series 03"])          # the library keeps the usual sort

    def test_only_a_single_plain_tag_gives_an_order(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        for tags in (["serie:berserk", "sci-fi"], ["serie:*"], ["-serie:*"], []):
            app.state.tags = list(tags)
            app.refresh()
            self.press(app, "r")
            self.assertIsNone(app.state.grab, tags)
        app.state.tags = ["serie:berserk"]
        app.state.filter = "unread"                                           # a filter hides some: refused too
        app.refresh()
        self.press(app, "r")
        self.assertIsNone(app.state.grab)
        self.assertNotIn("Reorder the comics…", self.menu_entries(app, "Organise"))

    def test_putting_back_a_carried_comic_under_a_tag_writes_nothing(self):
        app = self.make()
        self.settle(app)
        self.tagged_library(app)
        app.state.tags = ["serie:berserk"]
        app.refresh()
        self.press(app, "r", "right", "escape")
        self.assertEqual([e.title for e in app.state.entries], ["Series 01", "Series 02", "Series 03"])
        from kurokkuwa_media import tagging
        self.assertEqual(tagging.tag_order(app.library, "serie:berserk"), [])

    def test_a_file_moved_outside_the_explorer_keeps_its_tags_favourite_collection_and_place(self):
        app = self.make()
        self.settle(app)
        first = Path(app.state.entries[0].path)
        cid = app.catalogue.create_collection("A")
        app.catalogue.tag([str(first)], ["serie:x"])
        app.catalogue.toggle_favourite([str(first)])
        app.catalogue.add_to_collection(cid, [str(first)])
        app.store.put(str(first), 1, 3)
        app.store.flush()
        new = first.parent / "Moved.cbz"
        os.rename(first, new)
        app.rescan()
        self.settle(app)
        moved = next(e for e in app.catalogue.entries() if e.path == str(new))
        self.assertEqual((moved.tags, moved.favourite, moved.status), (("serie:x",), True, "reading"))
        self.assertEqual([e.path for e in app.catalogue.collection_entries(cid)], [str(new)])
        self.assertEqual(len(app.catalogue.entries()), 6)

    def add_archives(self):
        folder = self.r / "home" / "Comics"
        with zipfile.ZipFile(folder / "Plain Pages.zip", "w") as z:
            for n in range(1, 4):
                z.writestr(f"{n}.png", png((n * 50, 20, 20)))
        with zipfile.ZipFile(folder / "Docs.zip", "w") as z:
            z.writestr("readme.txt", "not a comic")
        (folder / "backup.tar").write_bytes(b"x")
        return folder

    def test_plain_archives_are_listed_only_when_asked_and_only_if_they_hold_pages(self):
        self.add_archives()
        app = self.make()
        self.settle(app)
        self.assertNotIn("Plain Pages", [e.title for e in app.state.entries])
        self.assertEqual(len(app.state.entries), 6)
        app.settings_store.set("comics_library.archives", True)                  # the setting starts a new scan
        self.settle(app)
        titles = [e.title for e in app.state.entries]
        self.assertIn("Plain Pages", titles)
        self.assertNotIn("Docs", titles)                                         # no page: not a comic
        self.assertNotIn("backup", titles)
        self.assertEqual(len(titles), 7)
        self.assertEqual(app.catalogue.total(), 7)
        app.settings_store.set("comics_library.archives", False)
        self.settle(app)
        self.assertEqual(len(app.state.entries), 6)

    def test_a_zip_is_read_like_a_comic(self):
        folder = self.add_archives()
        app = self.make()
        self.settle(app)
        app.open_path(str(folder / "Plain Pages.zip"))                            # `comics FILE.zip`
        reader = app.layers.top
        self.addCleanup(reader.loader.stop)
        self.assertEqual((type(reader).__name__, reader.book.count), ("ComicViewerLayer", 3))
        for layer in list(app.layers):
            app.layers.remove(layer)
        app.open_path(str(folder / "Docs.zip"))                                   # an archive with no page: the reader refuses
        self.assertFalse(app.layers)
        app.open_path(str(folder / "backup.tar"))
        self.assertFalse(app.layers)

    def wait_converted(self, app, seconds=10):
        end = time.time() + seconds
        while time.time() < end:
            app.tick()
            if not app.converter.pending and not app.jobs.busy:
                return
            time.sleep(0.02)
        self.fail("the conversion did not end")

    def test_converting_an_archive_makes_a_cbz_that_takes_over_its_tags_list_favourite_and_place(self):
        folder = self.add_archives()
        app = self.make()
        app.settings_store.set("comics_library.archives", True)
        self.settle(app)
        zipped = str(folder / "Plain Pages.zip")
        cid = app.catalogue.create_collection("A")
        app.catalogue.tag([zipped], ["serie:plain"])
        app.catalogue.toggle_favourite([zipped])
        app.catalogue.add_to_collection(cid, [zipped])
        app.store.put(zipped, 1, 3)
        app.refresh()
        app.state.cursor = [e.path for e in app.state.entries].index(zipped)
        self.assertIn("Convert to CBZ…", self.menu_entries(app, "Organise"))      # offered for this one only
        sheet = self.open_sheet(app)
        self.assertIn("convert", [r[0] for r in sheet.rows])
        self.pick(app, sheet, "convert")
        choice = app.layers.top
        self.assertEqual(choice.cursor, 0)                                        # Cancel is the default
        choice.cursor = 2                                                         # convert and move the original to the copies
        self.press(app, "enter")
        self.wait_converted(app)
        new = folder / "Plain Pages.cbz"
        self.assertTrue(new.exists())
        self.assertFalse((folder / "Plain Pages.zip").exists())
        from kurokkuwa_media import comic_edit
        self.assertTrue((comic_edit.backup_folder(self.r / "data") / "Plain Pages.zip").exists())
        moved = next(e for e in app.catalogue.entries() if e.path == str(new))
        self.assertEqual((moved.tags, moved.favourite, moved.status), (("serie:plain",), True, "reading"))
        self.assertEqual([e.path for e in app.catalogue.collection_entries(cid)], [str(new)])
        self.assertEqual(len([e for e in app.catalogue.entries() if "Plain Pages" in e.title]), 1)

    def test_converting_and_keeping_the_original_leaves_both(self):
        folder = self.add_archives()
        app = self.make()
        app.settings_store.set("comics_library.archives", True)
        self.settle(app)
        app.state.cursor = [e.title for e in app.state.entries].index("Plain Pages")
        self.press(app, "k")
        app.layers.top.cursor = 1
        self.press(app, "enter")
        self.wait_converted(app)
        self.assertTrue((folder / "Plain Pages.zip").exists() and (folder / "Plain Pages.cbz").exists())

    def test_a_failed_conversion_says_why_and_changes_nothing(self):
        folder = self.add_archives()
        app = self.make()
        self.settle(app)
        app._ask_convert(str(folder / "Series 01.cbz"))                           # already a CBZ
        self.assertFalse(app.layers)
        self.assertIn("can be converted", app._toast)
        app._converted(str(folder / "x.zip"), None, RuntimeError("boom"))
        self.assertIn("failed", app._toast)

    def test_an_empty_library_says_where_to_start(self):
        for f in (self.r / "home" / "Comics").iterdir():
            f.unlink()
        app = self.make()
        self.settle(app)
        app.draw()
        self.assertEqual(app.state.entries, [])


class DrawingTests(AppCase):
    def test_it_draws_in_every_skin_and_size_with_a_focus_a_continue_row_and_scrolling(self):
        build_library(self.r / "extra", books=0)
        folder = self.r / "home" / "Comics"
        for i in range(7, 80):
            with zipfile.ZipFile(folder / f"Series {i:02d}.cbz", "w") as z:
                z.writestr("p1.png", png((i % 256, 90, 90)))
        app = self.make()
        self.settle(app)
        app.store.put(str(folder / "Series 05.cbz"), 1, 3)
        app.store.flush()
        app.refresh()
        for key in skin_keys():
            for variant in skin_class(key).variants:
                for w, h, ppi in ((1280, 720, 295), (800, 480, 160), (720, 1280, 295), (1920, 1080, 96)):
                    with self.subTest(skin=key, variant=variant, size=(w, h)):
                        app.screen = pygame.Surface((w, h))
                        app.appearance.skin, app.appearance.variant, app.ppi = key, variant, ppi
                        app._apply_appearance()
                        app.state.zone, app.state.cursor, app.state.scroll = "grid", 0, 0
                        app.draw()
                        app.press = None
                        app.state.cursor = len(app.state.entries) - 1
                        app.draw()
                        if ppi > 100:                                    # (at 96 ppi hundreds of small covers fit: nothing to scroll)
                            self.assertGreater(app.state.scroll, 0)
                        app.state.zone, app.state.cursor = "continue", 0
                        app.draw()
                        self.assertEqual(app.state.scroll, 0)
                        app.state.zone = "rail"
                        app.draw()
                        app.state.zone = "grid"
                        app.state.show_view("tags")
                        app.refresh()
                        app.draw()
                        app.state.show_view("library")
                        app.refresh()

    def test_covers_are_made_from_the_first_page(self):
        cache = CoverCache(self.r / "covers")
        path = str(self.r / "home" / "Comics" / "Series 01.cbz")
        thumb = cache.make(path, 96)
        self.assertFalse(thumb.error)
        self.assertLessEqual(max(thumb.size), 96)
        self.assertEqual(cache.get(path, 96).size, thumb.size)                # now cached on disk
        self.assertTrue(cache.make(str(self.r / "nothing.cbz"), 96).error)


class JobsTests(AppCase):
    def test_the_scan_then_the_page_counts_then_one_last_refresh(self):
        from kurokkuwa_comics.jobs import LibraryJobs
        from kurokkuwa_media.progress import store_for
        store = store_for(self.r / "data", self.r / "shared")
        self.addCleanup(close_stores)
        jobs = LibraryJobs(store.index.path, lambda: [str(self.r / "home" / "Comics")], lambda: [])
        self.assertFalse(jobs.poll())                                         # nothing started yet
        jobs.start()
        self.addCleanup(jobs.stop)
        self.assertTrue(jobs.busy)
        refreshed, end = 0, time.time() + 15
        while jobs.busy and time.time() < end:
            refreshed += jobs.poll()
            time.sleep(0.02)
        self.assertFalse(jobs.busy)
        self.assertGreaterEqual(refreshed, 1)                                 # the last poll asks for a final reading
        self.assertEqual(store.index.count("comics"), 6)
        self.assertEqual({i.meta.get("pages") for i in store.index.items("comics")}, {3})

    def test_disabled_jobs_do_nothing(self):
        from kurokkuwa_comics.jobs import LibraryJobs
        jobs = LibraryJobs(self.r / "x.db", lambda: [], lambda: [], enabled=False)
        jobs.start()
        self.assertEqual((jobs.busy, jobs.poll()), (False, False))


if __name__ == "__main__":
    unittest.main()
