"""The picture wall as a layer: thumbnails of every picture a source finds, in sections, with selection, favourites, tags,
copy/move to a folder, and the picture viewer on Enter. Drawing goes through the skin's gallery hooks."""
from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pygame

from kurokkuwa_core.i18n import N_, tr, tr_var, trn
from kurokkuwa_ui.dialogs import TextInputLayer
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.painter import Painter

from .viewer_menu import GalleryMenu
from . import gallery as model
from .image_viewer import ImageViewerLayer
from .thumbs import ThumbWorker, bucket_for
from .viewing import FolderSource

_SIZES = ("small", "medium", "large")
_GROUP_NAMES = {"day": N_("by day"), "month": N_("by month"), "folder": N_("by folder"), "none": N_("no sections")}
RAIL_MIN_UNITS = 840      # the section rail needs a wide screen


@dataclass
class GalleryServices:
    """What the gallery asks of the application, so it needs no other knowledge of it."""
    settings: Callable[[str], object]
    set_setting: Callable[[str, object], None]
    notify: Callable[[str], None]
    host: object                                          # push()
    worker: ThumbWorker
    is_favourite: Callable[[str], bool]
    favourite: Callable[[list[str]], None]
    tag: Callable[[list[str]], None]
    transfer: Callable[[str, list[str], str, Callable], None]   # (kind, paths, destination, then)
    complete: Callable[[str], str]                              # path completion for the destination dialog


class GalleryLayer(GalleryMenu):
    context = "gallery"
    wants_raw_keys = False

    def __init__(self, title: str, source, services: GalleryServices, start_dir: str, *,
                 make_source: Callable[[], object] | None = None, configure: Callable[[Callable[[], None]], object] | None = None):
        """`make_source()` starts a new scan of the folders now chosen; `configure(on_changed)` builds the screen where the
        user chooses them (`on_changed` runs when they changed). Without both, the wall shows one fixed place."""
        self.title, self.source, self.sv, self.start_dir = title, source, services, start_dir
        self.make_source, self.configure = make_source, configure
        self.closed = False
        self.after_close = None
        self.cursor = 0
        self.top = 0
        self.selected: set[str] = set()
        self.layout = model.Layout([], 1)
        self._count = -1
        self._grouping_seen = ""
        self._columns = 1
        self._drew_incomplete = True                      # nothing drawn yet
        self._removed: set[str] = set()
        self._surfaces: dict[str, pygame.Surface] = {}

    # --- data
    @property
    def can_choose_folders(self) -> bool:
        """Only the wall of the library folders (not the one over a folder of the explorer)."""
        return bool(self.configure and self.make_source)

    def sizes_left(self) -> tuple[bool, bool]:
        """Whether the tiles can get (bigger, smaller)."""
        i = _SIZES.index(self.sv.settings("gallery.size"))
        return i + 1 < len(_SIZES), i > 0

    def choose_folders(self) -> None:
        self.sv.host.push(self.configure(self.reload))

    def reload(self) -> None:
        """The chosen folders changed: scan them again from scratch."""
        self.source.cancel()
        self.source = self.make_source()
        self.layout = model.Layout([], 1)
        self.cursor = self.top = 0
        self.selected.clear()
        self._removed.clear()
        self._count = -1
        self._drew_incomplete = True

    @property
    def live(self) -> bool:
        # also while the last frame drawn was incomplete: the thumbnails may have arrived since, and without one more frame
        # a blank tile would stay blank until a key is pressed
        return self.source.running or self.sv.worker.pending() or self._drew_incomplete

    @property
    def loading(self) -> tuple[str, float | None] | None:
        """What is still loading, for the indicator: (text, fraction or None when unknown), or None when everything is in.
        Searching the folder comes first (no total yet), then the thumbnails of what is on screen and just around it."""
        if self.source.running:
            return tr("searching…"), None
        done, total = self.sv.worker.progress()
        if done < total:
            return tr("loading {done} / {total}", done=done, total=total), done / total
        return None

    def _grouping(self) -> str:
        return self.sv.settings("gallery.grouping")

    def _refresh(self, columns: int) -> None:
        snap = [e for e in self.source.snapshot() if e.path not in self._removed]
        grouping = self._grouping()
        if len(snap) == self._count and grouping == self._grouping_seen and columns == self._columns and self.layout.flat:
            return
        keep = self.layout.flat[self.cursor].path if self.layout.flat and self.cursor < len(self.layout.flat) else None
        # Pictures still arriving while the folder is scanned: a cursor on the first one stays on the first, even when newer
        # ones come in front of it (it would otherwise stay on a picture from the middle). A change of grouping or of
        # columns keeps the same picture instead.
        only_more_arrived = grouping == self._grouping_seen and columns == self._columns
        at_start = self.cursor == 0 and bool(self.layout.flat) and only_more_arrived
        self._count, self._grouping_seen, self._columns = len(snap), grouping, columns
        self.layout = model.Layout(model.group(model.to_items(snap), grouping), columns)
        paths = [i.path for i in self.layout.flat]
        if at_start:
            self.cursor = 0
        else:
            self.cursor = paths.index(keep) if keep in paths else min(self.cursor, max(0, len(paths) - 1))

    def _targets(self) -> list[str]:
        if self.selected:
            return [i.path for i in self.layout.flat if i.path in self.selected]
        return [self.layout.flat[self.cursor].path] if self.layout.flat else []

    # --- actions
    def handle(self, action: str) -> str | None:
        lay = self.layout
        if action == "nav.cancel":
            if self.selected:
                self.selected.clear()
                return None
            self.source.cancel()
            return CLOSE
        if action == "gallery.folders" and self.can_choose_folders:
            self.choose_folders()
            return None
        if not lay.flat:
            return None
        step = {"nav.left": "left", "nav.right": "right", "nav.up": "up", "nav.down": "down"}.get(action)
        if step:
            self.cursor = lay.move(self.cursor, step)
        elif action in ("nav.page_up", "nav.page_down"):
            for _ in range(self._page_rows()):
                self.cursor = lay.move(self.cursor, "up" if action == "nav.page_up" else "down")
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = len(lay) - 1
        elif action == "gallery.next_section":
            self.cursor = lay.section_start(self.cursor, 1)
        elif action == "gallery.prev_section":
            here = lay.section_start(self.cursor, 0)
            self.cursor = lay.section_start(self.cursor, -1) if self.cursor == here else here
        elif action == "gallery.open":
            self._open()
        elif action == "gallery.select":
            path = lay.flat[self.cursor].path
            self.selected.symmetric_difference_update({path})
            self.cursor = lay.move(self.cursor, "right")
        elif action == "gallery.select_all":
            self.selected = {i.path for i in lay.flat}
        elif action == "gallery.group":
            order = model.GROUPINGS
            new = order[(order.index(self._grouping()) + 1) % len(order)]
            self.sv.set_setting("gallery.grouping", new)
            self.sv.notify(tr_var(_GROUP_NAMES[new]))
        elif action in ("gallery.bigger", "gallery.smaller"):
            i = _SIZES.index(self.sv.settings("gallery.size")) + (1 if action == "gallery.bigger" else -1)
            self.sv.set_setting("gallery.size", _SIZES[min(max(i, 0), len(_SIZES) - 1)])
        elif action == "gallery.favourite":
            self.sv.favourite(self._targets())
        elif action == "gallery.tag":
            self.sv.tag(self._targets())
        elif action in ("gallery.copy_to", "gallery.move_to"):
            self._ask_destination("copy" if action == "gallery.copy_to" else "move")
        return None

    def _page_rows(self) -> int:
        return max(1, getattr(self, "_visible_tile_rows", 3) - 1)

    def _open(self) -> None:
        paths = [Path(i.path) for i in self.layout.flat]
        viewer = ImageViewerLayer(FolderSource(paths), self.cursor, self.sv.settings)
        viewer.after_close = lambda v=viewer: self._back_from(v)
        self.sv.host.push(viewer)

    def _back_from(self, viewer: ImageViewerLayer) -> None:
        self.cursor = min(viewer.index, max(0, len(self.layout) - 1))

    def _ask_destination(self, kind: str) -> None:
        targets = self._targets()
        if not targets:
            return

        def validate(value: str) -> str:
            return "" if not value or Path(os.path.expanduser(value)).is_dir() else tr("This folder does not exist")

        def submit(value: str) -> str | None:
            dest = os.path.abspath(os.path.expanduser(value))
            if not os.path.isdir(dest):
                return tr("This folder does not exist")
            self.sv.transfer(kind, targets, dest, self._after_transfer(kind, targets))
            return None

        title = tr("Copy to") if kind == "copy" else tr("Move to")
        self.sv.host.push(TextInputLayer(title, trn("Destination folder for {n} picture", "Destination folder for {n} pictures", len(targets)),
                                         self.start_dir.rstrip("/") + "/", submit, validate, select="end", complete=self.sv.complete,
                                         hint=tr("Tab completes, Enter confirms")))

    def _after_transfer(self, kind: str, targets: list[str]):
        def done(result) -> None:
            if kind == "move":
                gone = {str(s) for s, _ in result.done}
                self._removed |= gone
                self.selected -= gone
                self._count = -1
            else:
                self.selected.clear()
        return done

    # --- drawing
    def _tile_px(self, p: Painter) -> int:
        return p.m.px(p.skin.gallery_tile_u[self.sv.settings("gallery.size")])

    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        pal = skin.palette
        p.fill(p.rect, pal.bg)
        bar_h = skin.viewer_bar_h(m)
        rail_w = m.px(70) if m.width_u >= RAIL_MIN_UNITS and self._grouping() != "none" else 0
        area = pygame.Rect(0, bar_h, p.rect.w - rail_w, p.rect.h - 2 * bar_h)
        tile = self._tile_px(p)
        columns = max(1, area.w // tile)
        tile_w = area.w // columns
        self._refresh(columns)
        lay = self.layout
        head_h = skin.gallery_header_h(m)
        row_h = lambda row: head_h if row.kind == "header" else tile_w
        if lay.flat:
            self.top = lay.scroll_to(min(self.top, len(lay.rows) - 1), min(self.cursor, len(lay) - 1), row_h, area.h)
            rows = lay.visible_rows(self.top, row_h, area.h)
        else:
            rows = []
        self._visible_tile_rows = max(1, sum(1 for r in rows if lay.rows[r].kind == "tiles"))
        whole = self.sv.settings("gallery.shape") == "whole"
        bucket = bucket_for(tile_w)
        wanted = []
        y = area.y
        placements = []
        for r in rows:
            row = lay.rows[r]
            h = row_h(row)
            placements.append((row, y, h))
            if row.kind == "tiles":
                wanted.extend(lay.flat[i].path for i in range(row.first, row.first + row.count))
            y += h
        # what is on screen first, then a few rows each way, so scrolling finds them ready
        ahead = []
        if rows:
            for r in range(rows[-1] + 1, min(len(lay.rows), rows[-1] + 1 + 3)):
                if lay.rows[r].kind == "tiles":
                    ahead.extend(lay.flat[i].path for i in range(lay.rows[r].first, lay.rows[r].first + lay.rows[r].count))
            for r in range(max(0, rows[0] - 2), rows[0]):
                if lay.rows[r].kind == "tiles":
                    ahead.extend(lay.flat[i].path for i in range(lay.rows[r].first, lay.rows[r].first + lay.rows[r].count))
        self.sv.worker.want(wanted + ahead, bucket)
        self._drew_incomplete = self.source.running or self.sv.worker.pending()     # before the tiles are painted
        clip = p.surface.get_clip()
        p.surface.set_clip(area)
        for row, y, h in placements:
            if row.kind == "header":
                skin.paint_gallery_header(p, pygame.Rect(area.x, y, area.w, h), row.title, row.total)
                continue
            for c in range(row.count):
                idx = row.first + c
                item = lay.flat[idx]
                thumb = self.sv.worker.get(item.path)
                skin.paint_gallery_tile(p, pygame.Rect(area.x + c * tile_w, y, tile_w, h), self._surface(item.path, thumb), whole=whole,
                                        focused=idx == self.cursor, selected=item.path in self.selected,
                                        favourite=self.sv.is_favourite(item.path), failed=bool(thumb and thumb.error))
        p.surface.set_clip(clip)
        if lay.rows:
            first_visible = next((r for r in rows if lay.rows[r].kind == "tiles"), 0)
            visible_tiles = sum(lay.rows[r].count for r in rows if lay.rows[r].kind == "tiles")
            skin.paint_scrollbar(p, area, lay.rows[first_visible].first // columns if lay.rows else 0, max(1, visible_tiles // columns), max(1, -(-len(lay) // columns)))
        if rail_w and lay.sections:
            skin.paint_gallery_rail(p, pygame.Rect(p.rect.w - rail_w, area.y, rail_w, area.h), [s.title for s in lay.sections],
                                    lay.section_of(min(self.cursor, len(lay) - 1)))
        if not lay.flat:
            if self.source.running:
                skin.paint_message(p, area, tr("Looking for pictures…"), "")
            elif self.can_choose_folders and not getattr(self.source, "roots", True):
                skin.paint_message(p, area, tr("No folder to scan"), tr("Press the menu button (Y) to choose the folders"))
            else:
                skin.paint_message(p, area, tr("No pictures found"), "")
        self._bars(p, bar_h)

    def _surface(self, path: str, thumb) -> pygame.Surface | None:
        if thumb is None or thumb.error or not thumb.rgb:
            return None
        s = self._surfaces.get(path)
        if s is None or s.get_size() != thumb.size:
            if len(self._surfaces) > 800:
                self._surfaces.clear()
            s = self._surfaces[path] = pygame.image.frombuffer(thumb.rgb, thumb.size, "RGB").convert()
        return s

    def _bars(self, p: Painter, bar_h: int) -> None:
        skin = p.skin
        n = len(self.layout)
        right = trn("{n} picture", "{n} pictures", n) + (("   ·   " + tr("{n} selected", n=len(self.selected))) if self.selected else "")
        load = self.loading
        if load:
            right += "   ·   " + load[0]
        elif getattr(self.source, "truncated", False):
            right += "   ·   " + tr("limit reached")
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), self.title, right)
        if load:                                      # a thin line under the top bar: filled as the thumbnails come in
            skin.paint_load_line(p, pygame.Rect(0, bar_h, p.rect.w, max(2, p.m.px(2))), load[1], time.monotonic())
        cur = self.layout.flat[self.cursor].name if self.layout.flat and self.cursor < len(self.layout.flat) else ""
        skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h),
                              cur or (tr("Enter opens · Space selects · G groups · +/- size · F folders · Esc closes") if self.can_choose_folders
                                      else tr("Enter opens · Space selects · G groups · +/- size · F5 copies · F6 moves · Esc closes")), "", top=False)
