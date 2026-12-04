"""What the picture viewer and the comic reader offer: the menu button's entries, only what does something at that moment.
Pure apart from translation; mixed into the two layers."""
from __future__ import annotations

from kurokkuwa_core.i18n import tr


class PictureMenu:
    def _hint(self) -> str:
        """The bottom bar says where to find the shortcuts."""
        return tr("? shortcuts")

    def menu_sections(self) -> list[tuple[str, list[str]]]:
        """What the menu button offers over this viewer: only what does something now."""
        view = ["viewer.fullscreen", "viewer.info", "viewer.retry"]
        if self.on_edit and not self.source.pages_of_one_file:
            view.append("viewer.edit")
        return [(tr("Display"), view), (tr("Zoom"), ["viewer.zoom_fit", "viewer.zoom_width", "viewer.zoom_actual", "viewer.rotate"])]


class ComicMenu:
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        reading = ["comic.turn"]
        if not self.turned:                                   # the turned view has one page only
            reading.append("comic.layout")
        reading.append("comic.direction")
        if self.layout == "double":
            reading.append("comic.pairing")
        zoom = ["viewer.zoom_fit"]                            # in a strip the three fits are one, and nothing rotates
        if self.strip is None:
            zoom += ["viewer.zoom_width", "viewer.zoom_actual", "viewer.rotate"]
        page = (["comic.pages"] if self.on_pages else []) + ["viewer.info", "viewer.retry"]
        return [(tr("Reading"), reading + ["viewer.fullscreen"]), (tr("Zoom"), zoom), (tr("Pages"), page)]
