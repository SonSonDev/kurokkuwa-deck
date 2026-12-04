"""The picture editor: a layer with the picture on one side and a list of tools on the other.

Everything is non-destructive (`imageedit.EditSession`): tools add operations, Ctrl+Z / Ctrl+Y walk through them, and "Save a copy"
writes a new file next to the original. The tools are rows of a list: Up and Down choose, Left and Right change a value, Enter
applies. Crop and Hide a zone open a window on the picture: arrows move it, + and - resize it, A changes the shape (crop) or
the way it hides (hide), Enter applies, Esc cancels."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pygame
from PIL import Image

from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_ui.dialogs import choice_layer
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.metrics import scroll_to
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.views import MenuRow

from .screen_menus import ImageEditorMenu
from . import imageedit as ie
from .imageedit import EditSession, Op

SCALES = (25, 50, 75, 150, 200)
_ASPECT_NAMES = {"free": N_("free"), "square": N_("square"), "3:2": "3:2", "4:3": "4:3", "16:9": "16:9", "2:3": "2:3", "3:4": "3:4", "9:16": "9:16"}
_FILTER_NAMES = {"mono": N_("black and white"), "sepia": N_("sepia"), "blur": N_("soft focus"), "sharpen": N_("sharpen"), "invert": N_("negative")}
_MODE_NAMES = {"pixelate": N_("pixelate"), "black": N_("black box"), "blur": N_("blur")}
MOVE_STEP = 0.03
SIZE_STEP = 0.05


@dataclass
class EditorServices:
    notify: Callable[[str], None]
    host: object                                                    # push()
    run_job: Callable                                               # (title, work(ctx) -> OpResult, on_done)
    saved: Callable[[Path], None]                                   # a copy was written


TOOLS = (("rotate_left", N_("Rotate left")), ("rotate_right", N_("Rotate right")), ("flip_h", N_("Flip left-right")), ("flip_v", N_("Flip top-bottom")),
         ("crop", N_("Crop")), ("resize", N_("Resize")), ("brightness", N_("Brightness")), ("contrast", N_("Contrast")),
         ("colour", N_("Colour")), ("filter", N_("Filter")), ("hide", N_("Hide a zone")), ("location", N_("Remove the location")),
         ("save", N_("Save a copy")), ("undo", N_("Undo")), ("redo", N_("Redo")))


class ImageEditorLayer(ImageEditorMenu):
    context = "editor"
    wants_raw_keys = False
    live = False

    def __init__(self, path: str, services: EditorServices):
        self.path, self.sv = Path(path), services
        self.closed = False
        self.after_close = None
        self.error = ""
        try:
            with Image.open(path) as im:
                im.load()
                self.session = EditSession(im)
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            self.session = None
            self.error = str(exc) or type(exc).__name__
        self.cursor = 0
        self.top = 0
        self.scale_index = 1          # into SCALES (50 %)
        self.filter_index = 0
        self.region: dict | None = None     # {"tool": "crop"|"hide", "aspect": key|None, "size": f, "cx": f, "cy": f, "mode": str}
        self.saving = False
        self._version = 0
        self._shown: tuple | None = None
        self._surface: pygame.Surface | None = None

    # --- helpers
    def _changed(self) -> None:
        self._version += 1

    def _tool(self) -> str:
        return TOOLS[self.cursor][0]

    def _picture_size(self) -> tuple[int, int]:
        return self.session.preview().size if self.session else (1, 1)

    # --- actions
    def handle(self, action: str) -> str | None:
        if self.session is None:
            return CLOSE if action in ("nav.cancel", "editor.apply") else None
        if self.region is not None:
            return self._region_action(action)
        if action == "nav.cancel":
            return self._close()
        if action in ("nav.up", "nav.down"):
            self.cursor = min(max(self.cursor + (1 if action == "nav.down" else -1), 0), len(TOOLS) - 1)
        elif action in ("nav.first", "nav.last"):
            self.cursor = 0 if action == "nav.first" else len(TOOLS) - 1
        elif action in ("nav.left", "nav.right"):
            self._change(-1 if action == "nav.left" else 1)
        elif action == "editor.apply":
            self._apply()
        elif action == "editor.undo":
            self._undo()
        elif action == "editor.redo":
            self._redo()
        elif action == "editor.save":
            self._save()
        return None

    def _undo(self) -> None:
        if self.session.undo():
            self._changed()
        else:
            self.sv.notify(tr("Nothing to undo"))

    def _redo(self) -> None:
        if self.session.redo():
            self._changed()
        else:
            self.sv.notify(tr("Nothing to redo"))

    def _change(self, d: int) -> None:
        s, tool = self.session, self._tool()
        if tool in ("brightness", "contrast", "colour"):
            s.adjust(("brightness", "contrast", "colour").index(tool), 5 * d)
            self._changed()
        elif tool == "resize":
            self.scale_index = (self.scale_index + d) % len(SCALES)
        elif tool == "filter":
            self.filter_index = (self.filter_index + d) % len(ie.FILTERS)

    def _apply(self) -> None:
        s, tool = self.session, self._tool()
        if tool == "rotate_left":
            s.add(Op("rotate", 3))
        elif tool == "rotate_right":
            s.add(Op("rotate", 1))
        elif tool == "flip_h":
            s.add(Op("flip", "h"))
        elif tool == "flip_v":
            s.add(Op("flip", "v"))
        elif tool in ("crop", "hide"):
            self.region = {"tool": tool, "aspect": "free" if tool == "crop" else None, "size": 0.6 if tool == "hide" else 1.0,
                           "cx": 0.5, "cy": 0.5, "mode": "pixelate"}
            return
        elif tool == "resize":
            scale = SCALES[self.scale_index] / 100
            if ie.too_big(_Probe(s, scale)):
                self.sv.notify(tr("That would be too large"))
                return
            s.add(Op("resize", scale))
        elif tool == "filter":
            s.add(Op("filter", ie.FILTERS[self.filter_index]), merge=s.applied[-1:] != [] and s.applied[-1].kind == "filter")
        elif tool == "location":
            s.strip_location = not s.strip_location
            self.sv.notify(tr("The location will be removed") if s.strip_location else tr("The location will be kept"))
        elif tool == "save":
            self._save()
            return
        elif tool == "undo":
            self._undo()
            return
        elif tool == "redo":
            self._redo()
            return
        else:
            return
        self._changed()

    # --- the region tool (crop, hide)
    def _box(self) -> ie.Box:
        r = self.region
        aspect = ie.ASPECTS[r["aspect"]] if r["aspect"] else None
        return ie.window(aspect, r["size"], r["cx"], r["cy"], self._picture_size())

    def _region_action(self, action: str) -> str | None:
        r = self.region
        step = {"nav.left": (-MOVE_STEP, 0), "nav.right": (MOVE_STEP, 0), "nav.up": (0, -MOVE_STEP), "nav.down": (0, MOVE_STEP)}.get(action)
        if action == "nav.cancel":
            self.region = None
        elif step:
            l, t, rr, b = self._box()
            r["cx"], r["cy"] = (l + rr) / 2 + step[0], (t + b) / 2 + step[1]
            r["cx"], r["cy"] = min(max(r["cx"], 0.0), 1.0), min(max(r["cy"], 0.0), 1.0)
        elif action in ("editor.more", "editor.less"):
            r["size"] = min(1.0, max(0.05, r["size"] + (SIZE_STEP if action == "editor.more" else -SIZE_STEP)))
        elif action == "editor.cycle":
            if r["tool"] == "crop":
                keys = list(ie.ASPECTS)
                r["aspect"] = keys[(keys.index(r["aspect"]) + 1) % len(keys)]
            else:
                r["mode"] = ie.HIDE_MODES[(ie.HIDE_MODES.index(r["mode"]) + 1) % len(ie.HIDE_MODES)]
        elif action == "editor.apply":
            box = self._box()
            self.session.add(Op("crop", box) if r["tool"] == "crop" else Op("hide", box, mode=r["mode"]))
            self.region = None
            self._changed()
        return None

    # --- saving and leaving
    def _save(self) -> None:
        s = self.session
        if not s.changed:
            self.sv.notify(tr("Nothing to save yet"))
            return
        if self.saving:
            return
        self.saving = True
        source = self.path

        def work(ctx):
            from .fileops import OpResult, Progress
            ctx.progress(Progress(phase="copying", current=source.name))
            res = OpResult()
            try:
                dest = ie.save_copy(source, s)
                res.done.append((source, dest))
            except (OSError, ValueError) as exc:
                res.failed.append((source, getattr(exc, "strerror", None) or str(exc)))
            return res

        def done(res) -> None:
            self.saving = False
            if res.failed:
                self.sv.notify(tr("Could not save: {reason}", reason=res.failed[0][1]))
                return
            dest = res.done[0][1]
            self._saved_version = (len(s.applied), s.strip_location)
            self.sv.notify(tr("Saved as “{name}”", name=dest.name))
            self.sv.saved(dest)

        self.sv.run_job(tr("Saving the copy"), work, done)

    def _close(self) -> str | None:
        s = self.session
        if not s.changed or getattr(self, "_saved_version", None) == (len(s.applied), s.strip_location):
            return CLOSE

        def choose(i: int) -> None:
            if i == 0:
                self.closed = True

        self.sv.host.push(choice_layer(tr("Leave without saving?"), [tr("The changes will be lost; the original is untouched.")],
                                       [tr("Leave"), tr("Keep editing")], choose, cancel_index=1, default=1))
        return None

    # --- drawing
    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        pal = skin.palette
        p.fill(p.rect, pal.bg)
        bar_h = skin.viewer_bar_h(m)
        if self.session is None:
            skin.paint_message(p, pygame.Rect(0, bar_h, p.rect.w, p.rect.h - 2 * bar_h), tr("This picture cannot be edited"), self.error)
            skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), self.path.name, "")
            return
        side = p.rect.w >= p.rect.h
        panel_w = max(m.px(150), p.rect.w // 3) if side else p.rect.w
        panel_h = p.rect.h - 2 * bar_h if side else (p.rect.h - 2 * bar_h) * 2 // 5
        area = pygame.Rect(0, bar_h, p.rect.w - (panel_w if side else 0), p.rect.h - 2 * bar_h - (0 if side else panel_h))
        panel = pygame.Rect(p.rect.w - panel_w, bar_h, panel_w, panel_h) if side else pygame.Rect(0, area.bottom, p.rect.w, panel_h)
        self._draw_picture(p, area)
        self._draw_tools(p, panel)
        s = self.session
        w, h = s.size_now()
        left = self.path.name + ("  •" if s.changed else "")
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), left, f"{w} × {h}")
        skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h), self._hint(), "", top=False)

    def _hint(self) -> str:
        if self.region is not None:
            extra = tr_var(_ASPECT_NAMES[self.region["aspect"]]) if self.region["tool"] == "crop" else tr_var(_MODE_NAMES[self.region["mode"]])
            return tr("Arrows move · +/- size · A: {what} · Enter applies · Esc cancels", what=extra)
        return tr("Up/Down choose · Left/Right change · Enter applies · Ctrl+Z undoes · Ctrl+S saves · Esc closes")

    def _draw_picture(self, p: Painter, area: pygame.Rect) -> None:
        key = (self._version, id(self.session))
        if self._shown != key or self._surface is None:
            im = self.session.preview()
            self._surface = pygame.image.frombuffer(im.tobytes(), im.size, "RGB").convert()
            self._shown = key
        iw, ih = self._surface.get_size()
        room = area.inflate(-p.m.px(12), -p.m.px(12))
        scale = min(room.w / iw, room.h / ih)
        size = (max(1, round(iw * scale)), max(1, round(ih * scale)))
        dest = pygame.Rect((0, 0), size)
        dest.center = area.center
        p.surface.blit(pygame.transform.smoothscale(self._surface, size), dest)
        if self.region is not None:
            l, t, r, b = self._box()
            win = pygame.Rect(dest.x + round(l * dest.w), dest.y + round(t * dest.h), max(2, round((r - l) * dest.w)), max(2, round((b - t) * dest.h)))
            veil = pygame.Surface(dest.size, pygame.SRCALPHA)
            veil.fill((0, 0, 0, 150))
            veil.fill((0, 0, 0, 0), win.move(-dest.x, -dest.y))
            p.surface.blit(veil, dest)
            p.border(win, p.skin.palette.accent, 2)

    def _value(self, tool: str) -> str:
        s = self.session
        if tool in ("brightness", "contrast", "colour"):
            v = s.adjustment()[("brightness", "contrast", "colour").index(tool)]
            return f"{v:+d}" if v else "0"
        if tool == "resize":
            w, h = s.size_now()
            pct = SCALES[self.scale_index]
            return f"{pct} %  →  {round(w * pct / 100)} × {round(h * pct / 100)}"
        if tool == "filter":
            return tr_var(_FILTER_NAMES[ie.FILTERS[self.filter_index]])
        if tool == "location":
            return tr("removed") if s.strip_location else tr("kept")
        if tool == "undo":
            return str(len(s.applied)) if s.applied else ""
        if tool == "redo":
            return str(len(s.ops) - len(s.applied)) if len(s.ops) > len(s.applied) else ""
        return ""

    def _draw_tools(self, p: Painter, panel: pygame.Rect) -> None:
        skin = p.skin
        p.fill(panel, skin.palette.surface)
        p.vline(panel.x, panel.y, panel.bottom, skin.palette.line) if panel.h >= p.rect.h - 2 * skin.viewer_bar_h(p.m) - 2 else p.hline(panel.x, panel.right, panel.y, skin.palette.line)
        row_h = p.m.px(skin.layer_row_u)
        visible = max(1, panel.h // row_h)
        self.top = scroll_to(self.top, self.cursor, visible, len(TOOLS))
        for i in range(visible):
            idx = self.top + i
            if idx >= len(TOOLS):
                break
            tool, label = TOOLS[idx]
            skin.paint_menu_row(p, pygame.Rect(panel.x, panel.y + i * row_h, panel.w, row_h),
                                MenuRow(tr_var(label), self._value(tool), None, idx == self.cursor and self.region is None))
        skin.paint_scrollbar(p, panel, self.top, visible, len(TOOLS))


class _Probe:
    """Just enough of an EditSession to ask whether a resize would be too large."""

    def __init__(self, session: EditSession, scale: float):
        self._s, self._scale = session, scale

    def size_now(self) -> tuple[int, int]:
        w, h = self._s.size_now()
        return round(w * self._scale), round(h * self._scale)
