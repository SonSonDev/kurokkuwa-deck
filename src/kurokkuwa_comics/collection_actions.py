"""Collections on the shelf: add comics to one, make a new one, rename or delete it, take comics out of it, and put them in the
order the owner wants (grab one with A, carry it with the arrows, drop it with A; B puts it back). Mixed into `App`."""
from __future__ import annotations

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_ui.dialogs import TextInputLayer, choice_layer


class CollectionActions:
    # --- adding to a collection
    def _ask_collect(self, paths: list[str]) -> None:
        cat = self.catalogue
        if not paths:
            return
        if not cat.has_tags:
            self.toast(tr("Collections are unavailable"))
            return
        rows = cat.collection_rows()
        options = [c.name for c in rows] + [tr("New collection…")]

        def chosen(i: int) -> None:
            if i < len(rows):
                self._collect(rows[i].id, rows[i].name, paths)
            else:
                self._ask_collection_name("", lambda name: self._collect(cat.create_collection(name), name, paths))

        self.push(choice_layer(tr("Add to a collection"), [trn("{n} comic", "{n} comics", len(paths))], options, chosen,
                               cancel_index=None))

    def _collect(self, collection_id: int | None, name: str, paths: list[str]) -> None:
        if collection_id is None:
            self.toast(tr("Could not make the collection"))
            return
        added = self.catalogue.add_to_collection(collection_id, paths)
        self.state.selected.clear()
        self.refresh()
        self.toast(trn("{n} comic added to “{name}”", "{n} comics added to “{name}”", added, name=name) if added else
                   tr("Already in “{name}”", name=name))

    def _ask_collection_name(self, current: str, done) -> None:
        def submit(value: str) -> str | None:
            name = " ".join(value.split())
            if not name:
                return tr("Type a name")
            if any(c.name.lower() == name.lower() and c.name != current for c in self.catalogue.collection_rows()):
                return tr("A collection has this name already")
            done(name)
            return None

        self.push(TextInputLayer(tr("Collection"), tr("Its name"), current, submit, select="end", max_len=40))

    # --- the collections list, and inside one
    def _open_collection_row(self) -> None:
        row = self.state.clist.current
        if row is None:
            return
        if row.kind == "new":
            self._ask_collection_name("", self._make_collection)
        else:
            self.state.open_collection(row.id, row.name)
            self.refresh()

    def _make_collection(self, name: str) -> None:
        if self.catalogue.create_collection(name) is None:
            self.toast(tr("Could not make the collection"))
            return
        self.refresh()
        self.toast(tr("Collection made"))

    def run_collection_action(self, action: str) -> None:
        """Rename or delete (a collection from the list; inside one, delete takes the comics out of it)."""
        s = self.state
        if s.collection is None:
            row = s.clist.current
            if row is None or row.kind != "collection":
                return
            cid, name = row.id, row.name
        else:
            cid, name = s.collection, s.collection_name
        if action == "manage.rename":
            self._ask_collection_name(name, lambda new: self._rename_collection(cid, new))
        elif s.collection is not None:
            self._take_out(cid, self._targets())
        else:
            lines = [tr("Delete the collection “{name}”?", name=name), tr("The comics themselves stay in the library.")]
            self.push(choice_layer(tr("Delete a collection"), lines, [tr("Cancel"), tr("Delete")],
                                   lambda i: self._delete_collection(cid) if i == 1 else None, cancel_index=0, default=0))

    def _rename_collection(self, cid: int, name: str) -> None:
        if not self.catalogue.rename_collection(cid, name):
            self.toast(tr("A collection has this name already"))
            return
        if self.state.collection == cid:
            self.state.collection_name = name
        self.refresh()
        self.toast(tr("Renamed"))

    def _delete_collection(self, cid: int) -> None:
        self.catalogue.delete_collection(cid)
        self.refresh()
        self.toast(tr("Deleted"))

    def _take_out(self, cid: int, paths: list[str]) -> None:
        if not paths:
            return
        self.catalogue.remove_from_collection(cid, paths)
        self.state.selected.clear()
        self.refresh()
        self.toast(trn("{n} comic taken out", "{n} comics taken out", len(paths)))

    # --- the order inside a collection
    def _start_reorder(self) -> None:
        s = self.state
        if s.reorder_scope() is None or s.zone != "grid" or s.current is None:
            self.toast(tr("Reorder inside a collection, or on the comics of one tag (the whole list, no other filter)"))
            return
        s.grab = s.current.path
        self.toast(tr("Carry it with the arrows  ·  A drops it  ·  B puts it back"))

    def run_grab_action(self, action: str) -> None:
        """While a comic is carried: the arrows move it, A drops it (the order is written), B puts it back."""
        s = self.state
        if action == "shelf.open":
            kind, which = s.reorder_scope() or (None, None)
            if kind == "collection":
                self.catalogue.reorder_collection(which, [e.path for e in s.entries])
            elif kind == "tag":
                self.catalogue.reorder_tag(which, [e.path for e in s.entries])
            s.grab = None
            self.refresh()
            self.toast(tr("Placed"))
        elif action == "nav.cancel":
            s.grab = None
            self.refresh()                                    # the order in the database was never touched
        elif action.startswith("nav."):
            s.reorder_move(action)
