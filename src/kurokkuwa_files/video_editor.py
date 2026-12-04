"""The video editor: a form over a `VideoPlan` and a picture of the video at the start or the end, and "Make a copy" which runs
ffmpeg as a job with progress and cancel. Left/Right change a value (a time by one second, + and - by ten), Enter on the last
row starts. Nothing is written until then, and the original is never touched."""
from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pygame

from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.metrics import scroll_to
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.views import MenuRow

from .screen_menus import VideoEditorMenu
from . import videoedit as ve
from .fileops import OpResult, Progress
from .videoedit import VideoError, VideoPlan

ROWS = (("start", N_("Start")), ("end", N_("End")), ("sound", N_("Sound")), ("size", N_("Size")), ("speed", N_("Speed")),
        ("format", N_("Make")), ("go", N_("Make a copy")))
_FORMATS = ("video", "gif")
_FORMAT_NAMES = {"video": N_("a video"), "gif": N_("an animated GIF")}
_REASONS = {"missing_tool": N_("ffmpeg is not installed"), "unreadable": N_("This video cannot be read"),
            "failed": N_("ffmpeg could not make the copy"), "cancelled": N_("Cancelled")}


@dataclass
class VideoServices:
    notify: Callable[[str], None]
    run_job: Callable
    saved: Callable[[Path], None]
    settings: Callable[[str], object]


class FrameGrabber:
    """Takes one picture of the video at a time in a thread; the newest request wins, the UI polls `latest`."""

    def __init__(self, path: str, grab=ve.grab_frame):
        self.path, self._grab = path, grab
        self._want: float | None = None
        self.latest: tuple[float, tuple[int, int], bytes] | None = None
        self.failed = False
        self._lock = threading.Condition()
        self._stop = False
        self._thread = threading.Thread(target=self._work, daemon=True, name="frames")
        self._thread.start()

    def want(self, at: float) -> None:
        with self._lock:
            if self._want != at and not (self.latest and self.latest[0] == at):
                self._want = at
                self._lock.notify()

    def pending(self) -> bool:
        with self._lock:
            return self._want is not None

    def _work(self) -> None:
        while True:
            with self._lock:
                while self._want is None and not self._stop:
                    self._lock.wait(0.5)
                if self._stop:
                    return
                at, self._want = self._want, None
            result = self._grab(self.path, at)
            with self._lock:
                if result is None:
                    self.failed = True
                else:
                    self.latest, self.failed = (at, *result), False

    def stop(self) -> None:
        with self._lock:
            self._stop = True
            self._lock.notify()
        self._thread.join(2)


class VideoEditorLayer(VideoEditorMenu):
    context = "editor"
    wants_raw_keys = False

    def __init__(self, path: str, services: VideoServices, grabber: FrameGrabber | None = None):
        self.path, self.sv = Path(path), services
        self.closed = False
        self.after_close = None
        self.error = ""
        self.info = None
        self.cursor = 0
        self.top = 0
        self.plan = VideoPlan(encoder=str(services.settings("videoedit.encoder")), precise_trim=services.settings("videoedit.trim") == "precise")
        try:
            self.info = ve.probe(path)
        except VideoError as exc:
            self.error = tr_var(_REASONS.get(exc.reason, _REASONS["unreadable"]))
        self.grabber = grabber or (FrameGrabber(str(path)) if self.info else None)
        self._surface: pygame.Surface | None = None
        self._surface_at: float | None = None
        self.working = False
        self._volume_i = VOLUMES_INDEX
        self._height_i = 0
        self._speed_i = ve.SPEEDS.index(1.0)

    @property
    def live(self) -> bool:
        return bool(self.grabber and self.grabber.pending())

    def close(self) -> None:
        if self.grabber:
            self.grabber.stop()

    # --- the value of each row
    def _row_value(self, key: str) -> str:
        p, info = self.plan, self.info
        if key == "start":
            return ve.format_time(p.start)
        if key == "end":
            return ve.format_time(p.effective_end(info))
        if key == "sound":
            if not info.has_audio:
                return tr("no sound")
            return tr("muted") if p.volume == 0 else f"{p.volume} %"
        if key == "size":
            return tr("as it is") if not p.height or p.height >= info.height else f"{p.height}p"
        if key == "speed":
            return f"{p.speed:g}×"
        if key == "format":
            return tr_var(_FORMAT_NAMES["gif" if p.gif else "video"])
        if key == "go":
            return ve.format_time(p.result_duration(info)) if p.changed(info) else ""
        return ""

    # --- actions
    def handle(self, action: str) -> str | None:
        if self.info is None:
            if action in ("nav.cancel", "ui.confirm_dialog", "ui.confirm"):
                return CLOSE
            return None
        if self.working:
            return None
        key = ROWS[self.cursor][0]
        if action == "nav.cancel":
            self.close()
            return CLOSE
        if action in ("nav.up", "nav.down"):
            self.cursor = min(max(self.cursor + (1 if action == "nav.down" else -1), 0), len(ROWS) - 1)
        elif action in ("nav.first", "nav.last"):
            self.cursor = 0 if action == "nav.first" else len(ROWS) - 1
        elif action in ("nav.left", "nav.right"):
            self._change(key, -1 if action == "nav.left" else 1)
        elif action in ("editor.more", "editor.less") and key in ("start", "end"):
            self._change(key, 10 if action == "editor.more" else -10)
        elif action in ("editor.apply", "ui.confirm_dialog", "ui.confirm"):
            if key == "go":
                self._start()
            else:
                self._change(key, 1)
        return None

    def on_a_time(self) -> bool:
        """The focus is on the start or the end, which also move in larger steps."""
        return ROWS[self.cursor][0] in ("start", "end")

    def _change(self, key: str, d: int) -> None:
        p, info = self.plan, self.info
        if key == "start":
            p.start = min(max(0.0, p.start + d), max(0.0, p.effective_end(info) - 0.5))
        elif key == "end":
            p.end = min(info.duration, max(p.start + 0.5, p.effective_end(info) + d))
            if p.end >= info.duration - 0.01:
                p.end = None
        elif key == "sound" and info.has_audio:
            self._volume_i = min(max(self._volume_i + (1 if d > 0 else -1), 0), len(ve.VOLUMES) - 1)
            p.volume = ve.VOLUMES[self._volume_i]
        elif key == "size":
            self._height_i = (self._height_i + (1 if d > 0 else -1)) % len(ve.HEIGHTS)
            p.height = ve.HEIGHTS[self._height_i]
        elif key == "speed":
            self._speed_i = min(max(self._speed_i + (1 if d > 0 else -1), 0), len(ve.SPEEDS) - 1)
            p.speed = ve.SPEEDS[self._speed_i]
        elif key == "format":
            p.gif = not p.gif

    def _start(self) -> None:
        p, info, source = self.plan, self.info, self.path
        if not p.changed(info):
            self.sv.notify(tr("Nothing to change yet"))
            return
        self.working = True

        def work(ctx) -> OpResult:
            res = OpResult()
            try:
                dest = ve.make_copy(source, p, info=info, cancel=ctx.cancel, progress=lambda f: ctx.progress(Progress(phase="copying", current=source.name, percent=f)))
                res.done.append((source, dest))
            except VideoError as exc:
                if exc.reason == "cancelled":
                    res.cancelled = True
                else:
                    res.failed.append((source, tr_var(_REASONS.get(exc.reason, _REASONS["failed"])) + (f" ({exc.detail})" if exc.detail else "")))
            return res

        def done(res: OpResult) -> None:
            self.working = False
            if res.cancelled:
                self.sv.notify(tr("Cancelled"))
            elif res.failed:
                self.sv.notify(res.failed[0][1])
            else:
                dest = res.done[0][1]
                self.sv.notify(tr("Saved as “{name}”", name=dest.name))
                self.sv.saved(dest)

        self.sv.run_job(tr("Making the copy"), work, done)

    # --- drawing
    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        pal = skin.palette
        p.fill(p.rect, pal.bg)
        bar_h = skin.viewer_bar_h(m)
        skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), self.path.name, "")
        skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h),
                              tr("Up/Down choose · Left/Right change · +/- ten seconds · Enter on the last row makes the copy · Esc closes"), "", top=False)
        if self.info is None:
            skin.paint_message(p, pygame.Rect(0, bar_h, p.rect.w, p.rect.h - 2 * bar_h), tr("This video cannot be edited"), self.error)
            return
        side = p.rect.w >= p.rect.h
        panel_w = max(m.px(170), p.rect.w // 3) if side else p.rect.w
        panel_h = p.rect.h - 2 * bar_h if side else (p.rect.h - 2 * bar_h) * 3 // 5
        area = pygame.Rect(0, bar_h, p.rect.w - (panel_w if side else 0), p.rect.h - 2 * bar_h - (0 if side else panel_h))
        panel = pygame.Rect(p.rect.w - panel_w, bar_h, panel_w, panel_h) if side else pygame.Rect(0, area.bottom, p.rect.w, panel_h)
        self._draw_frame(p, area)
        p.fill(panel, pal.surface)
        row_h = m.px(skin.layer_row_u)
        visible = max(1, panel.h // row_h)
        self.top = scroll_to(self.top, self.cursor, visible, len(ROWS))
        for i in range(visible):
            idx = self.top + i
            if idx >= len(ROWS):
                break
            key, label = ROWS[idx]
            skin.paint_menu_row(p, pygame.Rect(panel.x, panel.y + i * row_h, panel.w, row_h),
                                MenuRow(tr_var(label), self._row_value(key), None, idx == self.cursor))

    def _frame_time(self) -> float:
        key = ROWS[self.cursor][0]
        if key == "end":
            return max(0.0, self.plan.effective_end(self.info) - 0.2)
        return self.plan.start

    def _draw_frame(self, p: Painter, area: pygame.Rect) -> None:
        at = self._frame_time()
        self.grabber.want(at)
        latest = self.grabber.latest
        if latest is not None and latest[0] != self._surface_at:
            _, size, rgb = latest
            self._surface = pygame.image.frombuffer(rgb, size, "RGB").convert()
            self._surface_at = latest[0]
        if self._surface is None:
            p.skin.paint_message(p, area, tr("Preparing a picture…") if not self.grabber.failed else tr("No picture available"), "")
            return
        iw, ih = self._surface.get_size()
        room = area.inflate(-p.m.px(12), -p.m.px(12))
        scale = min(room.w / iw, room.h / ih)
        size = (max(1, round(iw * scale)), max(1, round(ih * scale)))
        dest = pygame.Rect((0, 0), size)
        dest.center = area.center
        p.surface.blit(pygame.transform.smoothscale(self._surface, size), dest)
        p.text(ve.format_time(self._surface_at), "small", p.skin.palette.on_accent, (dest.x + p.m.px(4), dest.bottom - p.m.px(3)), anchor="bottomleft")


VOLUMES_INDEX = ve.VOLUMES.index(100)
