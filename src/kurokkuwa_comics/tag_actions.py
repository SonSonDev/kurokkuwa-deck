"""Managing tags from the Tags view: rename, merge into another, delete, change the colour of a namespace. Mixed into `App`.

Every change goes through the `Catalogue`; each asks first when it cannot be undone, and says what it touched."""
from __future__ import annotations

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media.library import normalize_tag
from kurokkuwa_ui.dialogs import TextInputLayer, choice_layer

from .tagbrowser import TagRow
from .tagpicker import _order

SLOTS = 8


class TagActions:
    def run_tag_action(self, action: str) -> None:
        b = self.state.browser
        if action in ("manage.rename", "manage.delete") and self.state.view == "collections":
            self.run_collection_action(action)               # the same two keys manage the collections
            return
        if action == "tags.dedupe":
            self._ask_dedupe()
            return
        if action == "tags.show":                              # Ctrl+Enter (Start): the choice is made, see what it finds
            if self.state.view == "tags" and self.state.is_list and b.show():
                self.state.zone = "grid"
                self.refresh()
            else:
                self.toast(tr("Choose a tag first"))
            return
        row = b.current
        if self.state.view != "tags" or row is None or not self.state.is_list:
            self.toast(tr("Open the Tags view first (V)") if action.startswith("tags.") else tr("Open the Tags or Collections view first (V)"))
            return
        if action == "tags.exclude":
            if not b.exclude():
                self.toast(tr("Only a tag, or all the tags of a namespace, can be left out"))
            return
        if row.kind in ("show", "clear"):
            self.toast(tr("Choose a tag first"))
            return
        if row.kind == "none":
            self.toast(tr("This row stands for the comics that have no tag here"))
            return
        {"manage.rename": self._ask_rename, "tags.merge": self._ask_merge, "manage.delete": self._ask_delete,
         "tags.colour": self._next_colour}[action](row)

    def _changed(self, text: str) -> None:
        self.refresh()
        self.toast(text)

    # --- rename: a tag, or a whole namespace
    def _ask_rename(self, row: TagRow) -> None:
        cat = self.catalogue
        space = self.state.browser.namespace_under_cursor
        if row.kind != "tag" and not space:
            self.toast(tr("The tags without a namespace are renamed one by one"))
            return
        old = row.name if row.kind == "tag" else space

        def submit(value: str) -> str | None:
            if row.kind == "tag":
                new = normalize_tag(value)
                if not new:
                    return tr("Type a name")
                if new.lower() != old.lower():
                    cat.rename_tag(old, new)
            else:
                new = normalize_tag(value + ":x").partition(":")[0]
                if not new or new == "x":
                    return tr("A namespace is a word, such as artist")
                if new != old:
                    if not cat.rename_namespace(old, new):
                        return tr("This cannot be done now")
                    if self.state.browser.space == old:               # inside it: stay inside under its new name
                        self.state.browser.space = new
            self._changed(tr("Renamed"))
            return None

        title = tr("Rename the tag") if row.kind == "tag" else tr("Rename the namespace")
        self.push(TextInputLayer(title, old, old, submit, select="end", max_len=40, hint=tr("An existing name merges the two")))

    # --- merge a tag into another
    def _ask_merge(self, row: TagRow) -> None:
        if row.kind != "tag":
            self.toast(tr("Choose a tag to merge"))
            return
        targets = sorted((n for g in self.state.browser.groups for n, _ in g.tags if n != row.name), key=_order)
        if not targets:
            self.toast(tr("There is no other tag"))
            return

        def chosen(i: int) -> None:
            self.catalogue.rename_tag(row.name, targets[i])
            self._changed(tr("Merged into {name}", name=targets[i]))

        self.push(choice_layer(tr("Merge into…"), [tr("“{name}” goes into the tag you choose", name=row.name)], targets, chosen,
                               cancel_index=None))

    # --- the tags that differ by a character only (mizuryu_kei, mizuryu-kei)
    def _ask_dedupe(self) -> None:
        pairs = self.state.browser.look_alikes() if self.state.view == "tags" and self.state.is_list else []
        if not pairs:
            self.toast(tr("No look-alike tags") if self.state.view == "tags" else tr("Open the Tags view first (V)"))
            return
        n = sum(len(old) for _, old in pairs)
        shown = [f"{old} → {keep}" for keep, olds in pairs[:3] for old in olds[:1]]
        lines = [trn("{n} tag goes into the look-alike that is used most:", "{n} tags go into the look-alike that is used most:", n),
                 *shown, *([tr("…")] if n > len(shown) else [])]

        def chosen(i: int) -> None:
            if i == 1:
                for keep, olds in pairs:
                    for old in olds:
                        self.catalogue.rename_tag(old, keep)
                self._changed(trn("Merged {n} tag", "Merged {n} tags", n))

        self.push(choice_layer(tr("Merge look-alike tags"), lines, [tr("Cancel"), tr("Merge")], chosen, cancel_index=0, default=0))

    # --- delete: a tag, or all the tags of a namespace
    def _ask_delete(self, row: TagRow) -> None:
        names = self.state.browser.tags_under_cursor()
        if not names:
            return
        n = row.comics if row.kind != "tag" else sum(1 for _ in names) and row.comics
        what = tr("the tag “{name}”", name=names[0]) if len(names) == 1 else trn("the {n} tags of this namespace", "the {n} tags of this namespace", len(names))
        lines = [tr("Delete {what}?", what=what), trn("It is taken off {n} comic.", "It is taken off {n} comics.", n)]

        def chosen(i: int) -> None:
            if i == 1:
                self.catalogue.delete_tags(names)
                self._changed(tr("Deleted"))

        self.push(choice_layer(tr("Delete tags"), lines, [tr("Cancel"), tr("Delete")], chosen, cancel_index=0, default=0))

    # --- the colour of a namespace
    def _next_colour(self, row: TagRow) -> None:
        space = self.state.browser.namespace_under_cursor
        if not space:
            self.toast(tr("The tags without a namespace have no colour"))
            return
        chosen = self.catalogue.colours().get(space.lower())
        new = 0 if chosen is None else (chosen + 1 if chosen < SLOTS - 1 else None)
        self.catalogue.set_colour(space, new)
        self._changed(tr("Colour {n}", n=new + 1) if new is not None else tr("Usual colour"))
