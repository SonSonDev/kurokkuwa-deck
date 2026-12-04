"""What the explorer's other screens offer in the Actions menu: only what does something at that moment. Pure apart from
translation (see kurokkuwa_ui.layerstack: `menu_sections`)."""
from __future__ import annotations

from kurokkuwa_core.i18n import tr


class TextViewerMenu:
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        editable = self.on_edit and not self.file.binary and not self.file.truncated
        return [(tr("Text"), (["reader.edit"] if editable else []) + ["reader.wrap"])]


class ImageEditorMenu:
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        s = self.session
        if s is None:
            return []
        if self.region is not None:                                  # placing a crop or a hidden area
            return [(tr("Area"), ["editor.apply", "editor.cycle", "editor.more", "editor.less"])]
        history = (["editor.undo"] if s.can_undo else []) + (["editor.redo"] if s.can_redo else [])
        return [(tr("Picture"), ["editor.apply"] + history + (["editor.save"] if s.changed else []))]


class VideoEditorMenu:
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        if self.info is None or self.working:
            return []
        steps = ["editor.more", "editor.less"] if self.on_a_time() else []
        return [(tr("Video"), ["editor.apply"] + steps)]


def trash_menu(entries: list) -> list[tuple[str, list[str]]]:
    return [(tr("Trash"), ["trash.restore", "trash.purge", "trash.empty"] if entries else [])]


def places_menu(place) -> list[tuple[str, list[str]]]:
    """``place``: the one under the focus, None when the list is empty."""
    if place is None:
        return []
    return [(tr("Places"), ["places.open"] + (["places.eject"] if place.ejectable else []))]


def duplicates_menu(groups: list) -> list[tuple[str, list[str]]]:
    return [(tr("Duplicates"), ["dupes.open", "dupes.keep_oldest", "dupes.keep_newest"] if groups else [])]
