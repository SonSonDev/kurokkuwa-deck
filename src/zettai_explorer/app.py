"""The application: window, event loop, and the routing chord → action → layer or screen.

No screen reads keys and none draws pixels: a key press becomes a chord, the Keymap says which action the active
context maps it to, and the action goes to the open layer or to the browser. Drawing goes through the current skin.
"""
from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pygame

from zettai_core.appearance import Appearance, load_appearance
from zettai_core.i18n import tr, tr_var, trn, use_language
from zettai_core.keymap import Keymap, format_chord, load_keymap
from zettai_core.keymap_editor import KeymapEditor
from zettai_core.formatting import format_date, format_size
from zettai_core.paths import app_config_dir, migrate_config, shared_cache_dir, shared_config_dir, shared_data_dir
from zettai_ui.display import detect_ppi, hide_pointer
from zettai_core.settings_store import SettingsStore
from zettai_ui.input import chord_from_event, held_modifiers, wheel_chord
from zettai_ui.layers import CLOSE, HelpLayer, KeymapLayer, MenuItem, MenuLayer
from zettai_ui.settings_layer import SettingsLayer
from zettai_ui.trackball_input import TrackballInput, route_ball_steps, trackball_test_layer
from zettai_ui.metrics import Viewport, make_metrics
from zettai_ui.painter import Painter
from zettai_ui.views import PreviewView
from zettai_ui.skin import make_skin, next_variant, skin_class, skin_keys
from zettai_ui import skins

from .action_groups import group_title, grouped
from .actions import ACTIONS, CONTEXTS
from . import operations
from .browser import HANDLED_ACTIONS, BrowserState, OpenFile
from .picking import Picker
from .search import ScanSource, kind_predicate
from .browser_screen import SORT_NAMES
from .explorer_view import ParentColumn, PaneGeometry, compute_panes, draw_explorer
from . import archive_actions, navigation, organisation
from .library import Library, LibraryTooNew
from .archive_actions import ArchiveController
from zettai_media.folders import LibraryFolders
from zettai_media.folders_layer import folders_layer
from zettai_media.gallery_layer import GalleryLayer, GalleryServices
from zettai_media.pick_layer import PickWaitLayer
from zettai_media.pick import PickRequest
from zettai_media.progress import ProgressStore, close_stores, store_for
from .image_editor import EditorServices
from .video_editor import VideoServices
from .navigation import NavController
from .navigation import complete_path
from zettai_media.thumbs import ThumbCache, ThumbWorker
from .organisation import OrganisationController, tag_note
from .preview import PreviewLimits, PreviewManager
from zettai_media.filekinds import kind_of
from .listing import Entry, SortKey, SortSpec
from .trash import Trash
from .settings import load_settings

APP_NAME = "zettai-explorer"
TOAST_SECONDS = 3.5
SCALE_STEP = 0.1


class App:
    def __init__(self, screen: pygame.Surface, *, start_dir: str, cfg_dir: Path | None = None,
                 shared_dir: Path | None = None, ppi: float | None = None, use_default_keys: bool = False,
                 trash: Trash | None = None, cache_dir: Path | None = None, data_dir: Path | None = None,
                 pick: PickRequest | None = None, pick_result: Path | None = None):
        self.screen = screen
        if cfg_dir is None:
            migrate_config("zettai-explorer-pi", APP_NAME)  # the app used to carry the name of the repository
        self.cfg_dir = cfg_dir or app_config_dir(APP_NAME)
        self.shared_dir = shared_dir or shared_config_dir()
        self.cache_dir = cache_dir or (shared_dir / "cache" if shared_dir else shared_cache_dir())
        self.picker = Picker(pick, pick_result or Path(shared_dir or ".") / "pick-result.json", start_dir) if pick else None   # asked to choose media
        self.library_home = os.path.expanduser("~")           # where the default media folders are (a test may move it)
        self._popen = subprocess.Popen                       # how the folder picker is started (a test replaces it)
        self.data_dir = data_dir or (shared_dir / "data" if shared_dir else shared_data_dir())   # the media index (places of books and films)
        self.ppi = ppi if ppi else detect_ppi()
        self.appearance: Appearance = load_appearance(self.shared_dir / "appearance.json")
        use_language("", self.appearance.language)       # until the settings are read
        self.keymap_path = self.cfg_dir / "keymap.json"
        self.use_default_keys = use_default_keys
        self.keymap = Keymap(ACTIONS, CONTEXTS) if use_default_keys else load_keymap(ACTIONS, CONTEXTS, self.keymap_path)
        self.settings_store = SettingsStore(self.shared_dir / "settings.json")
        use_language(self.settings_store.get("general.language"), self.appearance.language)
        self._import_view_settings()
        self._syncing = False   # True while a browser's own change is written to the settings (see `_sync_browser_settings`)
        self.settings_store.subscribe(self._on_setting)
        self.ball = TrackballInput(self.settings_store)  # the device is opened by run(), never by tests
        get = self.settings_store.get
        make = lambda: BrowserState(start_dir, view=get("explorer.view"), show_hidden=get("explorer.show_hidden"),
                                    sort=self._sort_setting())
        self.browsers = [make(), make()]   # the second one is only shown in the "two lists" layout
        self.active = 0
        self.parent_column = ParentColumn()
        self.preview = PreviewManager(self._preview_limits)
        self._pv_target: tuple[str, float] | None = None   # (path under the cursor, when it got there)
        self._drew_loading_preview = False                 # the last frame showed "loading": one more is needed when it arrives
        self.layers: list = []
        self.trash = trash or Trash()
        try:
            self.library = Library(self.shared_dir / "library.db")
        except (LibraryTooNew, OSError) as exc:          # never lose someone's data to a version mismatch: work without it
            self.library = Library(":memory:")
            self.toast(tr("Favourites and tags are unavailable: {reason}", reason=str(exc)))
        self.files = operations.FileController(lambda: self.browser, self._other_browser, lambda: self.browsers,
                                               self.settings_store, self.trash, self, self.toast, library=self.library)
        self.org = OrganisationController(lambda: self.browser, self.library, self.settings_store, self, self.toast, self.files,
                                          lambda: self.shared_dir / "library-export.json")
        self.nav = NavController(lambda: self.browser, self, self.toast, lambda: self.browser.show_hidden,
                                 self.trash, self.settings_store, lambda: [b.reload() for b in self.browsers])
        self._thumb_cache: ThumbCache | None = None
        self._thumb_worker: ThumbWorker | None = None
        self.nav.gallery_services = self._gallery_services
        self.nav.progress_store = self.progress_store
        self.nav.editor_services = self._editor_services
        self.nav.video_services = self._video_services
        self.arch = ArchiveController(lambda: self.browser, self.files, self.settings_store, self, self.toast, self.cache_dir,
                                      lambda: [b.reload() for b in self.browsers])
        self.nav.archives = self.arch
        self.arch.open_after = lambda entry, entries: self.nav.open_file(OpenFile(entry), entries)
        self.nav.run_other = lambda action: self.org.handle(action)
        self.nav.excluder = self.library.excluder
        self.nav.tag_results = lambda tag: self.org.show_paths(tr("Tag “{name}”", name=tag), self.library.paths_with(tag))
        self.running = True
        self.dirty = True
        self._toast, self._toast_until = "", 0.0
        self.background = None               # a PlayerLayer kept playing after its screen closed (music while browsing)
        self._bg_label = ""
        for problem in (*self.appearance.problems, *self.keymap.problems, *self.settings_store.problems,
                        *skins.CUSTOM_PROBLEMS):
            self.toast(problem)
        self._apply_appearance()

    # --- appearance
    def _apply_appearance(self) -> None:
        a = self.appearance
        self.skin = make_skin(a.skin, a.variant)
        w, h = self.screen.get_size()
        self.metrics = make_metrics(w, h, self.ppi, a.ui_scale)
        self.dirty = True

    def _save_appearance(self) -> None:
        try:
            self.appearance.save(self.shared_dir / "appearance.json")
        except OSError as exc:
            self.toast(tr("Could not save the appearance: {error}", error=exc))

    def _set_look(self, skin_key: str, variant: str) -> None:
        self.appearance.skin, self.appearance.variant = skin_key, variant
        self._apply_appearance()
        self._save_appearance()
        self.toast(f"{self.skin.label} · {self.skin.variant_title()}")

    # --- helpers
    def toast(self, text: str) -> None:
        self._toast, self._toast_until, self.dirty = text, time.monotonic() + TOAST_SECONDS, True

    def _sort_setting(self) -> SortSpec:
        get = self.settings_store.get
        return SortSpec(SortKey(get("explorer.sort_key")), get("explorer.sort_reverse"), get("explorer.dirs_first"))

    def _import_view_settings(self) -> None:
        """The folder view used to live in the explorer's own `settings.json`: take it over once, keep the old file aside."""
        old = self.cfg_dir / "settings.json"
        if not old.exists():
            return
        legacy = load_settings(old)
        if legacy.problems:          # unreadable: leave it alone rather than lose it
            return
        store = self.settings_store
        for key, value in (("view", legacy.view), ("show_hidden", legacy.show_hidden), ("sort_key", legacy.sort_key),
                           ("sort_reverse", legacy.sort_reverse), ("dirs_first", legacy.dirs_first)):
            if store.is_default("explorer." + key):
                store.set("explorer." + key, value)
        try:
            old.rename(old.with_name("settings.json.migrated"))
        except OSError:
            pass

    def _on_setting(self, key: str) -> None:
        if key == "general.language":
            use_language(self.settings_store.get(key), self.appearance.language)
            self.dirty = True
        elif key.startswith("explorer.") and not self._syncing:   # changed in the Settings screen: every list follows
            get = self.settings_store.get
            sort = self._sort_setting()
            for b in self.browsers:
                b.view = get("explorer.view")
                if b.show_hidden != get("explorer.show_hidden"):
                    b.show_hidden = get("explorer.show_hidden")
                    b.reload()
                if b.sort != sort:
                    b.set_sort(key=sort.key, reverse=sort.reverse, dirs_first=sort.dirs_first)
            self.dirty = True

    def _sync_browser_settings(self) -> None:
        """What the user changed in the explorer itself (V, Ctrl+H, the sort) is remembered in the settings."""
        b, store = self.browser, self.settings_store
        wanted = {"view": b.view, "show_hidden": b.show_hidden, "sort_key": b.sort.key.value,
                  "sort_reverse": b.sort.reverse, "dirs_first": b.sort.dirs_first}
        self._syncing = True
        try:
            for name, value in wanted.items():
                if store.get("explorer." + name) != value:
                    store.set("explorer." + name, value)
        finally:
            self._syncing = False

    def _save_keymap(self, km: Keymap) -> None:
        if not self.use_default_keys:
            km.save(self.keymap_path)

    @property
    def context(self) -> str:
        return self.layers[-1].context if self.layers else "browser"

    # --- thumbnails and the picture wall
    def thumbs_cache(self) -> ThumbCache:
        limit = self.settings_store.get("gallery.cache_size") * 1024 * 1024
        if self._thumb_cache is None:
            self._thumb_cache = ThumbCache(self.cache_dir / "thumbs", limit)
        self._thumb_cache.max_bytes = limit
        return self._thumb_cache

    def thumb_worker(self) -> ThumbWorker:
        if self._thumb_worker is None:
            self._thumb_worker = ThumbWorker(self.thumbs_cache())
        return self._thumb_worker

    def _editor_services(self) -> EditorServices:
        def saved(path) -> None:
            for b in self.browsers:
                b.reload()
            if self.browser.site is None and self.browser.results is None and Path(self.browser.path) == path.parent:
                self.browser.focus_name(path.name)

        return EditorServices(self.toast, self, self.files.run_job, saved)

    def _video_services(self) -> VideoServices:
        def saved(path) -> None:
            for b in self.browsers:
                b.reload()
            if self.browser.site is None and self.browser.results is None and Path(self.browser.path) == path.parent:
                self.browser.focus_name(path.name)

        return VideoServices(self.toast, self.files.run_job, saved, self.settings_store.get)

    def progress_store(self) -> ProgressStore:
        """Where books and films remember their place (opened when first needed)."""
        return store_for(self.data_dir, self.shared_dir)

    def _gallery_services(self) -> GalleryServices:
        return GalleryServices(self.settings_store.get, self.settings_store.set, self.toast, self, self.thumb_worker(),
                               self.library.is_favourite, self.org.favourite, self.org.tag_dialog, self.files.transfer_to,
                               lambda text: complete_path(text, self.browser.path, self.browser.show_hidden))

    # --- panes
    @property
    def browser(self) -> BrowserState:
        return self.browsers[self.active]

    def _layout(self) -> str:
        return self.settings_store.get("explorer.layout")

    def _other_browser(self) -> BrowserState | None:
        return self.browsers[1 - self.active] if self._is_dual() else None

    def _is_dual(self) -> bool:
        return any(g.spec.kind == "list2" for g in self.geometry())

    def geometry(self) -> list[PaneGeometry]:
        return compute_panes(self.skin, self.metrics, self._layout(), self.settings_store.get("explorer.proportions"), self.browsers)

    def viewport(self) -> Viewport:
        """Rows and columns of the pane the active browser is shown in."""
        geoms = self.geometry()
        for g in geoms:
            if g.vp is not None and g.browser == self.active:
                return g.vp
        return next(g.vp for g in geoms if g.vp is not None)

    def _preview_limits(self) -> PreviewLimits:
        store = self.settings_store
        return PreviewLimits(images=store.get("explorer.preview_images"),
                             max_image_bytes=store.get("explorer.preview_max_image") * 1024 * 1024)

    def _has_preview(self, geoms: list[PaneGeometry]) -> bool:
        return any(g.spec.kind == "preview" for g in geoms)

    def _preview_view(self, geoms: list[PaneGeometry]) -> PreviewView:
        """The preview of the item under the cursor: requested after a short pause, shown when the worker has it."""
        self._drew_loading_preview = False
        if not self._has_preview(geoms):
            return PreviewView("empty")
        cur = self.browser.current
        if cur is None:
            self._pv_target = None
            return PreviewView("empty")
        if self.browser.site is not None:                  # inside an archive: the facts we have, nothing is unpacked for a preview
            info = ((tr("Size"), format_size(cur.size)),) if not cur.is_dir else ()
            return PreviewView("info", cur.name, format_date(cur.mtime) if cur.mtime else "", info, (), None, tr("Inside an archive: Enter opens it, Ctrl+E extracts"))
        now = time.monotonic()
        if self._pv_target is None or self._pv_target[0] != cur.path:
            self._pv_target = (cur.path, now)
        if now - self._pv_target[1] >= self.settings_store.get("explorer.preview_delay") / 1000:
            self.preview.request(cur.path)
        data = self.preview.get(cur.path)
        self._drew_loading_preview = data is None
        if data is None:
            return PreviewView("loading", cur.name)
        if data.image and getattr(data, "surface", None) is None:
            w, h, raw = data.image
            data.surface = pygame.image.frombuffer(raw, (w, h), "RGBA")
        info = tuple(data.info)
        if self.settings_store.get("organisation.tags_show") != "never":
            note = tag_note(self.library.tags_of(cur.path), self.library.is_favourite(cur.path))
            if note:
                info = ((tr("Tags"), note),) + info
        return PreviewView(data.kind, data.title, data.subtitle, info, tuple(data.text), getattr(data, "surface", None), data.note)

    def _notes(self, paths: list[str]) -> dict[str, str]:
        """Tags and favourite star to show beside the visible rows (a single query for all of them)."""
        if self.settings_store.get("organisation.tags_show") != "everywhere" or not paths:
            return {}
        tags = self.library.tags_for(paths)
        favs = set(self.library.favourites()) if len(paths) < 5000 else set()
        return {p: tag_note(tags.get(p, []), p in favs) for p in paths if p in tags or p in favs}

    def _preview_busy(self) -> bool:
        """True while a preview is being waited for or computed: the screen keeps redrawing to show it when it arrives."""
        cur = self.browser.current
        waiting = cur is not None and self.preview.get(cur.path) is None and self._pv_target is not None
        return waiting or self._drew_loading_preview      # the preview may have arrived since the "loading" frame was drawn

    # --- events
    def handle_event(self, ev: pygame.event.Event) -> None:
        if ev.type == pygame.QUIT:
            self.running = False
        elif ev.type in (pygame.VIDEORESIZE, pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED):
            self._apply_appearance()
        elif ev.type == pygame.TEXTINPUT:
            self.on_text(ev.text)
        elif ev.type == pygame.MOUSEWHEEL:  # a wheel, or the trackball's firmware scroll mode (Fn + ball)
            chord = wheel_chord(ev)
            if chord:
                self.on_chord(chord)
        elif ev.type == pygame.KEYDOWN:
            self.ball.note_key()
            chord = chord_from_event(ev)
            if chord:
                self.on_chord(chord)

    def on_chord(self, chord: str) -> None:
        self.dirty = True
        top = self.layers[-1] if self.layers else None
        if top is not None and top.wants_raw_keys:
            top.raw_chord(chord)
            self._reap_layers()
            return
        action = self.keymap.resolve(self.context, chord)
        if action:
            self.run_action(action)

    def on_text(self, text: str) -> None:
        """Typed characters (Pygame TEXTINPUT) go to the layer that edits text, if any."""
        top = self.layers[-1] if self.layers else None
        if top is not None and getattr(top, "accepts_text", False):
            top.type_text(text)
            self.dirty = True

    def _reap_layers(self) -> None:
        """Remove layers that closed themselves (a dialog confirmed or cancelled by a raw key) and run their follow-up."""
        for layer in [l for l in self.layers if getattr(l, "closed", False)]:
            self.layers.remove(layer)
            self.dirty = True
            self._adopt_background(layer)
            if getattr(layer, "after_close", None):
                layer.after_close()

    @property
    def exit_code(self) -> int:
        """0 when the app was asked to choose and chose; 1 when it was closed without choosing (0 for a normal run)."""
        return self.picker.exit_code if self.picker else 0

    def run_action(self, action: str) -> None:
        self.dirty = True
        top = self.layers[-1] if self.layers else None
        if action == "pick.confirm" and self.picker is None:
            return                                           # only meaningful when another app asked the explorer to choose
        if self.picker is not None and top is None and self.picker.intercept(action, self.browser, self.toast):
            if self.picker.outcome is not None:
                self.running = False
            return
        if action == "app.quit":
            self.running = False
        elif action == "app.help":
            if isinstance(top, HelpLayer):
                self.layers.pop()
            else:
                self.layers.append(HelpLayer(self.keymap, self.context))
        elif action == "app.menu":
            own = getattr(top, "own_menu", None)             # a layer may have its own use for the menu button
            own() if own else self._toggle_actions_menu()
        elif action == "app.look":
            if not (isinstance(top, MenuLayer) and top.key == "look"):
                self.layers.append(self._look_menu())
        elif action == "app.settings":
            if isinstance(top, SettingsLayer):
                self.layers.pop()
            else:
                self.layers.append(SettingsLayer(self.settings_store, self._settings_action))
        elif action == "app.keymap":
            if not isinstance(top, KeymapLayer):
                self.layers.append(KeymapLayer(KeymapEditor(self.keymap, self._save_keymap)))
        elif action == "app.theme":
            self._set_look(self.skin.key, next_variant(self.skin))
        elif action in ("app.scale_up", "app.scale_down"):
            step = SCALE_STEP if action == "app.scale_up" else -SCALE_STEP
            self.appearance.ui_scale = round(min(2.0, max(0.6, self.appearance.ui_scale + step)), 2)
            self._apply_appearance()
            self._save_appearance()
            self.toast(tr("Interface size: {percent} %", percent=round(self.appearance.ui_scale * 100)))
        elif action.startswith("media."):
            self._media_action(action)
        elif top is not None:
            if top.handle(action) == CLOSE or getattr(top, "closed", False):
                self.layers.remove(top)
                self._adopt_background(top)
                if getattr(top, "after_close", None):
                    top.after_close()
                self._reap_layers()                  # a dialog may have closed the layer below it (the editor after "Discard")
        elif action == "browser.sort":
            self.layers.append(self._sort_menu())
        elif action == "browser.layout":
            self._next_layout()
        elif action == "pane.switch":
            if self._is_dual():
                self.active = 1 - self.active
            else:
                self.toast(tr("Show two lists to use this (Settings → Explorer → Layout)"))
        elif self.files.handle(action) or self.nav.handle(action) or self.org.handle(action) or self.arch.handle(action):
            pass
        elif action in HANDLED_ACTIONS:
            effect = self.browser.handle(action, self.viewport())
            if isinstance(effect, OpenFile):
                self.nav.open_file(effect)
            self._sync_browser_settings()
            if self.browser.notice:
                self.toast(self.browser.notice)
                self.browser.notice = ""
        else:
            label = next((a.title for a in ACTIONS if a.id == action), action)
            self.toast(tr("{action}: not available yet", action=label))

    # --- music kept playing while browsing
    def _adopt_background(self, layer) -> None:
        if getattr(layer, "backgrounded", False):
            self._stop_background()
            layer.backgrounded = False
            self.background = layer
            self.toast(tr("Playing in the background"))

    def _stop_background(self) -> None:
        if self.background is not None:
            self.background.close()
            self.background = None
            self.dirty = True

    def _media_action(self, action: str) -> None:
        bg = self.background
        if bg is None or bg.engine is None:
            self.toast(tr("No music in the background"))
            return
        if action == "media.stop":
            self._stop_background()
            self.toast(tr("Background music stopped"))
        elif action == "media.toggle":
            bg.handle("player.toggle")
        elif action == "media.next":
            bg.handle("player.next")
        elif action == "media.prev":
            bg.handle("player.prev")

    def _tick_background(self) -> None:
        bg = self.background
        if bg is None:
            return
        if any(type(l).__name__ == "PlayerLayer" for l in self.layers):   # a player opened on top: it takes over the sound card
            self._stop_background()
            return
        bg.tick()
        label = bg.background_label()
        if label != self._bg_label:
            self._bg_label = label
            self.dirty = True

    def _settings_action(self, action: str) -> None:
        if action == "gallery.clear_cache":
            self.toast(trn("{n} thumbnail deleted", "{n} thumbnails deleted", self.thumbs_cache().clear()))
        elif action == "trackball.test":
            self.layers.append(trackball_test_layer(self.ball))

    # --- LayerHost (what the file controller needs to show dialogs)
    def push(self, layer) -> None:
        self.layers.append(layer)
        self.dirty = True

    def remove(self, layer) -> None:
        if layer in self.layers:
            self.layers.remove(layer)
            self.dirty = True

    def on_ball(self, steps) -> None:
        """Trackball steps become actions through the keymap (so they are remappable and depend on the context)."""
        if route_ball_steps(steps, self.keymap, self.context, self.layers[-1] if self.layers else None, self.run_action):
            self.dirty = True

    # --- layers
    def _available_actions(self) -> list[str]:
        """The browser actions the application can run, in the keymap's order (what the Tab menu offers)."""
        handled = (HANDLED_ACTIONS | operations.HANDLED | navigation.HANDLED | organisation.HANDLED | archive_actions.HANDLED
                   | {"browser.sort", "browser.layout", "pane.switch"})
        return [a.id for a in self.keymap.actions.values()
                if a.context == "browser" and (a.id in handled or a.id.startswith("media."))]

    def _toggle_actions_menu(self) -> None:
        if self.layers and isinstance(self.layers[-1], MenuLayer):
            self.layers.pop()
            return
        self.layers.append(self._actions_menu())

    def _actions_menu(self, cursor: int = 0) -> MenuLayer:
        """Sections first (a short list), then the actions of the chosen section; Esc in a section goes back to the sections."""
        items = []
        for i, (key, english, ids) in enumerate(grouped(self._available_actions())):
            title = group_title(key, english)
            items.append(MenuItem(title, "›", run=lambda k=i, t=title, ids=ids: self.layers.append(self._section_menu(k, t, ids))))
        items.append(MenuItem(tr("Settings…"), run=lambda: self.run_action("app.settings")))
        items.append(MenuItem(tr("Appearance…"), run=lambda: self.run_action("app.look")))
        items.append(MenuItem(tr("Customize shortcuts…"), run=lambda: self.run_action("app.keymap")))
        return MenuLayer(tr("Actions"), items, cursor=min(cursor, len(items) - 1), key="actions")

    def _section_menu(self, index: int, title: str, ids: list[str]) -> MenuLayer:
        items = []
        for action_id in ids:
            action = self.keymap.actions[action_id]
            keys = self.keymap.keys_for(action_id)
            items.append(MenuItem(action.title, format_chord(keys[0]) if keys else "", run=lambda a=action_id: self.run_action(a)))
        return MenuLayer(title, items, key="actions." + str(index), back=lambda: self.layers.append(self._actions_menu(index)))

    def _look_menu(self) -> MenuLayer:
        items, current = [], 0
        for key in skin_keys():
            cls = skin_class(key)
            for variant in cls.variants:
                on = key == self.skin.key and variant == self.skin.variant
                current = len(items) if on else current
                items.append(MenuItem(f"{cls.label} · {cls(variant).variant_title()}", checked=on, run=lambda k=key, v=variant: self._set_look(k, v)))
        return MenuLayer(tr("Appearance"), items, cursor=current, key="look")

    def _sort_menu(self) -> MenuLayer:
        b = self.browser
        items = [MenuItem(tr_var(SORT_NAMES[k.value]).capitalize(), checked=b.sort.key is k, run=lambda k=k: self._set_sort(key=k)) for k in SortKey]
        items.append(MenuItem(tr("Reverse order"), checked=b.sort.reverse, run=lambda: self._set_sort(reverse=not b.sort.reverse)))
        items.append(MenuItem(tr("Folders first"), checked=b.sort.dirs_first, run=lambda: self._set_sort(dirs_first=not b.sort.dirs_first)))
        return MenuLayer(tr("Sort by"), items)

    def _next_layout(self) -> None:
        from zettai_ui.panes import LAYOUTS, effective_layout
        order = [x for x in LAYOUTS]
        shown = self.settings_store.get("explorer.layout")
        nxt = order[(order.index(shown) + 1) % len(order)]
        self.settings_store.set("explorer.layout", nxt)
        self.active = 0 if not self._is_dual() else self.active
        label = next(c.title for c in self.settings_store.registry.settings["explorer.layout"].choices if c.value == nxt)
        self.toast(tr("Layout: {name}", name=label))
        del effective_layout

    def _set_sort(self, **kw) -> None:
        self.browser.set_sort(**kw)
        self._sync_browser_settings()

    # --- drawing
    def draw(self) -> None:
        if self._toast and time.monotonic() > self._toast_until:
            self._toast = ""
        p = Painter(self.screen, self.skin, self.metrics)
        geoms = self.geometry()
        if not self._is_dual():
            self.active = 0
        for b in self.browsers:
            if b.results is not None and b.refresh_results():
                self.dirty = True
        for g in geoms:
            if g.vp is not None and g.browser >= 0:
                self.browsers[g.browser].follow(g.vp)
        keys = self.keymap.keys_for("app.help")
        draw_explorer(p, geoms, self.browsers, self.active, self.parent_column, self._preview_view(geoms),
                      hint_key=format_chord(keys[0]) if keys else "–", toast=self._toast,
                      playing=self._bg_label if self.background is not None else "", notes=self._notes,
                      cut=self.files.cut_paths | (self.picker.dimmed(self.browser.entries) if self.picker else frozenset()),
                      title=self.picker.banner() if self.picker else "", hint=self.picker.hint() if self.picker else "")
        for layer in self.layers:
            layer.draw(p)
        self.skin.paint_foreground(p)
        self.dirty = False

    # --- loop
    def open_gallery(self, standalone: bool = False) -> None:
        """Show the picture wall of the current folder at once. `standalone`: closing the wall quits the application
        (the launcher's Gallery entry), instead of leaving the folder list behind it."""
        if standalone:
            self._configured_gallery()
            if self.layers:
                self.layers[-1].after_close = lambda: setattr(self, "running", False)
        else:
            self.nav._gallery()
        self.dirty = True

    def library_folders(self, kind: str) -> LibraryFolders:
        """The folders chosen for a medium (the roots of the media index)."""
        return LibraryFolders(self.progress_store().index, kind, self.library_home)

    def _configured_gallery(self) -> None:
        """The Gallery entry: the wall over the folders the user chose, with a screen to change them."""
        folders = self.library_folders("pictures")

        def make_source():
            return ScanSource(folders.usable(), kind_predicate({"image"}), include_hidden=self.nav.include_hidden(),
                              is_excluded=self.nav.excluder(), max_results=20000).start()

        def configure(on_changed):
            def closed():
                if folders.changed:
                    folders.changed = False
                    on_changed()
            return folders_layer(folders, tr("Gallery folders"), self._add_folder, closed)

        self.layers.append(GalleryLayer(tr("Gallery"), make_source(), self._gallery_services(), self.library_home,
                                        make_source=make_source, configure=configure))

    def _add_folder(self, done: Callable[[str], None]) -> None:
        """Let the user pick a folder in the explorer (a second window, see zettai_media.pick), then `done(path)`."""
        start = self.library_home if os.path.isdir(self.library_home) else "/"
        self.layers.append(PickWaitLayer.start(PickRequest(dirs=True, start=start), lambda paths: [done(p) for p in paths],
                                               popen=self._popen))
        self.dirty = True

    def open_path(self, path: str) -> None:
        """Open a file in its viewer right away (`zettai-explorer FILE`); closing the viewer leaves the folder's list."""
        try:
            st = os.stat(path)
        except OSError as exc:
            self.toast(exc.strerror or str(exc))
            return
        name = os.path.basename(path)
        self.nav.open_file(OpenFile(Entry(name, path, False, False, st.st_size, st.st_mtime, kind_of(name))))
        self.dirty = True

    def run(self) -> None:
        clock = pygame.time.Clock()
        pygame.key.set_repeat(350, 45)
        self.ball.start()
        try:
            self._loop(clock)
        finally:
            self._stop_background()
            close_stores()                                   # the places of books and films, written for good
            self.ball.stop()
            self.preview.stop()
            if self._thumb_worker:
                self._thumb_worker.stop()

    def _loop(self, clock: pygame.time.Clock) -> None:
        while self.running:
            for ev in pygame.event.get():
                self.handle_event(ev)
            self.files.tick()
            for b in self.browsers:
                if b.poll():
                    self.dirty = True
                    if b.notice:
                        self.toast(b.notice)
                        b.notice = ""
            if self._has_preview(self.geometry()) and self._preview_busy():
                self.dirty = True
            if any(b.results is not None and b.results.source.running for b in self.browsers):
                self.dirty = True
            self._tick_background()
            self.on_ball(self.ball.poll(held_modifiers(), active=pygame.key.get_focused()))
            if self.layers and getattr(self.layers[-1], "live", False):
                self.dirty = True
            if self._toast and time.monotonic() > self._toast_until:
                self.dirty = True
            if self.dirty:
                self.draw()
                pygame.display.flip()
            clock.tick(30)


def open_window(size: tuple[int, int] | None, wm_class: str = APP_NAME, caption: str = "Zettai Explorer") -> pygame.Surface:
    """`wm_class` is the window's app_id: the launcher follows each app by it, so an entry that starts this program for
    another purpose (the Gallery, Comics, a picker) must not share the explorer's, or it would be taken for the explorer."""
    os.environ.setdefault("SDL_VIDEODRIVER", "wayland,x11")
    os.environ.setdefault("SDL_VIDEO_WAYLAND_WMCLASS", wm_class)
    os.environ.setdefault("SDL_VIDEO_X11_WMCLASS", wm_class)
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption(caption)
    hide_pointer()
    return pygame.display.set_mode(size or (1280, 720), pygame.RESIZABLE)
