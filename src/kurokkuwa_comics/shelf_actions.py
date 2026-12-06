"""What the owner does on the shelf: move, read, mark, sort, filter, choose folders, select, tag, favourite. Mixed into `App`
(it uses the app's state, catalogue, store and layers), so that `app.py` keeps to the window, the loop and the drawing."""
from __future__ import annotations

import os

from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_media.library import normalize_tag
from kurokkuwa_media.pick import PickRequest
from kurokkuwa_media.pick_layer import PickWaitLayer
from kurokkuwa_media.folders_layer import folders_layer
from kurokkuwa_ui.dialogs import TextInputLayer, choice_layer

from .catalogue import SORTS
from .screen import VIEW_NAMES
from .tagpicker import TagPicker
from .sheet import ComicSheetLayer, SheetActions, reveal_in_explorer

SIZES = ("small", "medium", "large")
SORT_NAMES = {"title": N_("Title"), "added": N_("Recently added"), "read": N_("Recently read")}
FILTER_NAMES = {"all": N_("All"), "unread": N_("Unread"), "reading": N_("Reading"), "finished": N_("Finished")}


class ShelfActions:
    def run_shelf_action(self, action: str) -> None:
        s = self.state
        if s.grab is not None:
            self.run_grab_action(action)                     # a comic is being carried: only the arrows, A and B count
        elif action == "nav.cancel":
            self._back()
        elif action.startswith("nav."):
            if s.move(action, self._page_rows()):
                self.refresh()
        elif action == "shelf.open":
            self._open_current()
        elif action == "shelf.read_now":
            if s.zone != "rail" and s.current is not None:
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
        elif action == "shelf.undo_tags":
            self._undo_tags()
        elif action == "shelf.filter_tags":
            self._ask_tag_filter()
        elif action == "shelf.vault":
            self.ask_vault()
        elif action == "shelf.convert":
            self._convert_current()
        elif action in ("shelf.collect", "shelf.reorder"):
            self._ask_collect(self._targets()) if action == "shelf.collect" else self._start_reorder()
        elif action.startswith(("tags.", "manage.")):
            self.run_tag_action(action)

    # --- settings read here
    def _sort(self) -> str:
        value = self.settings_store.get("comics_library.sort")
        return value if value in SORTS else "title"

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
        if s.view == "collections" and s.collection is None:
            self._open_collection_row()
            return
        if s.view == "tags":
            selector = s.browser.open()                      # a namespace opens; a tag shows its comics on the shelf
            if selector:
                s.tags = [selector]
                s.show_view("library")
                self.refresh()
            return
        e = s.current
        if e is not None:
            if s.view == "continue" or not self.settings_store.get("comics_library.sheet"):
                self.open_comic(e.path)                   # « Continue reading » resumes at once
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
                                                      lambda path: self._ask_tags([path]), lambda path: self._favourite([path]),
                                                      lambda path: self._ask_collect([path]), self._ask_convert),
                                  self.covers.cache, self.catalogue.colours()))

    def _reveal(self, path: str) -> None:
        problem = reveal_in_explorer(path, self._popen)
        if problem:
            self.toast(tr("Could not open Files: {reason}", reason=problem))

    def _back(self) -> None:
        """B or Escape, the only way out: clear a selection first, then go up a level (Tags, a collection), then back to the menu."""
        s = self.state
        if s.selected:
            s.selected.clear()
        elif s.view == "tags" and s.browser.back():
            return
        elif s.view == "collections" and s.collection is not None:
            s.close_collection()
            self.refresh()
        else:
            s.leave_grid()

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

        self.push(folders_layer(self.folders, tr("Comics folders"), add, closed, self._folder_listed))

    def _folder_listed(self, path: str) -> bool:
        """Whether a folder may be named in the list now: the vault may have been opened or locked meanwhile (in the explorer
        that chose the folder, or in another app), so the gate is read again before it answers."""
        gate = self.catalogue.gate
        if gate.open != self.vault.unlocked():
            gate.reload()
        return gate.visible(path)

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
        """The comics an action applies to: the selection, else the one under the focus."""
        s = self.state
        picked = [e for e in s.entries if e.path in s.selected] or ([s.current] if s.current is not None and s.zone != "rail" else [])
        return [e.path for e in picked]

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
        if not paths:
            return
        if not self.catalogue.has_tags:
            self.toast(tr("Tags are unavailable"))
            return
        layer = TagPicker(self.catalogue, paths, self, self.refresh).layer()
        layer.after_close = self.state.selected.clear
        self.push(layer)

    def _undo_tags(self) -> None:
        if self.catalogue.undo_tags():
            self.refresh()
            self.toast(tr("The last tag change is undone"))
        else:
            self.toast(tr("No tag change to undo"))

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
