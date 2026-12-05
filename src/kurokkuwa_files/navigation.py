"""Moving around: go to a typed path (with Tab completion), search below the current folder, filter the list.

`resolve_path` and `complete_path` are pure helpers; `NavController` owns the dialogs and acts on the active browser.
Same host protocol as FileController (`push`) and the same convention: `handle(action)` returns True when it took it.
"""
from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_ui.dialogs import TextInputLayer
from kurokkuwa_ui.layers import CLOSE, ActionListLayer
from kurokkuwa_ui.views import MenuRow

from .screen_menus import places_menu
from . import opener, places as places_mod
from .archives import archive_kind
from . import videoedit
from .video_editor import VideoEditorLayer, VideoServices
from .image_editor import EditorServices, ImageEditorLayer
from kurokkuwa_media.gallery_layer import GalleryLayer, GalleryServices
from .trash_screen import trash_layer
from .text_editor import TextEditorLayer, can_edit
from .viewers import viewer_for
from kurokkuwa_media.comic_pages_layer import open_page_grid
from .browser import OpenFile

from .browser import BrowserState
from .search import ScanSource, case_matters, kind_predicate, name_predicate, words

HANDLED = frozenset({"browser.goto", "browser.search", "browser.filter", "browser.places", "browser.show_kind",
                     "browser.open_with", "browser.trash_view", "browser.edit", "browser.gallery"})
_PROBLEMS = {"missing": N_("This path does not exist"), "denied": N_("This folder cannot be opened")}


def resolve_path(text: str, base: str) -> Path:
    """`~` and `$VARS` expanded, relative paths taken from `base`, `.`/`..` collapsed (links are not resolved)."""
    t = os.path.expandvars(os.path.expanduser(text.strip()))
    return Path(os.path.normpath(os.path.join(base, t)))


def _everything(path: str, link: bool = False) -> bool:
    return True


def check_path(text: str, base: str, shown=_everything) -> str:
    """"" if the path can be gone to (a folder, or a file whose folder is shown), else the reason (not translated: a key)."""
    if not text.strip():
        return "missing"
    path = resolve_path(text, base)
    if not shown(str(path), True):
        return "missing"
    if path.is_dir():
        return "" if os.access(path, os.R_OK | os.X_OK) else "denied"
    return "" if path.exists() else "missing"


def complete_path(text: str, base: str, show_hidden: bool = False, shown=_everything) -> str:
    """Tab completion: the longest common start of the matching entries (folders get a "/"); unchanged if none."""
    expanded = os.path.expanduser(text)
    head, _, tail = expanded.rpartition("/")
    folder = resolve_path(head + "/" if head or expanded.startswith("/") else ".", base)
    try:
        names = [(e.name, e.is_dir()) for e in os.scandir(folder) if e.name.startswith(tail) and shown(e.path, e.is_symlink()) and (show_hidden or tail.startswith(".") or not e.name.startswith("."))]
    except OSError:
        return text
    if not names:
        return text
    common = os.path.commonprefix([n for n, _ in names])
    prefix = text.rpartition("/")[0] + "/" if "/" in text else ""
    done = prefix + common
    if len(names) == 1 and names[0][1]:
        done += "/"
    return done


class NavController:
    def __init__(self, active: Callable[[], BrowserState], host, notify, include_hidden: Callable[[], bool] = lambda: False,
                 trash=None, store=None, on_change: Callable[[], None] = lambda: None):
        self._active, self.host, self.notify = active, host, notify
        self.trash, self.store, self.on_change = trash, store, on_change
        self.include_hidden = include_hidden
        self.runner = None   # how to run the eject commands (tests pass a fake)
        self.video_services: Callable[[], VideoServices] | None = None
        self.editor_services: Callable[[], EditorServices] | None = None
        self.archives = None                    # the archive controller (the application sets it)
        self.gallery_services: Callable[[], GalleryServices] | None = None   # the application builds what the picture wall needs
        self.progress_store: Callable[[], object] | None = None              # where books and films remember their place
        self.run_other: Callable[[str], bool] = lambda action: False   # the application sets it: lets a place run an action of another controller
        self.excluder: Callable[[], Callable[[str], bool]] = lambda: (lambda path: False)   # a snapshot test, safe in a worker thread
        self.tag_results: Callable[[str], None] | None = None           # (tag) -> shows what carries it
        self.spawn = opener._spawn   # how to start an application (tests pass a fake)
        self.run_gio = opener._run

    @property
    def browser(self) -> BrowserState:
        return self._active()

    def handle(self, action: str) -> bool:
        if action not in HANDLED:
            return False
        getattr(self, "_" + ("edit_current" if action == "browser.edit" else action.split(".", 1)[1]))()
        return True

    # --- go to
    def _goto(self) -> None:
        b = self.browser

        def validate(value: str) -> str:
            reason = check_path(value, b.path, b.shown) if value else ""
            return tr_var(_PROBLEMS[reason]) if reason else ""

        def submit(value: str) -> str | None:
            reason = check_path(value, b.path, b.shown)
            if reason:
                return tr_var(_PROBLEMS[reason])
            target = resolve_path(value, b.path)
            if target.is_dir():
                b._go(str(target))
            else:
                b._go(str(target.parent), focus=target.name)
            return None

        start = b.path.rstrip("/") + "/"
        self.host.push(TextInputLayer(tr("Go to"), tr("Type a path (~ is your home folder)"), start, submit, validate, select="end",
                                      complete=lambda v: complete_path(v, b.path, self.include_hidden(), b.shown),
                                      hint=tr("Tab completes, Enter goes there")))

    # --- places and drives
    def _places(self) -> None:
        home = os.path.expanduser("~")
        state = {"places": places_mod.list_places(home)}

        def rows() -> list[MenuRow]:
            return [MenuRow(tr_var(p.label) if p.translate else p.label, p.detail) for p in state["places"]]

        def on_action(action: str, cursor: int) -> str | None:
            if not state["places"]:
                return CLOSE if action == "nav.cancel" else None
            place = state["places"][cursor]
            if action == "nav.cancel":
                return CLOSE
            if action == "places.open":
                if place.kind == "trash":
                    self._trash_view()
                    return CLOSE
                if place.kind == "favourites":
                    self.run_other("browser.favourites")
                    return CLOSE
                if os.path.isdir(place.path):
                    self.browser._go(place.path)
                    return CLOSE
                self.notify(tr("This folder does not exist yet"))
            elif action == "places.eject":
                if not place.ejectable:
                    self.notify(tr("Only drives can be ejected"))
                    return None
                problem = places_mod.eject(place, self.runner)
                self.notify(tr("“{name}” can be removed", name=place.label) if not problem else tr("Could not eject: {reason}", reason=problem))
                state["places"] = places_mod.list_places(home)
            return None

        layer = ActionListLayer(tr("Places"), "places", rows, on_action, lambda: tr("Enter goes there, E ejects a drive"),
                                menu=lambda: places_menu(state["places"][layer.cursor] if state["places"] else None))
        self.host.push(layer)

    def _edit_current(self) -> None:
        cur = self.browser.current
        if cur is None or cur.is_dir or self.browser.site is not None:
            self.notify(tr("Choose a file to edit"))
            return
        if cur.kind == "image":
            self.edit_image(cur.path)
        elif cur.kind == "video":
            self.edit_video(cur.path)
        else:
            self._edit(cur.path)

    def edit_video(self, path: str) -> None:
        if self.video_services is None:
            return
        if not videoedit.tools_available():
            self.notify(tr("ffmpeg is not installed"))
            return
        self.host.push(VideoEditorLayer(path, self.video_services()))

    def edit_image(self, path: str) -> None:
        if self.editor_services is None:
            return
        self.host.push(ImageEditorLayer(path, self.editor_services()))

    def _gallery(self) -> None:
        if self.gallery_services is None:
            return
        root = Path(self.browser.path)
        source = ScanSource([root], kind_predicate({"image"}), include_hidden=self.include_hidden(), is_excluded=self.excluder(),
                            max_results=20000).start()
        self.host.push(GalleryLayer(tr("Pictures in “{name}”", name=root.name or "/"), source, self.gallery_services(), str(root)))

    def _trash_view(self) -> None:
        if self.trash is None or self.store is None:
            return
        self.host.push(trash_layer(self.trash, self.store, self.host, self.notify, self.on_change))

    def _edit(self, path: str) -> None:
        problem = can_edit(path)
        if problem:
            self.notify(problem)
            return
        self.host.push(TextEditorLayer(path, self.host, self.notify, self.on_change))

    # --- type shortcuts
    _KINDS = (("image", N_("Pictures")), ("video", N_("Videos")), ("audio", N_("Music and sounds")), ("pdf", N_("PDF documents")), ("comic", N_("Comic books")),
              ("archive", N_("Archives")), ("text", N_("Text and code")), ("markdown", N_("Markdown notes")))

    def _show_kind(self) -> None:
        b = self.browser
        root = Path(b.path)

        def on_action(action: str, cursor: int) -> str | None:
            if action == "nav.cancel":
                return CLOSE
            if action == "places.open":
                kind, label = self._KINDS[cursor]
                source = ScanSource([root], kind_predicate({kind}), include_hidden=self.include_hidden(), is_excluded=self.excluder(),
                                    max_results=self._result_limit()).start()
                b.show_results(tr("{kind} in “{name}”", kind=tr_var(label), name=root.name or "/"), source)
                return CLOSE
            return None

        self.host.push(ActionListLayer(tr("Show every file of a type"), "places", lambda: [MenuRow(tr_var(label)) for _, label in self._KINDS],
                                       on_action, lambda: tr("Searches “{name}” and the folders below it", name=root.name or "/")))

    # --- opening
    def open_file(self, effect: OpenFile, entries=None) -> None:
        if entries is None and self.browser.site is not None:                 # a file inside an archive: unpack it, then open that copy
            self.archives.open_member(effect.entry)
            return
        if entries is None and archive_kind(effect.entry.name) and self.store is not None and self.store.get("explorer.archives") == "browse":
            self.archives.open_archive(effect.entry.path)
            return
        if self.store is not None:
            layer = viewer_for(effect.entry, self.browser.entries if entries is None else entries, self.store.get, self._edit, self.edit_image, self.store.set,
                               progress=self.progress_store() if self.progress_store else None, on_pages=self._open_pages)
            if layer is not None:
                self.host.push(layer)
                return
        problem = opener.open_default(effect.entry.path, self.spawn)
        self.notify(tr("Opening “{name}”", name=effect.entry.name) if not problem else tr("Could not open: {reason}", reason=problem))

    def _open_pages(self, viewer) -> None:
        open_page_grid(viewer, self.store.get, self.store.set, self.host, self.notify)

    def _open_with(self) -> None:
        b = self.browser
        targets = [t for t in b.targets() if os.path.isfile(t)]
        if not targets:
            self.notify(tr("Choose a file to open"))
            return
        apps = opener.apps_for(targets[0], self.run_gio)
        if not apps:
            self.notify(tr("No application is registered for this type"))
            return

        def on_action(action: str, cursor: int) -> str | None:
            if action == "nav.cancel":
                return CLOSE
            if action == "places.open":
                problem = opener.open_with(apps[cursor], targets, self.spawn)
                self.notify(tr("Opening with {app}", app=apps[cursor].name) if not problem else tr("Could not open: {reason}", reason=problem))
                return CLOSE
            return None

        self.host.push(ActionListLayer(tr("Open with"), "places", lambda: [MenuRow(a.name, tr("default") if i == 0 else "") for i, a in enumerate(apps)],
                                       on_action, lambda: os.path.basename(targets[0]) + (f" +{len(targets) - 1}" if len(targets) > 1 else "")))

    # --- search
    _SCOPES = ("here", "below", "home")

    def _option(self, key: str, default):
        return self.store.get("search." + key) if self.store is not None else default

    def _search_hidden(self) -> bool:
        mode = self._option("hidden", "view")
        return self.include_hidden() if mode == "view" else mode == "always"

    def _result_limit(self) -> int:
        return int(self._option("limit", "3000"))

    def _search(self) -> None:
        b = self.browser
        here = Path(b.path)
        scope = self._option("scope", "below")

        def validate(value: str) -> str:
            return tr("Type part of a name, or a pattern like *.jpg") if not words(value) else ""

        def submit(value: str) -> str | None:
            if value.strip().startswith("#") and self.tag_results is not None:
                self.tag_results(value.strip()[1:])
                return None
            where = self._SCOPES[layer.option]
            root = Path.home() if where == "home" else here
            predicate = name_predicate(value, case_matters(value, self._option("case", "ignore")),
                                       self._option("accents", True))
            source = ScanSource([root], predicate, include_hidden=self._search_hidden(), recursive=where != "here",
                                max_results=self._result_limit(), is_excluded=self.excluder()).start()
            title = tr("Search “{query}”", query=value.strip())
            b.show_results(title if where == "below" else f"{title} · {layer.options[layer.option]}", source)
            return None

        layer = TextInputLayer(tr("Search"), tr("Search in “{name}”", name=here.name or "/"), "", submit, validate, select="all",
                               hint=tr("Every word must be there  ·  * ? and \"…\" work"),
                               option_label=tr("Where"), options=(tr("This folder only"), tr("This folder and below"), tr("Home folder")),
                               option=self._SCOPES.index(scope) if scope in self._SCOPES else 1)
        self.host.push(layer)

    # --- filter
    def _filter(self) -> None:
        b = self.browser
        before = b.filter

        def apply(value: str) -> None:
            b.set_filter(value, case_matters(value, self._option("case", "ignore")), self._option("accents", True))

        self.host.push(TextInputLayer(tr("Filter"), tr("Show only the names containing…"), before,
                                      lambda value: apply(value), select="all",
                                      on_change=apply, on_cancel=lambda: apply(before),
                                      hint=tr("Enter keeps the filter, Esc restores the list")))
