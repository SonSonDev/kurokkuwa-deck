"""Moving around: go to a typed path (with Tab completion), search below the current folder, filter the list.

`resolve_path` and `complete_path` are pure helpers; `NavController` owns the dialogs and acts on the active browser.
Same host protocol as FileController (`push`) and the same convention: `handle(action)` returns True when it took it.
"""
from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from zettai_core.i18n import N_, tr, tr_var
from zettai_ui.dialogs import TextInputLayer
from zettai_ui.layers import CLOSE, ActionListLayer
from zettai_ui.views import MenuRow

from . import places as places_mod

from .browser import BrowserState
from .search import ScanSource, name_predicate

HANDLED = frozenset({"browser.goto", "browser.search", "browser.filter", "browser.places"})
_PROBLEMS = {"missing": N_("This path does not exist"), "denied": N_("This folder cannot be opened")}


def resolve_path(text: str, base: str) -> Path:
    """`~` and `$VARS` expanded, relative paths taken from `base`, `.`/`..` collapsed (links are not resolved)."""
    t = os.path.expandvars(os.path.expanduser(text.strip()))
    return Path(os.path.normpath(os.path.join(base, t)))


def check_path(text: str, base: str) -> str:
    """"" if the path can be gone to (a folder, or a file whose folder is shown), else the reason (not translated: a key)."""
    if not text.strip():
        return "missing"
    path = resolve_path(text, base)
    if path.is_dir():
        return "" if os.access(path, os.R_OK | os.X_OK) else "denied"
    return "" if path.exists() else "missing"


def complete_path(text: str, base: str, show_hidden: bool = False) -> str:
    """Tab completion: the longest common start of the matching entries (folders get a "/"); unchanged if none."""
    expanded = os.path.expanduser(text)
    head, _, tail = expanded.rpartition("/")
    folder = resolve_path(head + "/" if head or expanded.startswith("/") else ".", base)
    try:
        names = [(e.name, e.is_dir()) for e in os.scandir(folder) if e.name.startswith(tail) and (show_hidden or tail.startswith(".") or not e.name.startswith("."))]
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
    def __init__(self, active: Callable[[], BrowserState], host, notify, include_hidden: Callable[[], bool] = lambda: False):
        self._active, self.host, self.notify = active, host, notify
        self.include_hidden = include_hidden
        self.runner = None   # how to run the eject commands (tests pass a fake)

    @property
    def browser(self) -> BrowserState:
        return self._active()

    def handle(self, action: str) -> bool:
        if action not in HANDLED:
            return False
        getattr(self, "_" + action.split(".", 1)[1])()
        return True

    # --- go to
    def _goto(self) -> None:
        b = self.browser

        def validate(value: str) -> str:
            reason = check_path(value, b.path) if value else ""
            return tr_var(_PROBLEMS[reason]) if reason else ""

        def submit(value: str) -> str | None:
            reason = check_path(value, b.path)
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
                                      complete=lambda v: complete_path(v, b.path, self.include_hidden()),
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

        self.host.push(ActionListLayer(tr("Places"), "places", rows, on_action, lambda: tr("Enter goes there, E ejects a drive")))

    # --- search
    def _search(self) -> None:
        b = self.browser
        root = Path(b.path)

        def validate(value: str) -> str:
            return tr("Type part of a name, or a pattern like *.jpg") if not value.strip() else ""

        def submit(value: str) -> str | None:
            source = ScanSource([root], name_predicate(value), include_hidden=self.include_hidden()).start()
            b.show_results(tr("Search “{query}”", query=value.strip()), source)
            return None

        self.host.push(TextInputLayer(tr("Search"), tr("Search in “{name}” and below", name=root.name or "/"), "", submit, validate,
                                      select="all", hint=tr("Wildcards work: * and ?")))

    # --- filter
    def _filter(self) -> None:
        b = self.browser
        before = b.filter
        self.host.push(TextInputLayer(tr("Filter"), tr("Show only the names containing…"), before,
                                      lambda value: b.set_filter(value) or None, select="all",
                                      on_change=b.set_filter, on_cancel=lambda: b.set_filter(before),
                                      hint=tr("Enter keeps the filter, Esc restores the list")))
