"""The application: window, event loop, and the routing chord → action → layer or screen (same shape as the explorer's).

Every network call runs in the worker thread; results come back through `Worker.poll()` on the UI thread.
"""
from __future__ import annotations

import io
import os
import time
from collections import OrderedDict
from pathlib import Path

import pygame

from zettai_core.appearance import Appearance, load_appearance
from zettai_core.formatting import format_size
from zettai_core.i18n import tr, tr_var, use_language
from zettai_core.keymap import Keymap, format_chord, load_keymap
from zettai_core.keymap_editor import KeymapEditor
from zettai_core.paths import app_config_dir, shared_config_dir
from zettai_core.settings_store import SettingsStore
from zettai_ui import skins
from zettai_ui.dialogs import TextInputLayer, choice_layer
from zettai_ui.display import detect_ppi, hide_pointer
from zettai_ui.input import chord_from_event, held_modifiers, wheel_chord
from zettai_ui.layers import CLOSE, HelpLayer, KeymapLayer, MenuItem, MenuLayer
from zettai_ui.metrics import make_metrics
from zettai_ui.painter import Painter
from zettai_ui.settings_layer import SettingsLayer
from zettai_ui.skin import make_skin, next_variant, skin_class, skin_keys
from zettai_ui.trackball_input import TrackballInput, route_ball_steps, trackball_test_layer

from .actions import ACTIONS, CONTEXTS
from .client import ApiError, Item, SilentFillClient, normalise_origin
from .connection import Connection, load_connection
from .prompts import SecretInputLayer
from .rows import preview_view
from .screen import compute_panes, draw_screen, list_viewport
from .state import FILTER_LABELS, ListState
from .system import copy_to_clipboard, download_dir, is_web_address, open_in_browser, read_clipboard
from .localfiles import check_uploadable, complete_path, expand
from .transfer import TransferJob
from zettai_core.worker import Worker
from .client import Cancelled

APP_NAME = "zettai-silentfill"
TOAST_SECONDS = 3.5
SCALE_STEP = 0.1
REFRESH_SECONDS = {"off": 0, "half": 30, "minute": 60, "five": 300}
PREVIEW_DELAY_S = 0.15
CACHE_ITEMS = 60               # thumbnails and text snippets kept in memory


class App:
    def __init__(self, screen: pygame.Surface, *, server: str | None = None, cfg_dir: Path | None = None,
                 shared_dir: Path | None = None, ppi: float | None = None, use_default_keys: bool = False,
                 client_factory=SilentFillClient, downloads: Path | None = None):
        self.screen = screen
        self.cfg_dir = cfg_dir or app_config_dir(APP_NAME)
        self.shared_dir = shared_dir or shared_config_dir()
        self.ppi = ppi if ppi else detect_ppi()
        self.appearance: Appearance = load_appearance(self.shared_dir / "appearance.json")
        use_language("", self.appearance.language)       # until the settings are read
        self.keymap_path = self.cfg_dir / "keymap.json"
        self.use_default_keys = use_default_keys
        self.keymap = Keymap(ACTIONS, CONTEXTS) if use_default_keys else load_keymap(ACTIONS, CONTEXTS, self.keymap_path)
        self.settings_store = SettingsStore(self.shared_dir / "settings.json")
        use_language(self.settings_store.get("general.language"), self.appearance.language)
        self.settings_store.subscribe(self._on_setting)
        self.ball = TrackballInput(self.settings_store)
        self.connection_path = self.cfg_dir / "connection.json"
        self.connection: Connection = load_connection(self.connection_path)
        if server:
            origin = normalise_origin(server)
            if origin != self.connection.origin:      # never send the old server's session token to another address
                self.connection = Connection(origin, "")
        self.client_factory = client_factory
        self.client: SilentFillClient | None = None
        self.downloads = downloads or download_dir()
        self.worker = Worker("silentfill-net")
        self.uploader = Worker("silentfill-upload")                  # its own thread: a big upload must not hold up the list and the previews
        self.transfer: TransferJob | None = None
        self.state = ListState()
        self.layers: list = []
        self.running, self.dirty = True, True
        self._toast, self._toast_until = "", 0.0
        self._last_refresh = 0.0
        self._refreshing = False
        self._cache: OrderedDict[str, object] = OrderedDict()      # "thumb:<id>" -> Surface, "text:<id>" -> str
        self._asked: set[str] = set()                                # cache keys already requested
        self._target: tuple[str, float] | None = None                # (item under the cursor, since when)
        for problem in (*self.appearance.problems, *self.keymap.problems, *self.settings_store.problems, *skins.CUSTOM_PROBLEMS):
            self.toast(problem)
        self._apply_appearance()

    # --- appearance and helpers (same as the other apps)
    def _on_setting(self, key: str) -> None:
        if key == "general.language":
            use_language(self.settings_store.get(key), self.appearance.language)
            self.dirty = True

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

    def toast(self, text: str) -> None:
        self._toast, self._toast_until, self.dirty = text, time.monotonic() + TOAST_SECONDS, True

    def _save_keymap(self, km: Keymap) -> None:
        if not self.use_default_keys:
            km.save(self.keymap_path)

    @property
    def context(self) -> str:
        return self.layers[-1].context if self.layers else "items"

    def push(self, layer) -> None:
        self.layers.append(layer)
        self.dirty = True

    def _panes(self):
        return compute_panes(self.skin, self.metrics, self.settings_store.get("silentfill.layout"))

    # --- connection
    def start(self) -> None:
        """Ask for what is missing (the address, then the passphrase) or open the saved session."""
        if not self.connection.origin:
            self._ask_origin()
            return
        self.client = self.client_factory(self.connection.origin, self.connection.session)
        self.refresh()

    def _ask_origin(self) -> None:
        def submit(text: str) -> str | None:
            try:
                origin = normalise_origin(text)
            except ValueError:
                return tr("Not a web address")
            if origin != self.connection.origin:
                self.connection = Connection(origin, "")
                self.state = ListState()
            self._save_connection()
            self.client = self.client_factory(origin, self.connection.session)
            self.refresh()
            return None
        self.push(TextInputLayer(tr("Server"), tr("Address of your Silent Fill (https://…)"), self.connection.origin, submit,
                                 select="end", max_len=300, paste=read_clipboard))

    def _ask_passphrase(self, note: str = "") -> None:
        def submit(text: str) -> str | None:
            if not text:
                return tr("Type your passphrase")
            self._login(text)
            return None
        layer = SecretInputLayer(tr("Sign in"), note or tr("Passphrase"), "", submit, select="end", max_len=512)
        layer.on_cancel = lambda: self.toast(tr("Not signed in: press F5 to try again"))
        self.push(layer)

    def _login(self, passphrase: str) -> None:
        client = self.client
        def done(_value, error: Exception | None) -> None:
            if error is None:
                self.connection.session = client.session
                self._save_connection()
                self.refresh()
            elif isinstance(error, ApiError) and error.retry_after:
                self._ask_passphrase(tr("Too many attempts: wait {seconds} s", seconds=error.retry_after))
            else:
                self._ask_passphrase(tr("Wrong passphrase") if isinstance(error, ApiError) and error.status == 401
                                     else tr("Cannot sign in: {error}", error=error))
        self.worker.submit(lambda: client.login(passphrase), done)

    def _save_connection(self) -> None:
        try:
            self.connection.save(self.connection_path)
        except OSError as exc:
            self.toast(tr("Could not save the connection: {error}", error=exc))

    def _failed(self, error: Exception, what: str) -> None:
        """An API failure: back to the sign-in when the session ended, otherwise a message."""
        if isinstance(error, ApiError) and error.unauthorized:
            self._ask_passphrase(tr("Your session ended"))
        else:
            self.toast(tr("{what}: {error}", what=what, error=error))

    # --- the list
    def refresh(self) -> None:
        if self.client is None or self._refreshing:
            return
        client, query, tag = self.client, self.state.query, self.state.tag
        self._refreshing = True
        self._last_refresh = time.monotonic()

        def done(items, error: Exception | None) -> None:
            self._refreshing = False
            if error is None:
                self.state.set_items(items)
                self.state.follow(list_viewport(self._panes()))
            elif isinstance(error, ApiError) and error.unauthorized:
                self._ask_passphrase()
            else:
                self.state.error = str(error)
                self.state.loaded = True
        self.worker.submit(lambda: client.list_items(query, tag), done)

    def _auto_refresh(self) -> None:
        seconds = REFRESH_SECONDS.get(self.settings_store.get("silentfill.refresh"), 0)
        if seconds and self.client and not self.layers and time.monotonic() - self._last_refresh >= seconds:
            self.refresh()

    # --- previews: thumbnails and text snippets, fetched after a short pause, kept in a small cache
    def _remember(self, key: str, value: object) -> None:
        self._cache[key] = value
        while len(self._cache) > CACHE_ITEMS:
            self._cache.popitem(last=False)

    def _surface(self, data: bytes) -> pygame.Surface | None:
        try:
            return pygame.image.load(io.BytesIO(data))
        except pygame.error:
            return None

    def _want(self, key: str, fetch, convert) -> None:
        if key in self._asked or self.client is None:
            return
        self._asked.add(key)

        def done(value, error: Exception | None) -> None:
            if error is None and value is not None:
                self._remember(key, convert(value))
            self.dirty = True
        self.worker.submit(fetch, done)

    def _preview(self):
        item = self.state.current
        if item is None:
            self._target = None
            return preview_view(None)
        now = time.monotonic()
        if self._target is None or self._target[0] != item.id:
            self._target = (item.id, now)
        image, snippet, waiting = None, "", False
        if now - self._target[1] >= PREVIEW_DELAY_S and self.client is not None:
            client = self.client
            if item.thumbnail and self.settings_store.get("silentfill.preview_images"):
                self._want("thumb:" + item.id, lambda: client.thumbnail(item.id), self._surface)
            if item.kind == "file" and item.preview == "text":
                self._want("text:" + item.id, lambda: client.text_preview(item.id), lambda text: text)
        image = self._cache.get("thumb:" + item.id)
        snippet = self._cache.get("text:" + item.id, "")
        waiting = ("thumb:" + item.id in self._asked and image is None) or ("text:" + item.id in self._asked and not snippet)
        return preview_view(item, image=image, snippet=snippet, loading=waiting)

    # --- events
    def handle_event(self, ev: pygame.event.Event) -> None:
        if ev.type == pygame.QUIT:
            self.running = False
        elif ev.type in (pygame.VIDEORESIZE, pygame.WINDOWRESIZED, pygame.WINDOWSIZECHANGED):
            self._apply_appearance()
        elif ev.type == pygame.TEXTINPUT:
            top = self.layers[-1] if self.layers else None
            if top is not None and getattr(top, "accepts_text", False):
                top.type_text(ev.text)
                self.dirty = True
        elif ev.type == pygame.MOUSEWHEEL:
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

    def _reap_layers(self) -> None:
        for layer in [l for l in self.layers if getattr(l, "closed", False)]:
            self.layers.remove(layer)
            self.dirty = True
            if getattr(layer, "after_close", None):
                layer.after_close()

    def on_ball(self, steps) -> None:
        if route_ball_steps(steps, self.keymap, self.context, self.layers[-1] if self.layers else None, self.run_action):
            self.dirty = True

    def run_action(self, action: str) -> None:
        self.dirty = True
        top = self.layers[-1] if self.layers else None
        if action == "app.quit":
            self.running = False
        elif action == "app.help":
            if isinstance(top, HelpLayer):
                self.layers.pop()
            else:
                self.layers.append(HelpLayer(self.keymap, self.context))
        elif action == "app.menu":
            self._toggle_actions_menu()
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
        elif top is not None:
            if top.handle(action) == CLOSE or getattr(top, "closed", False):
                self.layers.remove(top)
                if getattr(top, "after_close", None):
                    top.after_close()
                self._reap_layers()
        elif action == "nav.cancel" and self.transfer is not None:
            self.transfer.cancel.set()
            self.toast(tr("Cancelling the transfer…"))
        elif action.startswith("nav."):
            self.state.move(action, list_viewport(self._panes()))
        elif action.startswith("items."):
            self._items_action(action)

    def _settings_action(self, action: str) -> None:
        if action == "trackball.test":
            self.layers.append(trackball_test_layer(self.ball))

    # --- the item actions
    def _items_action(self, action: str) -> None:
        item = self.state.current
        if action == "items.open":
            if item is not None:
                self._download(item) if item.kind == "file" else self._copy(item)
        elif action == "items.copy":
            if item is not None:
                self._copy(item)
        elif action == "items.download":
            if item is not None:
                self._download(item)
        elif action == "items.open_link":
            self._open_link(item)
        elif action == "items.upload":
            self._ask_upload()
        elif action == "items.add":
            self._ask_new_item("")
        elif action == "items.paste":
            text = read_clipboard().strip()
            self._create(text) if text else self.toast(tr("The clipboard is empty"))
        elif action == "items.delete":
            self._ask_delete(item)
        elif action == "items.search":
            self._ask_search()
        elif action in ("items.filter_next", "items.filter_prev"):
            name = self.state.next_filter(1 if action == "items.filter_next" else -1)
            self.toast(tr_var(FILTER_LABELS[name]))
        elif action == "items.tags":
            self._ask_tag()
        elif action == "items.refresh":
            self.refresh()
        elif action == "items.layout":
            self._next_layout()
        elif action == "items.server":
            self._ask_origin()
        elif action == "items.logout":
            self._logout()

    def _copy(self, item: Item) -> None:
        text = item.body if item.kind in ("text", "link") else item.title
        problem = copy_to_clipboard(text) if text else tr("nothing to copy")
        self.toast(tr("Copied") if problem is None else tr("Could not copy: {reason}", reason=problem))

    def _download(self, item: Item) -> None:
        if item.kind != "file" or self.client is None:
            self.toast(tr("Only files can be downloaded"))
            return
        if self.transfer is not None:
            self.toast(tr("A transfer is already running"))
            return
        client, folder, job = self.client, self.downloads, TransferJob(item.title, down=True, total=item.size or 0)
        self.transfer = job
        self.toast(tr("Downloading {name}…", name=item.title))

        def run() -> Path:
            folder.mkdir(parents=True, exist_ok=True)
            return client.download(item.id, folder, item.title, job.progress, job.cancel, item.size or 0)

        def done(path, error: Exception | None) -> None:
            self.transfer = None
            if error is None:
                self.toast(tr("Saved in {folder}: {name}", folder=folder, name=path.name))
            elif isinstance(error, Cancelled):
                self.toast(tr("Download cancelled"))
            else:
                self._failed(error, tr("Download failed"))
        self.uploader.submit(run, done)       # the transfer thread: a big file must not hold up the list and the previews

    def _transfer_label(self) -> str:
        """The footer's line: a percentage when the size is known, else the amount moved so far."""
        job = self.transfer
        if job is None:
            return ""
        size = format_size(job.sent)
        if job.down:
            return tr("downloading {name} {percent} %", name=job.name, percent=job.percent) if job.total else \
                tr("downloading {name} {size}", name=job.name, size=size)
        return tr("sending {name} {percent} %", name=job.name, percent=job.percent) if job.total else \
            tr("sending {name} {size}", name=job.name, size=size)

    def _open_link(self, item: Item | None) -> None:
        if item is None or item.kind != "link" or not is_web_address(item.body):
            self.toast(tr("This item is not a link"))
        elif not open_in_browser(item.body):
            self.toast(tr("Could not open the browser"))

    def _ask_upload(self) -> None:
        reasons = {"missing": tr("No such file"), "folder": tr("This is a folder"), "unreadable": tr("The file cannot be read"),
                   "empty": tr("The file is empty")}

        def submit(text: str) -> str | None:
            path = expand(text)
            problem = check_uploadable(path)
            if problem:
                return reasons[problem]
            self._upload(path)
            return None
        start = str(self.downloads.parent) + "/"
        self.push(TextInputLayer(tr("Upload"), tr("Path of the file to send"), start, submit, select="end", max_len=1000,
                                 complete=complete_path, hint=tr("Tab completes the name, Enter sends")))

    def _upload(self, path: Path) -> None:
        if self.client is None:
            return
        if self.transfer is not None:
            self.toast(tr("A transfer is already running"))
            return
        client, job = self.client, TransferJob(path.name)
        self.transfer = job

        def run():
            return client.upload(path, client.default_ttl(), job.progress, job.cancel)

        def done(_item, error: Exception | None) -> None:
            self.transfer = None
            if error is None:
                self.toast(tr("Uploaded {name}", name=path.name))
                self.refresh()
            elif isinstance(error, Cancelled):
                self.toast(tr("Upload cancelled"))
            else:
                self._failed(error, tr("Upload failed"))
        self.uploader.submit(run, done)
        self.toast(tr("Uploading {name}…", name=path.name))

    def _ask_new_item(self, text: str) -> None:
        self.push(TextInputLayer(tr("New item"), tr("A text or a link"), text,
                                 lambda value: self._create(value) or None, select="end", max_len=2000, paste=read_clipboard))

    def _create(self, content: str) -> None:
        if self.client is None or not content.strip():
            return
        client = self.client

        def done(_item, error: Exception | None) -> None:
            if error is None:
                self.toast(tr("Added"))
                self.refresh()
            else:
                self._failed(error, tr("Could not add"))
        self.worker.submit(lambda: client.create(content.strip(), client.default_ttl()), done)

    def _ask_delete(self, item: Item | None) -> None:
        if item is None:
            return
        if not self.settings_store.get("silentfill.confirm_delete"):
            self._delete(item)
            return
        label = item.title or tr("(empty)")
        self.push(choice_layer(tr("Delete"), [tr("Delete “{name}” for good?", name=label[:60])], [tr("Keep it"), tr("Delete")],
                               lambda i: self._delete(item) if i == 1 else None, cancel_index=0, default=0))

    def _delete(self, item: Item) -> None:
        if self.client is None:
            return
        client = self.client

        def done(_value, error: Exception | None) -> None:
            if error is None:
                self.state.remove(item.id)
                self.state.follow(list_viewport(self._panes()))
                self.toast(tr("Deleted"))
            else:
                self._failed(error, tr("Could not delete"))
        self.worker.submit(lambda: client.delete(item.id), done)

    def _ask_search(self) -> None:
        def submit(text: str) -> str | None:
            self.state.query = text.strip()
            self.state.set_filter(self.state.filter)
            self.refresh()
            return None
        self.push(TextInputLayer(tr("Search"), tr("Words in a title, a text or a file name"), self.state.query, submit, select="all",
                                 max_len=200, hint=tr("Enter searches, empty shows everything")))

    def _ask_tag(self) -> None:
        if self.client is None:
            return
        client = self.client

        def done(tags, error: Exception | None) -> None:
            if error is not None:
                self._failed(error, tr("Could not read the tags"))
                return
            def pick(name: str) -> None:
                self.state.tag = name
                self.refresh()
            items = [MenuItem(tr("All tags"), checked=not self.state.tag, run=lambda: pick(""))]
            items += [MenuItem(f"#{t['tag']}", str(t.get("count", "")), checked=self.state.tag == t["tag"], run=lambda n=t["tag"]: pick(n))
                      for t in tags if isinstance(t, dict) and t.get("tag")]
            self.push(MenuLayer(tr("Tags"), items, key="tags"))
        self.worker.submit(client.tags, done)

    def _next_layout(self) -> None:
        order = ["auto", "single", "preview"]
        nxt = order[(order.index(self.settings_store.get("silentfill.layout")) + 1) % len(order)]
        self.settings_store.set("silentfill.layout", nxt)
        label = next(c.title for c in self.settings_store.registry.settings["silentfill.layout"].choices if c.value == nxt)
        self.toast(tr("Layout: {name}", name=label))

    def _logout(self) -> None:
        client = self.client
        if client is not None:
            self.worker.submit(client.logout, lambda *_: None)
        self.connection.session = ""
        self._save_connection()
        self.state = ListState()
        self.client = self.client_factory(self.connection.origin, "") if self.connection.origin else None
        self._ask_passphrase()

    # --- menus
    def _toggle_actions_menu(self) -> None:
        if self.layers and isinstance(self.layers[-1], MenuLayer):
            self.layers.pop()
            return
        items = []
        for action in self.keymap.actions.values():
            if action.context == "items":
                keys = self.keymap.keys_for(action.id)
                items.append(MenuItem(action.title, format_chord(keys[0]) if keys else "", run=lambda a=action.id: self.run_action(a)))
        items.append(MenuItem(tr("Settings…"), run=lambda: self.run_action("app.settings")))
        items.append(MenuItem(tr("Appearance…"), run=lambda: self.run_action("app.look")))
        items.append(MenuItem(tr("Customize shortcuts…"), run=lambda: self.run_action("app.keymap")))
        self.layers.append(MenuLayer(tr("Actions"), items))

    def _look_menu(self) -> MenuLayer:
        items, current = [], 0
        for key in skin_keys():
            cls = skin_class(key)
            for variant in cls.variants:
                on = key == self.skin.key and variant == self.skin.variant
                current = len(items) if on else current
                items.append(MenuItem(f"{cls.label} · {cls(variant).variant_title()}", checked=on, run=lambda k=key, v=variant: self._set_look(k, v)))
        return MenuLayer(tr("Appearance"), items, cursor=current, key="look")

    # --- drawing
    def draw(self) -> None:
        if self._toast and time.monotonic() > self._toast_until:
            self._toast = ""
        p = Painter(self.screen, self.skin, self.metrics)
        panes = self._panes()
        self.state.follow(list_viewport(panes))
        keys = self.keymap.keys_for("app.help")
        draw_screen(p, panes, self.state, self._preview(), server=self.connection.origin,
                    hint_key=format_chord(keys[0]) if keys else "–", toast=self._toast, busy=self.worker.pending > 0,
                    transfer=self._transfer_label())
        for layer in self.layers:
            layer.draw(p)
        self.skin.paint_foreground(p)
        self.dirty = False

    # --- loop
    def run(self) -> None:
        clock = pygame.time.Clock()
        pygame.key.set_repeat(350, 45)
        self.ball.start()
        self.start()
        try:
            while self.running:
                self.tick()
                clock.tick(30)
        finally:
            self.ball.stop()
            if self.transfer is not None:
                self.transfer.cancel.set()      # the server drops the partial file
            self.worker.stop()
            self.uploader.stop()

    def tick(self) -> None:
        """One turn of the loop (also driven by the tests)."""
        for ev in pygame.event.get():
            self.handle_event(ev)
        if self.worker.poll() | self.uploader.poll():
            self.dirty = True
        self._auto_refresh()
        self.on_ball(self.ball.poll(held_modifiers(), active=pygame.key.get_focused()))
        if self.worker.pending or self.transfer or (self._target and time.monotonic() - self._target[1] < PREVIEW_DELAY_S * 2):
            self.dirty = True
        if self._toast and time.monotonic() > self._toast_until:
            self.dirty = True
        if self.dirty:
            self.draw()
            pygame.display.flip()


def open_window(size: tuple[int, int] | None) -> pygame.Surface:
    os.environ.setdefault("SDL_VIDEODRIVER", "wayland,x11")
    os.environ.setdefault("SDL_VIDEO_WAYLAND_WMCLASS", APP_NAME)
    os.environ.setdefault("SDL_VIDEO_X11_WMCLASS", APP_NAME)
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption("Zettai Silent Fill")
    hide_pointer()
    return pygame.display.set_mode(size or (1280, 720), pygame.RESIZABLE)
