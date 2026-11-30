"""What the owner does on the shelf: move, read, mark, sort, filter, choose folders, select, tag, favourite. Mixed into `App`
(it uses the app's state, catalogue, store and layers), so that `app.py` keeps to the window, the loop and the drawing."""
from __future__ import annotations

import os

from zettai_core.i18n import N_, tr, tr_var, trn
from zettai_media.library import normalize_tag, parse_tag_edits
from zettai_media.pick import PickRequest
from zettai_media.pick_layer import PickWaitLayer
from zettai_media.folders_layer import folders_layer
from zettai_ui.dialogs import TextInputLayer, choice_layer

from .catalogue import SORTS, SeriesEntry
from .screen import VIEW_NAMES
from .sheet import ComicSheetLayer, SheetActions, reveal_in_explorer

SIZES = ("small", "medium", "large")
SORT_NAMES = {"series": N_("Series, then number"), "title": N_("Title"), "added": N_("Recently added"), "read": N_("Recently read")}
FILTER_NAMES = {"all": N_("All"), "unread": N_("Unread"), "reading": N_("Reading"), "finished": N_("Finished")}


class ShelfActions:
    def run_shelf_action(self, action: str) -> None:
        s = self.state
        if action == "nav.cancel":
            self._back()
        elif action.startswith("nav."):
            if s.move(action, self._page_rows()):
                self.refresh()
        elif action == "shelf.open":
            self._open_current()
        elif action == "shelf.read_now":
            if s.zone != "rail" and s.current is not None and not isinstance(s.current, SeriesEntry):
                self.open_comic(s.current.path)
        elif action == "shelf.view_next":
            s.step_view(1)
            self.refresh()
            self.toast(tr_var(VIEW_NAMES[s.view]))
        elif action == "shelf.sort":
            self._ask_sort()
        elif action == "shelf.mark":
            self._mark()
        elif action in ("shelf.filter_next", "shelf.filter_prev"):
            name = s.step_filter(1 if action == "shelf.filter_next" else -1)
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
        elif action in ("shelf.select", "shelf.select_all"):
            self._select(action == "shelf.select_all")
        elif action == "shelf.tag":
            self._ask_tags(self._targets())
        elif action == "shelf.favourite":
            self._favourite(self._targets())
        elif action == "shelf.filter_tags":
            self._ask_tag_filter()

    # --- settings read here
    def _sort(self) -> str:
        value = self.settings_store.get("comics_library.sort")
        return value if value in SORTS else "series"

    def _size(self) -> str:
        value = self.settings_store.get("comics_library.cover_size")
        return value if value in SIZES else "medium"

    def _page_rows(self) -> int:
        return max(1, getattr(self, "_rows_on_screen", 3) - 1)

    # --- reading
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

        self.push(ComicSheetLayer(entry, SheetActions(read, mark, lambda path: self.open_comic(path, grid=True), self._reveal,
                                                      lambda path: self._ask_tags([path]), lambda path: self._favourite([path])),
                                  self.covers.cache))

    def _reveal(self, path: str) -> None:
        problem = reveal_in_explorer(path, self._popen)
        if problem:
            self.toast(tr("Could not open the explorer: {reason}", reason=problem))

    def _back(self) -> None:
        """Esc on the shelf: clears a selection, then leaves a series page; nothing else (the shelf is the home of the app)."""
        if self.state.selected:
            self.state.selected.clear()
            return
        if not self.state.series:
            return
        name = self.state.leave_series()
        self.refresh()
        for i, e in enumerate(self.state.entries):
            if getattr(e, "heading", "") == name:
                self.state.cursor = i
                break

    # --- sorting and folders
    def _ask_sort(self) -> None:
        names = [tr_var(SORT_NAMES[s]) for s in SORTS]

        def chosen(i: int) -> None:
            self.settings_store.set("comics_library.sort", SORTS[i])
            self.state.show_view("library")
            self.refresh()

        self.push(choice_layer(tr("Order of the shelf"), [tr("The Library view is ordered by…")], names, chosen,
                               cancel_index=None, default=SORTS.index(self._sort())))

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

    # --- what the actions apply to
    def _select(self, everything: bool) -> None:
        s = self.state
        if s.zone == "rail" or not s.entries:
            return
        if everything:
            s.selected = {e.path for e in s.entries}
        elif s.current is not None:
            s.selected.symmetric_difference_update({s.current.path})
            s.move("nav.right")

    def _targets(self) -> list[str]:
        """The comics an action applies to: the selection, else the one under the focus; a series stands for its issues."""
        s = self.state
        picked = [e for e in s.entries if e.path in s.selected] or ([s.current] if s.current is not None and s.zone != "rail" else [])
        out: list[str] = []
        for e in picked:
            out += [i.path for i in self.catalogue.issues(e.name)] if isinstance(e, SeriesEntry) else [e.path]
        return out

    def _mark(self) -> None:
        paths = self._targets()
        if not paths:
            return
        entries = {e.path: e for e in self.catalogue.entries()}
        finished = any(entries[p].status != "finished" for p in paths if p in entries)
        for p in paths:
            self.catalogue.mark(p, finished)
        self.store.flush()
        self.state.selected.clear()
        self.refresh()
        self.toast(tr("Marked as read") if finished else tr("Marked as unread"))

    # --- tags and favourites
    def _ask_tags(self, paths: list[str]) -> None:
        cat = self.catalogue
        if not paths:
            return
        if not cat.has_tags:
            self.toast(tr("Tags are unavailable"))
            return
        if len(paths) == 1:
            prompt = tr("Tags: {tags}", tags=" ".join(cat.tags_of(paths[0])) or tr("none"))
        else:
            prompt = trn("{n} comic", "{n} comics", len(paths))

        def submit(value: str) -> str | None:
            add, remove = parse_tag_edits(value)
            cat.tag(paths, add, remove)
            self.state.selected.clear()
            self.refresh()
            self.toast(tr("Tags changed"))
            return None

        self.push(TextInputLayer(tr("Tags"), prompt, "", submit, select="end", complete=cat.complete,
                                 hint=tr("artist:mimo adds · -sci-fi removes · Tab completes")))

    def _favourite(self, paths: list[str]) -> None:
        on = self.catalogue.toggle_favourite(paths)
        if on is None:
            return
        self.state.selected.clear()
        self.refresh()
        self.toast(tr("Added to the favourites") if on else tr("Removed from the favourites"))

    def _ask_tag_filter(self) -> None:
        if not self.catalogue.has_tags:
            self.toast(tr("Tags are unavailable"))
            return

        def submit(value: str) -> str | None:
            self.state.tags = [t if t.endswith(":*") else normalize_tag(t) for t in value.replace(",", " ").split() if t.strip("#:")]
            self.state.cursor = self.state.scroll = 0
            self.refresh()
            return None

        self.push(TextInputLayer(tr("Show only the comics tagged"), tr("Tags, all of them: artist:mimo sci-fi · artist:* for any artist"),
                                 " ".join(self.state.tags), submit, select="end", complete=self.catalogue.complete,
                                 hint=tr("Enter applies · empty shows everything · Tab completes")))
