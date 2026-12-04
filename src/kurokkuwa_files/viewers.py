"""Which viewer opens a file, and how it is built. The explorer calls `viewer_for`; None means "use the system's application"."""
from __future__ import annotations

from pathlib import Path

from kurokkuwa_media.filekinds import kind_of
from kurokkuwa_media import media_preview
from kurokkuwa_media.comic_viewer import ComicViewerLayer
from kurokkuwa_media.comics import CbzSource, ReadingProgress
from kurokkuwa_media.playback_progress import PlaybackProgress
from kurokkuwa_media.image_viewer import ImageViewerLayer
from kurokkuwa_media.player_layer import PlayerLayer
from .text_viewer import TextViewerLayer
from kurokkuwa_media.viewing import FolderSource, PdfSource, pictures_of


def viewer_for(entry, entries, settings, on_edit=None, on_edit_image=None, put=None, progress=None, on_pages=None):
    """A layer for `entry` (an Entry) or None (`put` saves a setting changed from the viewer's own keys; `progress` is the store where books and films remember their place, None: nowhere). `entries` is what the list shows (the pictures around it become the slideshow)."""
    if not settings("explorer.builtin_viewers"):
        return None
    kind = kind_of(entry.name)
    if kind == "image":
        paths, index = pictures_of(entries, entry.path)
        if not paths:
            paths, index = [Path(entry.path)], 0
        return ImageViewerLayer(FolderSource(paths), index, settings, on_edit=on_edit_image)
    if kind in ("text", "markdown"):
        return TextViewerLayer(entry.path, settings, markdown=kind == "markdown", on_edit=on_edit)
    if kind in ("audio", "video") and settings("playback.enabled") and media_preview.tools_for(kind):
        playlist = [e.path for e in entries if not e.is_dir and kind_of(e.name) in ("audio", "video")]
        if entry.path in playlist:
            return PlayerLayer(playlist, playlist.index(entry.path), settings, progress=PlaybackProgress(progress) if progress else None)
    if kind == "pdf":
        src = PdfSource(Path(entry.path))
        if src.count:
            return ImageViewerLayer(src, 0, settings)
    if kind == "comic":
        comic = CbzSource(Path(entry.path))
        if comic.count:
            comic.default_mode = settings("comics.zoom")
            return ComicViewerLayer(comic, settings, ReadingProgress(progress) if progress else None, put, on_pages)
    return None
