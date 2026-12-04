"""What the media screens offer in the Actions menu: only what does something at that moment. Pure apart from translation;
mixed into the viewers, the player, the picture wall and the page grid."""
from __future__ import annotations

from kurokkuwa_core.i18n import tr


class PictureMenu:
    def _hint(self) -> str:
        """The bottom bar says where to find the shortcuts."""
        return tr("? shortcuts")

    def _retry(self) -> list[str]:
        """Loading again is offered for a page that failed (the shortcut works at any time)."""
        page = self._page()
        return ["viewer.retry"] if page is not None and page.error else []

    def menu_sections(self) -> list[tuple[str, list[str]]]:
        """What the menu button offers over this viewer: only what does something now."""
        view = ["viewer.fullscreen", "viewer.info"] + self._retry()
        if self.on_edit and not self.source.pages_of_one_file:
            view.append("viewer.edit")
        return [(tr("Display"), view), (tr("Zoom"), ["viewer.zoom_fit", "viewer.zoom_width", "viewer.zoom_actual", "viewer.rotate"])]


class ComicMenu(PictureMenu):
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
        page = (["comic.pages"] if self.on_pages else []) + ["viewer.info"] + self._retry()
        return [(tr("Reading"), reading + ["viewer.fullscreen"]), (tr("Zoom"), zoom), (tr("Pages"), page)]


class PlayerMenu:
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        playing, sound, display = [], [], ["player.info", "player.fullscreen"]
        if self.engine is not None:
            playing = ["player.toggle", "player.restart", "player.back", "player.forward", "player.back_big", "player.forward_big"]
            if self.info is not None and self.info.has_audio:
                sound = ["player.louder", "player.quieter", "player.mute"]
                if not self.info.has_video:
                    sound.append("player.background")
        if self.index + 1 < len(self.playlist):
            playing.append("player.next")
        if self.index > 0:
            playing.append("player.prev")
        return [(tr("Playback"), playing), (tr("Sound"), sound), (tr("Display"), display)]


class GalleryMenu:
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        folders = ["gallery.folders"] if self.can_choose_folders else []
        if not self.layout.flat:
            return [(tr("Folders"), folders)]
        sizes = self.sizes_left()
        view = ["gallery.group"] + [a for a, possible in zip(("gallery.bigger", "gallery.smaller"), sizes) if possible]
        if len(self.layout.sections) > 1:
            view += ["gallery.next_section", "gallery.prev_section"]
        return [(tr("Pictures"), ["gallery.open", "gallery.select", "gallery.select_all"]),
                (tr("Organise"), ["gallery.favourite", "gallery.tag", "gallery.copy_to", "gallery.move_to"]),
                (tr("View"), view), (tr("Folders"), folders)]


class PageGridMenu:
    def menu_sections(self) -> list[tuple[str, list[str]]]:
        if self.busy:
            return []
        pages = ["pages.open", "pages.select", "pages.select_all", "pages.invert", "pages.to_end"]
        if self.can_remove():
            pages.append("pages.remove")
        view = [a for a, possible in zip(("pages.bigger", "pages.smaller"), self.sizes_left()) if possible]
        if self.failed_pages():
            pages.append("pages.retry")
        return [(tr("Pages"), pages), (tr("View"), view)]
