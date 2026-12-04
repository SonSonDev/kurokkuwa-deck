"""The sheet of one comic: its cover, what is known about it, and what can be done with it (read, start over, mark, pages,
show in the explorer). A modal layer drawn through the skin's panel and menu rows; the app gives it the actions as callbacks,
so it knows nothing of the library. The cover is read in a worker thread (a bigger one than the shelf's)."""
from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass

import pygame

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_media import tagging
from kurokkuwa_media.comic_convert import can_convert
from kurokkuwa_core.worker import Worker
from kurokkuwa_media.thumbs import Thumb, ThumbCache
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.views import MenuRow

from .catalogue import Entry

COVER_BUCKET = 384


@dataclass
class SheetActions:
    """What the sheet can ask of the app."""
    read: Callable[[str, bool], None]            # (path, start over)
    mark: Callable[[str, bool], None]            # (path, finished)
    pages: Callable[[str], None]
    reveal: Callable[[str], None]
    tags: Callable[[str], None]
    favourite: Callable[[str], None]
    collect: Callable[[str], None]
    convert: Callable[[str], None]


def reveal_in_explorer(path: str, popen: Callable) -> str:
    """Show the file in the explorer, a second window (the files are its business, not the library's). Returns the problem, if any."""
    env = {k: v for k, v in os.environ.items() if not k.endswith("_WMCLASS")}
    try:
        popen([sys.executable, "-m", "kurokkuwa_explorer", "--select", path], env=env, start_new_session=True)
    except OSError as exc:
        return exc.strerror or str(exc)
    return ""


def rows_for(e: Entry) -> list[tuple[str, str]]:
    """(id, label) of the actions offered for this comic, the most likely first."""
    out = [("read", tr("Continue reading") if e.status == "reading" else tr("Read"))]
    if e.status != "new":
        out.append(("restart", tr("Start over")))
    out.append(("unread", tr("Mark as unread")) if e.status == "finished" else ("finished", tr("Mark as read")))
    out += [("tags", tr("Tags…")),
            ("favourite", tr("Remove from the favourites") if e.favourite else tr("Add to the favourites")),
            ("collect", tr("Add to a collection…")), ("pages", tr("All the pages…"))]
    if can_convert(e.path):
        out.append(("convert", tr("Convert to CBZ…")))
    out.append(("reveal", tr("Show in the explorer")))
    return out


def facts_for(e: Entry) -> list[str]:
    """Plain lines under the title: pages, how far the reader got, the tags."""
    lines = []
    if e.pages:
        lines.append(trn("{n} page", "{n} pages", e.pages))
    if e.status == "finished":
        lines.append(tr("Finished"))
    elif e.status == "reading":
        lines.append(tr("Reading: {percent}%", percent=round(e.fraction * 100)))
    else:
        lines.append(tr("Not read yet"))
    return lines


def tag_groups(e: Entry) -> list[tuple[str, str]]:
    """(namespace, "value, value") for each namespace of the comic's tags; the plain tags last with an empty namespace."""
    return [(space, ", ".join(values)) for space, values in tagging.grouped(list(e.tags))]


class ComicSheetLayer:
    context = "dialog"
    wants_raw_keys = False

    def __init__(self, entry: Entry, actions: SheetActions, covers: ThumbCache, colours: dict[str, int] | None = None):
        self.entry, self.actions, self.covers, self.colours = entry, actions, covers, colours or {}
        self.rows = rows_for(entry)
        self.cursor = 0
        self.closed = False
        self.after_close: Callable[[], None] | None = None
        self._cover: pygame.Surface | None = None
        self._failed = False
        self._worker = Worker("comic-sheet-cover")
        self._worker.submit(self._load, self._loaded)

    # --- the cover
    def _load(self) -> Thumb:
        return self.covers.get(self.entry.path, COVER_BUCKET) or self.covers.make(self.entry.path, COVER_BUCKET)

    def _loaded(self, thumb: Thumb | None, error: Exception | None) -> None:
        if error is not None or thumb is None or thumb.error or not thumb.rgb:
            self._failed = True
        else:
            self._cover = pygame.image.frombuffer(thumb.rgb, thumb.size, "RGB").convert()

    @property
    def live(self) -> bool:
        return self._worker.pending > 0

    # --- input
    def handle(self, action: str) -> str | None:
        n = len(self.rows)
        if action == "nav.up":
            self.cursor = max(0, self.cursor - 1)
        elif action == "nav.down":
            self.cursor = min(n - 1, self.cursor + 1)
        elif action in ("nav.first", "nav.page_up"):
            self.cursor = 0
        elif action in ("nav.last", "nav.page_down"):
            self.cursor = n - 1
        elif action == "nav.cancel":
            return self._leave()
        elif action in ("ui.confirm_dialog", "ui.confirm"):
            self._run(self.rows[self.cursor][0])
            return self._leave()
        return None

    def _leave(self) -> str:
        self._worker.stop()
        return CLOSE

    def _run(self, row_id: str) -> None:
        path = self.entry.path
        if row_id in ("read", "restart"):
            self.actions.read(path, row_id == "restart")
        elif row_id in ("finished", "unread"):
            self.actions.mark(path, row_id == "finished")
        elif row_id == "pages":
            self.actions.pages(path)
        elif row_id == "reveal":
            self.actions.reveal(path)
        elif row_id == "tags":
            self.actions.tags(path)
        elif row_id == "favourite":
            self.actions.favourite(path)
        elif row_id == "collect":
            self.actions.collect(path)
        elif row_id == "convert":
            self.actions.convert(path)

    # --- drawing
    def draw(self, p: Painter) -> None:
        self._worker.poll()
        skin, m = p.skin, p.m
        margin = m.px(skin.margin_u)
        w = min(m.width - 2 * margin, m.px(620))
        panel = pygame.Rect((m.width - w) // 2, margin, w, m.height - 2 * margin)
        p.veil(skin.palette.bg)
        content = skin.paint_panel(p, panel, self.entry.title)
        pad = m.px(skin.margin_u)
        landscape = content.w >= content.h
        if landscape:
            cover_box = pygame.Rect(content.x + pad // 2, content.y + pad // 2, int(content.w * 0.38), content.h - pad)
            side = pygame.Rect(cover_box.right + pad, content.y + pad // 2, content.right - cover_box.right - 2 * pad, content.h - pad)
        else:
            cover_box = pygame.Rect(content.x + pad // 2, content.y + pad // 2, content.w - pad, int(content.h * 0.26))
            side = pygame.Rect(content.x + pad // 2, cover_box.bottom + pad // 2, content.w - pad, content.bottom - cover_box.bottom - pad)
        self._paint_cover(p, cover_box)
        y = side.y
        for line in p.wrap(os.path.basename(self.entry.path), "small", side.w, 2):        # the whole file name, as it is on the disk
            p.text(line, "small", skin.palette.dim, (side.x, y))
            y += p.line_h("small")
        y += m.px(4)
        for line in facts_for(self.entry):
            p.text(line, "body", skin.palette.text, (side.x, y), max_w=side.w, mode="middle")
            y += p.line_h("body") + m.px(2)
        for space, values in tag_groups(self.entry):
            x = side.x
            if space:
                x = p.text(space + ":", "body", skin.tag_colour(tagging.namespace_slot(space, self.colours)), (x, y), bold=True).right + m.px(6)
            p.text(values, "body", skin.palette.text, (x, y), max_w=max(1, side.right - x), mode="middle")
            y += p.line_h("body") + m.px(2)
        y += pad // 2
        row_h = m.px(skin.layer_row_u)
        for i, (_, label) in enumerate(self.rows):
            if y + row_h > side.bottom:
                break
            skin.paint_menu_row(p, pygame.Rect(side.x, y, side.w, row_h), MenuRow(label, focused=i == self.cursor))
            y += row_h

    def _paint_cover(self, p: Painter, box: pygame.Rect) -> None:
        pal = p.skin.palette
        p.fill(box, pal.surface_alt)
        if self._cover is None:
            p.text("?" if self._failed else "…", "title", pal.dim, box.center, anchor="center")
            return
        iw, ih = self._cover.get_size()
        scale = min(box.w / iw, box.h / ih)
        size = (max(1, round(iw * scale)), max(1, round(ih * scale)))
        dest = pygame.Rect((0, 0), size)
        dest.center = box.center
        p.surface.blit(pygame.transform.smoothscale(self._cover, size), dest)
