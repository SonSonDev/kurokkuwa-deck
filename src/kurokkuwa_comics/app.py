"""The Comics application: window, loop and the routing chord → action → layer or screen (same shape as the other apps).

The shelf reads comics through the `Catalogue` only (see catalogue.py); the scan of the chosen folders and the reading of the
archives (page counts) run in background threads and the screen refreshes as they find things."""
from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

import pygame

from kurokkuwa_core.appearance import Appearance, load_appearance
from kurokkuwa_core.i18n import N_, tr, tr_var, trn, use_language
from kurokkuwa_core.keymap import Keymap, format_chord, load_keymap
from kurokkuwa_core.paths import app_config_dir, shared_cache_dir, shared_config_dir
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_core.worker import Worker
from kurokkuwa_media import comic_edit
from kurokkuwa_media.comic_pages_layer import open_page_grid
from kurokkuwa_media.comic_viewer import ComicViewerLayer
from kurokkuwa_media.comics import CbzSource, ReadingProgress
from kurokkuwa_media.covers import CoverCache
from kurokkuwa_media.filekinds import kind_of
from kurokkuwa_media.folders import LibraryFolders
from kurokkuwa_media.library import Library, LibraryTooNew
from kurokkuwa_media.progress import store_for
from kurokkuwa_media.scanner import ARCHIVE_EXTENSIONS
from kurokkuwa_media.thumbs import ThumbCache, ThumbWorker, bucket_for
from kurokkuwa_ui import skins
from kurokkuwa_ui.actionmenu import actions_menu, place_in_groups
from kurokkuwa_ui.display import detect_ppi
from kurokkuwa_ui.framerate import frame_rate
from kurokkuwa_ui.input import held_modifiers
from kurokkuwa_ui.layerstack import LayerStack
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.shell import AppShell
from kurokkuwa_ui.trackball_input import TrackballInput
from kurokkuwa_ui.views import FooterView

from .actions import ACTIONS, CONTEXTS, MENU_GROUPS
from .availability import available
from .catalogue import Catalogue, Gate
from kurokkuwa_media.vault_gate import VaultGate
from .vault_shelf import VaultShelf
from .collection_actions import CollectionActions
from .convert_actions import ConvertActions
from .jobs import LibraryJobs
from .screen import VIEW_NAMES, draw_shelf, filter_label
from .shelf_actions import FILTER_NAMES, ShelfActions
from .state import ShelfState
from .tag_actions import TagActions

APP_NAME = "kurokkuwa-comics"


class App(VaultShelf, ConvertActions, CollectionActions, TagActions, ShelfActions, AppShell):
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
        try:
            self.library = Library(self.shared_dir / "library.db")          # the explorer's favourites and tags: one vocabulary
        except (LibraryTooNew, OSError) as exc:                            # never lose someone's data to a version mismatch
            self.library = Library(":memory:")
            self.toast(tr("Favourites and tags are unavailable: {reason}", reason=str(exc)))
        if gate is None:
            gate = VaultGate(self.vault, self.library, lambda: bool(self.settings_store.get("vault.mark")))
        self.catalogue = Catalogue(self.store, gate, self.library)
        self.folders = LibraryFolders(self.store.index, "comics", home)
        self.state = ShelfState()
        self.covers = ThumbWorker(CoverCache((cache_dir or shared_cache_dir()) / "covers"))
        if isinstance(gate, VaultGate):
            self.init_vault_gate(gate, ThumbCache((cache_dir or shared_cache_dir()) / "thumbs"))
        self._surfaces: dict[str, pygame.Surface] = {}
        self._wanted: list[str] = []
        self.converter = Worker("comics-convert")              # converting an archive to a CBZ can take a while
        self.jobs = LibraryJobs(self.store.index.path, self.folders.usable, lambda: self._wanted, enabled=scan,
                                archives=lambda: bool(self.settings_store.get("comics_library.archives")))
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
        if key == "comics_library.archives":
            self.rescan()                                      # the archives come into the library, or leave it
        if key == "comics_library.tag_match":
            self.refresh()                                     # what the choice in the Tags view finds changes
        if key == "general.language":
            use_language(self.settings_store.get(key), self.appearance.language)
        self.dirty = True

    @property
    def context(self) -> str:
        return self.layers.context("shelf")

    def push(self, layer) -> None:
        self.layers.append(layer)
        self.dirty = True

    vault_id = APP_NAME
    settings_title = N_("Comics")
    settings_groups = ("comics_library", "comics")

    def settings_actions(self):
        return {**super().settings_actions(), "shelf.folders": self._choose_folders}

    # --- the library
    def refresh(self) -> None:
        """Read the shelf again from the catalogue (the focus stays on the same comic)."""
        s, cat = self.state, self.catalogue
        cat.gate.reload()
        if s.view == "tags":
            s.browser.selection.mode = self.settings_store.get("comics_library.tag_match")
            entries = cat.entries("all", self._sort())             # read once: for the counts and for the comics a choice finds
            s.browser.set_data(cat.tag_rows(entries), cat.colours(), cat.total(), [frozenset(t.lower() for t in e.tags) for e in entries])
            s.set_data([e for e in entries if s.browser.matches(e.tags)] if s.browser.results else [])
            self.dirty = True
            return
        if s.view == "continue":
            entries = cat.continuing(500)                      # started and not finished, the latest first (no filter applies)
        elif s.view == "collections":
            s.clist.set_data(cat.collection_rows())
            if s.collection is not None and all(c.id != s.collection for c in s.clist.items):
                s.close_collection()                          # it was deleted meanwhile
            if s.collection is None:
                s.set_data([])
                return
            entries = cat.collection_entries(s.collection, s.filter, s.tags)
        elif s.view == "recent":
            entries = cat.recent(s.filter, s.tags)
        elif s.view == "favourites":
            entries = cat.favourites(s.filter, s.tags)
        else:
            entries = cat.entries(s.filter, self._sort(), s.tags)
        s.set_data(entries)
        self.dirty = True

    def rescan(self) -> None:
        """Start looking for comics in the chosen folders, and reading what the archives say about themselves."""
        self.jobs.start()

    def on_focus_gained(self) -> None:
        if self.settings_store.get("comics_library.rescan_on_focus") and not self.jobs.busy:
            self.rescan()

    def _poll_background(self) -> None:
        moves = self.jobs.take_moves()
        if moves:                                              # files moved outside the explorer: their tags and lists follow
            self.library.moved(moves)
            self.catalogue.gate.moved(moves)
        if self.jobs.poll() or moves:
            self.refresh()

    def _purge_old_copies(self) -> None:
        """The copies kept before pages were removed age out, as the setting says."""
        comic_edit.purge_backups(comic_edit.backup_folder(self._data_dir), self.settings_store.get("comics_library.backup_keep"))

    # --- reading
    def open_path(self, path: str) -> None:
        """`comics FILE`: read this comic at once, wherever it is; closing the reader ends the app (the shelf stays for `comics`)."""
        if not os.path.isfile(path) or (kind_of(os.path.basename(path)) != "comic" and not path.lower().endswith(ARCHIVE_EXTENSIONS)):
            self.toast(tr("This is not a comic"))
            return
        if not self.catalogue.can_open(path) and self.ask_to_open(path):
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
        self._reading = path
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
        self.run_shelf_action(action)

    # --- the actions menu
    def _toggle_actions_menu(self) -> None:
        now = [a.id for a in ACTIONS if a.context == "shelf" and a.id not in self.vault_hidden_actions()
               and available(self.state, a.id, self.catalogue.has_tags)]
        sections = [(tr_var(title), ids) for _, title, ids in place_in_groups(MENU_GROUPS, now)]      # only what means something now
        extras = self.menu_tail()
        self.layers.append(actions_menu(sections, self.keymap, self.run_action, self.push, extras))

    # --- drawing
    def _file_name(self) -> str:
        """The whole file name of the comic under the focus (the title on its cover is cleaned): it helps to place the tags."""
        e = self.state.current if self.state.zone != "rail" else None
        return os.path.basename(e.path) if e is not None else ""

    def _crumbs(self) -> tuple[str, ...]:
        s = self.state
        out = [tr_var(VIEW_NAMES[s.view])]
        if s.view == "tags" and s.browser.results:
            out += s.browser.labels()
        if s.view == "collections" and s.collection is not None:
            out.append(s.collection_name)
        if s.filter != "all":
            out.append(tr_var(FILTER_NAMES[s.filter]))
        out += [filter_label(t) for t in s.tags]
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
        count = trn("{n} comic", "{n} comics", n)
        if self.state.view == "tags" and self.state.is_list:
            count = trn("{n} tag", "{n} tags", sum(g.values for g in self.state.browser.groups))
        elif self.state.is_list:
            count = trn("{n} collection", "{n} collections", len(self.state.clist.items))
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, m.width, bar_h), " · ".join((tr("Comics"), *self._crumbs())), count)
        body = pygame.Rect(0, bar_h, m.width, max(1, m.height - bar_h - lay.footer_h))
        size = self._size()
        cell_w, cell_h = skin.shelf_cell(m, size)
        self._wanted = draw_shelf(p, body, self.state, size, self._cover, self.jobs.busy)     # (the menu is always there: it also shows an empty view)
        self._rows_on_screen = max(1, body.h // max(1, cell_h))
        self.covers.want(self._wanted, bucket_for(cell_w))
        keys = self.keymap.keys_for("app.help")
        status = tr("looking for comics…") if self.jobs.busy else self._file_name()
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
        self.watch_vault()
        self.layers.reap()
        self._poll_background()
        if self.converter.poll():
            self.dirty = True
        self.on_ball(self.ball.poll(held_modifiers(), active=pygame.key.get_focused()))
        if self.covers.pending() or self.jobs.busy or self.layers.is_live():
            self.dirty = True
        if self._toast and time.monotonic() > self._toast_until:
            self.dirty = True
        if self.dirty:
            self.render()
            pygame.display.flip()

    def focus_menu(self) -> None:
        """What the owner sees first: the menu, on « Continue reading » if something is in progress, else on the library."""
        self.state.show_view("continue" if self.catalogue.continuing(1) else "library")
        self.refresh()
        self.state.focus_menu()

    def run(self) -> None:
        self.focus_menu()
        clock = pygame.time.Clock()
        pygame.key.set_repeat(350, 45)
        self.ball.start()
        self.guard_vault()
        try:
            while self.running:
                self.tick()
                clock.tick(frame_rate(self.layers))
        finally:
            self.leave_vault()
            self.shutdown()

    def shutdown(self) -> None:
        """Stop every thread and write what is pending (also what the tests call)."""
        self.jobs.stop()
        self.converter.stop()
        self.covers.stop()
        self.store.flush()
        self.library.close()
        self.ball.stop()
