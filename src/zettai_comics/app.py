"""The Comics application: window, loop and the routing chord → action → layer or screen (same shape as the other apps).

The shelf reads comics through the `Catalogue` only (see catalogue.py); the scan of the chosen folders and the reading of the
archives (page counts) run in background threads and the screen refreshes as they find things."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import pygame

from zettai_core.appearance import Appearance, load_appearance
from zettai_core.i18n import N_, tr, tr_var, trn, use_language
from zettai_core.keymap import Keymap, format_chord, load_keymap
from zettai_core.paths import app_config_dir, shared_cache_dir, shared_config_dir
from zettai_core.settings_store import SettingsStore
from zettai_media import comic_edit
from zettai_media.comic_pages_layer import open_page_grid
from zettai_media.comic_viewer import ComicViewerLayer
from zettai_media.comics import CbzSource, ReadingProgress
from zettai_media.covers import CoverCache
from zettai_media.filekinds import kind_of
from zettai_media.folders import LibraryFolders
from zettai_media.folders_layer import folders_layer
from zettai_media.pick import PickRequest
from zettai_media.pick_layer import PickWaitLayer
from zettai_media.progress import store_for
from zettai_media.thumbs import ThumbWorker, bucket_for
from zettai_ui import skins
from zettai_ui.actionmenu import actions_menu, place_in_groups
from zettai_ui.display import detect_ppi
from zettai_ui.framerate import frame_rate
from zettai_ui.input import held_modifiers
from zettai_ui.dialogs import choice_layer
from zettai_ui.layers import MenuItem, MenuLayer
from zettai_ui.layerstack import LayerStack
from zettai_ui.painter import Painter
from zettai_ui.shell import AppShell
from zettai_ui.trackball_input import TrackballInput, trackball_test_layer
from zettai_ui.views import FooterView

from .actions import ACTIONS, CONTEXTS, MENU_GROUPS
from .catalogue import SORTS, Catalogue, Gate, SeriesEntry
from .jobs import LibraryJobs
from .screen import VIEW_NAMES, draw_shelf
from .sheet import ComicSheetLayer, SheetActions, reveal_in_explorer
from .state import ShelfState

APP_NAME = "zettai-comics"
SIZES = ("small", "medium", "large")
SORT_NAMES = {"series": N_("Series, then number"), "title": N_("Title"), "added": N_("Recently added"), "read": N_("Recently read")}
FILTER_NAMES = {"all": N_("All"), "unread": N_("Unread"), "reading": N_("Reading"), "finished": N_("Finished")}


class App(AppShell):
    def __init__(self, screen: pygame.Surface, *, cfg_dir: Path | None = None, shared_dir: Path | None = None,
                 data_dir: Path | None = None, cache_dir: Path | None = None, home: Path | None = None,
                 ppi: float | None = None, use_default_keys: bool = False, gate: Gate | None = None, scan: bool = True):
        self.screen = screen
        self.cfg_dir = cfg_dir or app_config_dir(APP_NAME)
        self.shared_dir = shared_dir or shared_config_dir()
        self.ppi = ppi if ppi else detect_ppi()
        self.appearance: Appearance = load_appearance(self.shared_dir / "appearance.json")
        use_language("", self.appearance.language)
        self.keymap_path = self.cfg_dir / "keymap.json"
        self.use_default_keys = use_default_keys
        self.keymap = Keymap(ACTIONS, CONTEXTS) if use_default_keys else load_keymap(ACTIONS, CONTEXTS, self.keymap_path)
        self.settings_store = SettingsStore(self.shared_dir / "settings.json")
        use_language(self.settings_store.get("general.language"), self.appearance.language)
        self.settings_store.subscribe(self._on_setting)
        self.ball = TrackballInput(self.settings_store)
        self.layers = LayerStack()
        self.running, self.dirty = True, True
        self._toast, self._toast_until = "", 0.0
        # the library
        self.store = store_for(data_dir, self.shared_dir)
        self.catalogue = Catalogue(self.store, gate)
        self.folders = LibraryFolders(self.store.index, "comics", home)
        self.state = ShelfState()
        self.covers = ThumbWorker(CoverCache((cache_dir or shared_cache_dir()) / "covers"))
        self._surfaces: dict[str, pygame.Surface] = {}
        self._wanted: list[str] = []
        self.jobs = LibraryJobs(self.store.index.path, self.folders.usable, lambda: self._wanted, enabled=scan)
        for problem in (*self.appearance.problems, *self.keymap.problems, *self.settings_store.problems, *skins.CUSTOM_PROBLEMS):
            self.toast(problem)
        self._data_dir = data_dir
        self._popen = subprocess.Popen                       # how the explorer is started (a test replaces it)
        self._apply_appearance()
        self.refresh()
        self.rescan()
        self._purge_old_copies()

    # --- plumbing
    def _on_setting(self, key: str) -> None:
        if key == "general.language":
            use_language(self.settings_store.get(key), self.appearance.language)
        self.dirty = True

    @property
    def context(self) -> str:
        return self.layers.context("shelf")

    def push(self, layer) -> None:
        self.layers.append(layer)
        self.dirty = True

    def _settings_action(self, action: str) -> None:
        if action == "trackball.test":
            self.layers.append(trackball_test_layer(self.ball))

    # --- the library
    def refresh(self) -> None:
        """Read the shelf again from the catalogue (the focus stays on the same comic)."""
        s, cat = self.state, self.catalogue
        if s.series:
            entries = cat.issues(s.series, s.filter)
        elif s.view == "series":
            entries = cat.series(s.filter)
        elif s.view == "recent":
            entries = cat.recent(s.filter)
        else:
            entries = cat.entries(s.filter, self._sort())
        s.set_data(entries, cat.continuing() if s.view == "library" and not s.series else [])
        self.dirty = True

    def rescan(self) -> None:
        """Start looking for comics in the chosen folders, and reading what the archives say about themselves."""
        self.jobs.start()

    def _poll_background(self) -> None:
        if self.jobs.poll():
            self.refresh()

    def _purge_old_copies(self) -> None:
        """The copies kept before pages were removed age out, as the setting says."""
        comic_edit.purge_backups(comic_edit.backup_folder(self._data_dir), self.settings_store.get("comics_library.backup_keep"))

    # --- reading
    def open_path(self, path: str) -> None:
        """`comics FILE`: read this comic at once, wherever it is; closing the reader ends the app (the shelf stays for `comics`)."""
        if not os.path.isfile(path) or kind_of(os.path.basename(path)) != "comic":
            self.toast(tr("This is not a comic"))
            return
        self.open_comic(path)
        if self.layers:
            self.layers[-1].after_close = lambda: setattr(self, "running", False)

    def open_comic(self, path: str, grid: bool = False) -> None:
        """The one way a comic is opened: the gate is asked first. `grid`: open on the grid of all its pages."""
        if not self.catalogue.can_open(path):
            self.toast(tr("This comic is not available"))
            return
        book = CbzSource(Path(path))
        if not book.count:
            self.toast(tr("This comic cannot be read"))
            return
        book.default_mode = self.settings_store.get("comics.zoom")
        reader = ComicViewerLayer(book, self.settings_store.get, ReadingProgress(self.store), self.settings_store.set,
                                  lambda viewer: open_page_grid(viewer, self.settings_store.get, self.settings_store.set, self, self.toast,
                                                                self._data_dir))
        reader.after_close = self._reader_closed
        self.push(reader)
        if grid:
            reader.on_pages(reader)

    def _reader_closed(self) -> None:
        self.store.flush()
        self.refresh()

    # --- actions
    def run_action(self, action: str) -> None:
        self.dirty = True
        if self.run_shell_action(action):
            return
        if self.layers:
            self.layers.dispatch(action)
            return
        if action == "nav.cancel":
            self._back()
        elif action.startswith("nav."):
            if self.state.move(action, self._page_rows()):
                self.refresh()
        elif action == "shelf.open":
            self._open_current()
        elif action == "shelf.read_now":
            if self.state.zone != "rail" and self.state.current is not None and not isinstance(self.state.current, SeriesEntry):
                self.open_comic(self.state.current.path)
        elif action == "shelf.view_next":
            self.state.step_view(1)
            self.refresh()
            self.toast(tr_var(VIEW_NAMES[self.state.view]))
        elif action == "shelf.sort":
            self._ask_sort()
        elif action == "shelf.mark":
            self._mark()
        elif action in ("shelf.filter_next", "shelf.filter_prev"):
            name = self.state.step_filter(1 if action == "shelf.filter_next" else -1)
            self.refresh()
            self.toast(tr_var(FILTER_NAMES[name]))
        elif action in ("shelf.bigger", "shelf.smaller"):
            i = SIZES.index(self._size()) + (1 if action == "shelf.bigger" else -1)
            self.settings_store.set("comics_library.cover_size", SIZES[min(max(i, 0), len(SIZES) - 1)])
        elif action == "shelf.folders":
            self._choose_folders()
        elif action == "shelf.rescan":
            self.rescan()
            self.toast(tr("Looking for new comics…"))

    def _sort(self) -> str:
        value = self.settings_store.get("comics_library.sort")
        return value if value in SORTS else "series"

    def _ask_sort(self) -> None:
        names = [tr_var(SORT_NAMES[s]) for s in SORTS]

        def chosen(i: int) -> None:
            self.settings_store.set("comics_library.sort", SORTS[i])
            self.state.show_view("library")
            self.refresh()

        self.push(choice_layer(tr("Order of the shelf"), [tr("The Library view is ordered by…")], names, chosen,
                               cancel_index=None, default=SORTS.index(self._sort())))

    def _open_current(self) -> None:
        s = self.state
        if s.zone == "rail":
            s.move("nav.right")
            return
        e = s.current
        if isinstance(e, SeriesEntry):
            s.open_series(e.name)
            self.refresh()
        elif e is not None:
            if s.zone == "continue" or not self.settings_store.get("comics_library.sheet"):
                self.open_comic(e.path)                   # the continue row resumes at once
            else:
                self._open_sheet(e)

    def _open_sheet(self, entry) -> None:
        def read(path: str, fresh: bool) -> None:
            if fresh:
                self.store.forget(path)
                self.store.flush()
            self.open_comic(path)

        def mark(path: str, finished: bool) -> None:
            self.catalogue.mark(path, finished)
            self.refresh()
            self.toast(tr("Marked as read") if finished else tr("Marked as unread"))

        self.push(ComicSheetLayer(entry, SheetActions(read, mark, lambda path: self.open_comic(path, grid=True), self._reveal),
                                  self.covers.cache))

    def _reveal(self, path: str) -> None:
        problem = reveal_in_explorer(path, self._popen)
        if problem:
            self.toast(tr("Could not open the explorer: {reason}", reason=problem))

    def _back(self) -> None:
        """Esc on the shelf: out of a series page; nothing else (the shelf is the home of the app)."""
        if not self.state.series:
            return
        name = self.state.leave_series()
        self.refresh()
        for i, e in enumerate(self.state.entries):
            if getattr(e, "heading", "") == name:
                self.state.cursor = i
                break

    def _size(self) -> str:
        value = self.settings_store.get("comics_library.cover_size")
        return value if value in SIZES else "medium"

    def _page_rows(self) -> int:
        return max(1, getattr(self, "_rows_on_screen", 3) - 1)

    def _mark(self) -> None:
        e = self.state.current
        if e is None:
            return
        finished = e.status != "finished"
        for issue in (self.catalogue.issues(e.name) if isinstance(e, SeriesEntry) else [e]):
            self.catalogue.mark(issue.path, finished)
        self.store.flush()
        self.refresh()
        self.toast(tr("Marked as read") if finished else tr("Marked as unread"))

    def _choose_folders(self) -> None:
        def closed() -> None:
            if self.folders.changed:
                self.folders.changed = False
                self.rescan()

        def add(done) -> None:
            home = str(self.folders.home)
            self.push(PickWaitLayer.start(PickRequest(dirs=True, start=home if os.path.isdir(home) else "/"),
                                          lambda paths: [done(p) for p in paths]))

        self.push(folders_layer(self.folders, tr("Comics folders"), add, closed))

    # --- the actions menu
    def _toggle_actions_menu(self) -> None:
        if isinstance(self.layers.top, MenuLayer):
            self.layers.pop()
            return
        sections = [(tr_var(title), ids) for _, title, ids in place_in_groups(MENU_GROUPS, [a.id for a in ACTIONS if a.context == "shelf"])]
        extras = [MenuItem(tr("Settings…"), run=lambda: self.run_action("app.settings")),
                  MenuItem(tr("Appearance…"), run=lambda: self.run_action("app.look")),
                  MenuItem(tr("Customize shortcuts…"), run=lambda: self.run_action("app.keymap"))]
        self.layers.append(actions_menu(sections, self.keymap, self.run_action, self.push, extras))

    # --- drawing
    def _crumbs(self) -> tuple[str, ...]:
        s = self.state
        out = [tr_var(VIEW_NAMES[s.view])]
        if s.series:
            out.append(s.series)
        if s.filter != "all":
            out.append(tr_var(FILTER_NAMES[s.filter]))
        return tuple(out)

    def _cover(self, path: str) -> pygame.Surface | None:
        thumb = self.covers.get(path)
        if thumb is None or thumb.error or not thumb.rgb:
            return None
        s = self._surfaces.get(path)
        if s is None or s.get_size() != thumb.size:
            if len(self._surfaces) > 600:
                self._surfaces.clear()
            s = self._surfaces[path] = pygame.image.frombuffer(thumb.rgb, thumb.size, "RGB").convert()
        return s

    def draw(self) -> None:
        self.current_toast()
        p = Painter(self.screen, self.skin, self.metrics)
        skin, m = self.skin, self.metrics
        lay = skin.layout(m, col_heads=False)
        skin.paint_background(p)
        bar_h = skin.viewer_bar_h(m)                         # a slim bar like the gallery's: the covers get the room
        n = len(self.state.entries)
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, m.width, bar_h), " · ".join((tr("Comics"), *self._crumbs())),
                              trn("{n} comic", "{n} comics", n))
        body = pygame.Rect(0, bar_h, m.width, max(1, m.height - bar_h - lay.footer_h))
        size = self._size()
        cell_w, cell_h = skin.shelf_cell(m, size)
        if self.state.entries or self.state.continuing:
            self._wanted = draw_shelf(p, body, self.state, size, self._cover)
            self._rows_on_screen = max(1, body.h // max(1, cell_h))
            self.covers.want(self._wanted, bucket_for(cell_w))
        elif self.jobs.busy:
            skin.paint_message(p, body, tr("Looking for comics…"), "")
        elif self.state.filter != "all":
            skin.paint_message(p, body, tr("Nothing here"), tr("Another filter shows the other comics"))
        else:
            skin.paint_message(p, body, tr("No comics yet"), tr("Choose the folders that hold them with the Actions menu"))
        keys = self.keymap.keys_for("app.help")
        status = tr("looking for comics…") if self.jobs.busy else ""
        skin.paint_footer(p, pygame.Rect(0, m.height - lay.footer_h, m.width, lay.footer_h),
                          FooterView(format_chord(keys[0]) if keys else "–", tr("shortcuts"), status, self.current_toast()))
        for layer in self.layers:
            layer.draw(p)
        skin.paint_foreground(p)
        self.dirty = False

    # --- loop
    def tick(self) -> None:
        """One turn of the loop (also driven by the tests)."""
        for ev in pygame.event.get():
            self.handle_event(ev)
        self.layers.reap()
        self._poll_background()
        self.on_ball(self.ball.poll(held_modifiers(), active=pygame.key.get_focused()))
        if self.covers.pending() or self.jobs.busy or self.layers.is_live():
            self.dirty = True
        if self._toast and time.monotonic() > self._toast_until:
            self.dirty = True
        if self.dirty:
            self.draw()
            pygame.display.flip()

    def run(self) -> None:
        clock = pygame.time.Clock()
        pygame.key.set_repeat(350, 45)
        self.ball.start()
        try:
            while self.running:
                self.tick()
                clock.tick(frame_rate(self.layers))
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        """Stop every thread and write what is pending (also what the tests call)."""
        self.jobs.stop()
        self.covers.stop()
        self.store.flush()
        self.ball.stop()
