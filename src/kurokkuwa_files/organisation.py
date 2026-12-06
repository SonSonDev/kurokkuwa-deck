"""Favourites, tags, excluded folders, duplicates and the library's export/import, as actions on the active browser.
Same conventions as the other controllers: `handle(action)` returns True when it took the action; dialogs go through `host`."""
from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_core.formatting import format_size
from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_ui.dialogs import TextInputLayer, choice_layer
from kurokkuwa_ui.layers import CLOSE, ActionListLayer
from kurokkuwa_ui.views import MenuRow

from .screen_menus import duplicates_menu
from . import duplicates
from .browser import BrowserState
from .fileops import OpResult, Progress
from .jobs import JobContext
from kurokkuwa_media.library import Library, parse_tag_edits
from .search import StaticSource

HANDLED = frozenset({"file.favourite", "file.tag", "browser.favourites", "browser.tags", "browser.duplicates", "browser.exclude",
                     "browser.excluded", "library.export", "library.import", "library.tidy"})
_PHASES = {"listing": "scanning", "comparing": "verifying"}


def tag_note(tags: list[str], favourite: bool) -> str:
    return " ".join(filter(None, ["★" if favourite else "", " ".join("#" + t for t in tags)]))


class OrganisationController:
    excluder = None             # the application sets it: what a scan leaves out (the folders left out, the vault)
    gate = None                 # the vault's gate (the application sets it): hides tags and counts that would give it away

    def __init__(self, active: Callable[[], BrowserState], library: Library, store, host, notify, files,
                 export_path: Callable[[], Path]):
        """`files` is the FileController (its jobs run the duplicate scan, its trash removes the copies)."""
        self._active, self.library, self.store, self.host, self.notify, self.files = active, library, store, host, notify, files
        self.export_path = export_path

    @property
    def browser(self) -> BrowserState:
        return self._active()

    def handle(self, action: str) -> bool:
        if action not in HANDLED:
            return False
        getattr(self, "_" + action.replace(".", "_"))()
        return True

    # --- favourites
    def _file_favourite(self) -> None:
        self.favourite(self.browser.targets())

    def favourite(self, targets: list[str]) -> None:
        if not targets:
            return
        make = not all(self.library.is_favourite(t) for t in targets)
        for t in targets:
            (self.library.add_favourite if make else self.library.remove_favourite)(t)
        self.notify(trn("{n} item added to the favourites", "{n} items added to the favourites", len(targets)) if make
                    else trn("{n} item removed from the favourites", "{n} items removed from the favourites", len(targets)))

    def _browser_favourites(self) -> None:
        self.show_paths(tr("Favourites"), self.library.favourites())

    def show_paths(self, title: str, paths: list[str]) -> None:
        source = StaticSource(paths)
        self.browser.show_results(title, source)
        if source.missing:
            self.notify(trn("{n} item is no longer there", "{n} items are no longer there", source.missing))

    # --- tags
    def _file_tag(self) -> None:
        self.tag_dialog(self.browser.targets())

    def tag_dialog(self, targets: list[str]) -> None:
        if not targets:
            return
        current = sorted({t for p in targets for t in self.library.tags_of(p)}, key=str.lower)

        def submit(value: str) -> str | None:
            add, remove = parse_tag_edits(value)
            self.library.tag(targets, add)
            self.library.untag(targets, remove)
            self.notify(tr("Tags updated"))
            return None

        hint = (tr("Now: {tags}", tags=", ".join(current)) if current else tr("No tags yet")) + "  ·  " + tr("-name removes")
        self.host.push(TextInputLayer(tr("Tags"), trn("Add tags to {n} item", "Add tags to {n} items", len(targets)), "", submit,
                                      select="all", hint=hint))

    def listed_tags(self) -> list[tuple[str, int]]:
        """The tags with their counts, without what a closed vault holds: held tags, and held files in the counts."""
        tags, gate = self.library.all_tags(), self.gate
        if gate is None or gate.open or not gate.holds_something:
            return tags
        counts = ((n, sum(1 for p in self.library.paths_with(n) if gate.shown(p, True))) for n, _ in tags if gate.visible_tag(n))
        return [(n, c) for n, c in counts if c]

    def _browser_tags(self) -> None:
        tags = self.listed_tags()
        if not tags:
            self.notify(tr("No tags yet"))
            return

        def on_action(action: str, cursor: int) -> str | None:
            if action == "nav.cancel":
                return CLOSE
            if action == "places.open":
                name = tags[cursor][0]
                self.show_paths(tr("Tag “{name}”", name=name), self.library.paths_with(name))
                return CLOSE
            return None

        self.host.push(ActionListLayer(tr("Tags"), "places", lambda: [MenuRow("#" + n, trn("{n} item", "{n} items", c)) for n, c in tags],
                                       on_action, lambda: tr("Enter shows what has the tag")))

    # --- excluded folders
    def _browser_exclude(self) -> None:
        path = self.browser.path
        if self.library.is_excluded(path) and path in self.library.excluded():
            self.library.include(path)
            self.notify(tr("This folder is searched again"))
        else:
            self.library.exclude(path)
            self.notify(tr("This folder is left out of searches and duplicates"))

    def _browser_excluded(self) -> None:
        state = {"paths": self.library.excluded()}

        def on_action(action: str, cursor: int) -> str | None:
            if action == "nav.cancel":
                return CLOSE
            if action == "places.eject" and state["paths"]:           # the "remove" key of the places lists
                self.library.include(state["paths"][cursor])
                state["paths"] = self.library.excluded()
            return None

        self.host.push(ActionListLayer(tr("Folders left out"), "places", lambda: [MenuRow(p) for p in state["paths"]], on_action,
                                       lambda: tr("E searches the folder again") if state["paths"] else tr("No folder is left out")))

    # --- duplicates
    def _browser_duplicates(self) -> None:
        root = self.browser.path
        mode = self.store.get("organisation.duplicates")
        include_hidden = self.browser.show_hidden
        excluded = (self.excluder or self.library.excluder)()

        def work(ctx: JobContext) -> OpResult:
            def progress(phase: str, n: int) -> None:
                ctx.progress(Progress(done_files=n, phase=_PHASES[phase]))
            scan = duplicates.find_duplicates([root], is_excluded=excluded, include_hidden=include_hidden,
                                              by=mode, cancel=ctx.cancel, progress=progress)
            res = OpResult(cancelled=scan.cancelled)
            res.scan = scan                                         # type: ignore[attr-defined]
            return res

        def done(res: OpResult) -> None:
            scan = res.scan                                         # type: ignore[attr-defined]
            if scan.cancelled:
                self.notify(tr("Cancelled"))
            elif not scan.groups:
                self.notify(tr("No duplicates found"))
            else:
                self.host.push(self._duplicates_layer(scan))

        self.files.run_job(tr("Looking for duplicates"), work, done)

    def _duplicates_layer(self, scan) -> ActionListLayer:
        state = {"groups": list(scan.groups)}

        def rows() -> list[MenuRow]:
            return [MenuRow(os.path.basename(g.paths[0]), tr("{n} copies  ·  {size} to gain", n=len(g.paths), size=format_size(g.wasted)))
                    for g in state["groups"]]

        def keep(group, rule_or_path: str) -> None:
            remove = duplicates.pick_to_remove(group, rule_or_path)
            self.files.trash_paths(remove, then=lambda: state.update(groups=[g for g in state["groups"] if g is not group]))

        def on_action(action: str, cursor: int) -> str | None:
            groups = state["groups"]
            if action == "nav.cancel":
                return CLOSE
            if not groups:
                return None
            group = groups[cursor]
            if action == "dupes.open":
                self.host.push(self._group_layer(group, lambda path: keep(group, path)))
            elif action in ("dupes.keep_oldest", "dupes.keep_newest"):
                keep(group, "oldest" if action == "dupes.keep_oldest" else "newest")
            return None

        banner = lambda: (tr("{n} groups  ·  {size} to gain", n=len(state["groups"]), size=format_size(sum(g.wasted for g in state["groups"])))
                          if state["groups"] else tr("Nothing left to clean up")) + "  ·  " + tr("Enter chooses, O keeps the oldest, N the newest")
        return ActionListLayer(tr("Duplicates"), "dupes", rows, on_action, banner, menu=lambda: duplicates_menu(state["groups"]))

    def _group_layer(self, group, on_keep: Callable[[str], None]) -> ActionListLayer:
        def on_action(action: str, cursor: int) -> str | None:
            if action == "nav.cancel":
                return CLOSE
            if action == "dupes.open":
                path = group.paths[cursor]
                self.host.push(choice_layer(tr("Keep this one?"), [path, trn("The other {n} copy goes to the trash.", "The other {n} copies go to the trash.", len(group.paths) - 1)],
                                            [tr("Keep this one"), tr("Cancel")], lambda i: on_keep(path) if i == 0 else None, cancel_index=1))
            return None

        return ActionListLayer(tr("Which copy to keep"), "dupes", lambda: [MenuRow(os.path.basename(p), os.path.dirname(p)) for p in group.paths],
                               on_action, lambda: tr("Enter keeps that copy; the others go to the trash"),
                               menu=lambda: [(tr("Duplicates"), ["dupes.open"])])

    # --- the data itself
    def _library_export(self) -> None:
        path = self.export_path()
        try:
            self.library.export_json(path)
            self.notify(tr("Exported to {path}", path=str(path)))
        except OSError as exc:
            self.notify(tr("Could not export: {reason}", reason=exc.strerror or str(exc)))

    def _library_import(self) -> None:
        path = self.export_path()
        count, problem = self.library.import_json(path)
        self.notify(tr("Imported {n} entries from {path}", n=count, path=str(path)) if not problem else tr("Could not import: {reason}", reason=problem))

    def _library_tidy(self) -> None:
        self.notify(trn("{n} missing item forgotten", "{n} missing items forgotten", self.library.prune_missing()))
