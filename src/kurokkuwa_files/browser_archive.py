"""The part of `BrowserState` that looks inside an archive (read-only). Pure: no Pygame."""
from __future__ import annotations

import os
from dataclasses import dataclass

from kurokkuwa_media.filekinds import kind_of
from .listing import Entry


@dataclass
class ArchiveSite:
    """The browser is looking inside an archive (read-only): `inner` is the folder shown, "" for the top."""
    archive: object            # archives.Archive
    file: str                  # the archive file on disk
    inner: str = ""


class ArchiveBrowsing:
    # --- inside an archive
    def _site_entries(self) -> list[Entry]:
        site = self.site
        out = []
        for m in site.archive.listdir(site.inner) or []:
            name = m.name.rsplit("/", 1)[-1]
            out.append(Entry(name, f"{site.file}!/{m.name}", m.is_dir, False, 0 if m.is_dir else m.size, m.mtime,
                             "dir" if m.is_dir else kind_of(name)))
        return out

    def enter_archive(self, archive, file: str) -> None:
        self.cancel_results()
        self.results, self.filter = None, ""
        if self.current:
            self._memory[self.path] = self.current.name
        self.site = ArchiveSite(archive, file)
        self._show_site_top()

    def _show_site_top(self, focus: str | None = None) -> None:
        self._invalidate()
        self.selected.clear()
        self._anchor = None
        self.cursor = self.top = 0
        if focus:
            self._place_cursor(focus)

    def leave_archive(self) -> None:
        site, self.site = self.site, None
        if site is not None:
            close = getattr(site.archive, "close", None)
            if close:
                close()
        self._invalidate()
        self.filter = ""
        self.reload()
        if site is not None:
            self.focus_name(os.path.basename(site.file))

    def crumbs_inside(self) -> tuple[str, ...]:
        return (os.path.basename(self.site.file), *[p for p in self.site.inner.split("/") if p]) if self.site else ()

    def _site_go(self, inner: str, focus: str | None = None) -> None:
        self.site.inner = inner
        self.filter = ""
        self._show_site_top(focus)
