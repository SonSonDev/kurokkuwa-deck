"""The built-in player: one layer over a playlist (the audio and video files of the folder, in the list's order).

`PlayerEngine` decodes and keeps the time; this layer owns the keys, the bars and the picture. Seeking restarts the decoders, so
keys and ball steps only move a *target* that is applied once they pause (a held key or a rolling ball stays smooth).
Drawing goes through the skin's viewer hooks."""
from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.painter import Painter

from .viewer_menu import PlayerMenu
from .media_preview import audio_preview, format_duration
from .player_engine import MediaInfo, PlayerEngine, probe_media
from .playback_progress import FLUSH_SECONDS, PlaybackProgress
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

SEEK_SETTLE = 0.25        # seconds without a seek key before the decoders restart at the target
VOLUME_STEP = 0.1
BARS_SECONDS = 3.0        # "auto" bars: how long they stay after a key
OVERLAY_SECONDS = 1.5     # how long a volume change stays on screen


class PlayerLayer(PlayerMenu):
    context = "player"
    wants_raw_keys = False

    def __init__(self, playlist: list[str], index: int, settings: Callable[[str], object], *, sink_factory: Callable | None = None,
                 popen: Callable = subprocess.Popen, now: Callable[[], float] = time.monotonic,
                 progress: PlaybackProgress | None = None):
        self.playlist, self.index, self.get = list(playlist), index, settings
        self.progress = progress                # where files were left (None: nothing remembered)
        self._saved_at = now()
        self._sink_factory, self._popen, self._now = sink_factory, popen, now
        self.engine: PlayerEngine | None = None
        self.info: MediaInfo | None = None
        self.error = ""
        self.note = ""                       # e.g. "No sound device"
        self.rows: list[tuple[str, str]] = []
        self.cover: tuple[int, int, bytes] | None = None
        self.show_info = False
        self._bars_manual: bool | None = None   # the bars key overrides the setting until the player closes
        self._bars_until = now() + BARS_SECONDS
        self.closed = False
        self.after_close: Callable[[], None] | None = None
        self.backgrounded = False            # closed on purpose but still playing: the explorer keeps it
        self.volume = 1.0
        self._muted = False
        self._seek_target: float | None = None
        self._seek_at = 0.0
        self._overlay: tuple[str, float] | None = None
        self._surface_key: tuple | None = None
        self._surface: pygame.Surface | None = None
        self._cover_surface: pygame.Surface | None = None
        self._token = 0
        self._open(self.index)

    # --- playlist
    @property
    def path(self) -> Path:
        return Path(self.playlist[self.index])

    def _open(self, index: int) -> None:
        self._release()
        self.index = index
        self._token += 1
        self._bars_until = self._now() + BARS_SECONDS
        self.error = self.note = ""
        self.rows, self.cover, self._cover_surface, self._surface_key, self._seek_target = [], None, None, None, None
        info = probe_media(self.path)
        self.info = info
        if info is None:
            self.error = tr("This file cannot be played")
            return
        sink = None
        if info.has_audio:
            try:
                sink = self._sink_factory() if self._sink_factory else _mixer_sink(int(self.get("playback.audio_buffer") or 4096))
            except Exception as exc:     # noqa: BLE001 - no sound card, busy device, any driver error: play the picture anyway
                log.warning("no sound: %r", exc)
                self.note = tr("No sound: {reason}", reason=str(exc) or type(exc).__name__)
        width = int(self.get("playback.video_size"))
        self.engine = PlayerEngine(self.path, info, sink, max_size=(width, width), fps=float(self.get("playback.video_fps")),
                                   popen=self._popen)
        self.engine.set_volume(0.0 if self._muted else self.volume)
        resume = self._resume_point(info)
        self.engine.start(resume)
        if resume:
            self._show(tr("Resumed at {time}", time=format_duration(resume)))
        self._load_details(info, self._token)

    def _load_details(self, info: MediaInfo, token: int) -> None:
        """The facts and the cover come from other ffmpeg calls: off the interface thread."""
        path = self.path
        rows = [(tr("Duration"), format_duration(info.duration))] if info.duration else []
        if info.has_video:
            rows.append((tr("Dimensions"), f"{info.width} × {info.height}"))
            self.rows = rows
            return

        def work() -> None:
            made = audio_preview(path, 512, True)
            if token == self._token and made is not None:
                self.rows, self.cover = made.info, made.image
        self.rows = rows
        threading.Thread(target=work, daemon=True, name="player-details").start()

    def _resume_point(self, info: MediaInfo) -> float:
        if self.progress is None or not self.get("playback.resume"):
            return 0.0
        return self.progress.resume_at(str(self.path), info.duration)

    def _remember(self) -> None:
        """Write down where this file is (forgotten when short, barely started or finished)."""
        if self.progress is not None and self.engine is not None and self.info is not None and self.get("playback.resume"):
            self.progress.record(str(self.path), self.position(), self.info.duration)

    def _release(self) -> None:
        if self.engine is not None:
            self._remember()
            if self.progress is not None:
                self.progress.flush()
            self.engine.close()
            self.engine = None

    def close(self) -> None:
        self.closed = True
        self._token += 1
        self._release()

    def step_track(self, step: int) -> bool:
        new = self.index + step
        if not 0 <= new < len(self.playlist):
            return False
        self._open(new)
        return True

    # --- the state seen by the interface
    @property
    def bars(self) -> bool:
        """Whether the title and progress bars are drawn: the setting (always, never, or only just after a key and when paused)."""
        if self._bars_manual is not None:
            return self._bars_manual
        mode = self.get("playback.bars") or "auto"
        if mode != "auto":
            return mode == "always"
        e = self.engine
        return bool(self.error) or e is None or not e.playing or self._now() < self._bars_until

    @property
    def live(self) -> bool:
        e = self.engine
        return (e is None or e.playing or self._seek_target is not None or e.frame() is None or self._overlay is not None
                or self._now() < self._bars_until)

    def position(self) -> float:
        if self._seek_target is not None:
            return self._seek_target
        return self.engine.position() if self.engine else 0.0

    # --- actions
    def handle(self, action: str) -> str | None:
        e = self.engine
        step = float(self.get("playback.seek_step"))
        self._bars_until = self._now() + BARS_SECONDS
        if action in ("player.close", "nav.cancel"):
            self.close()
            return CLOSE
        if action == "player.background":
            if self.engine is None or self.info is None or self.info.has_video or not self.info.has_audio:
                self._show(tr("Only sounds can play in the background"))
                return None
            self.backgrounded = self.closed = True
            return CLOSE
        if action == "player.next":
            self.step_track(1)
        elif action == "player.prev":
            if self.position() > 3 or not self.step_track(-1):   # like a music player: first rewind, then the previous file
                self._seek_to(0.0)
        elif action == "player.info":
            self.show_info = not self.show_info
        elif action == "player.fullscreen":
            self._bars_manual = not self.bars
        elif e is None:
            return None
        elif action == "player.toggle":
            if e.ended:
                self._seek_to(0.0)
                e.set_playing(True)
            else:
                e.toggle()
        elif action in ("player.back", "player.forward"):
            self._seek_to(self.position() + (step if action == "player.forward" else -step))
        elif action in ("player.back_big", "player.forward_big"):
            self._seek_to(self.position() + (6 * step if action == "player.forward_big" else -6 * step))
        elif action == "player.restart":
            self._seek_to(0.0)
        elif action in ("player.louder", "player.quieter"):
            self._muted = False
            self.volume = min(1.0, max(0.0, round(self.volume + (VOLUME_STEP if action == "player.louder" else -VOLUME_STEP), 2)))
            e.set_volume(self.volume)
            self._show(tr("Volume {percent} %", percent=round(self.volume * 100)))
        elif action == "player.mute":
            self._muted = not self._muted
            e.set_volume(0.0 if self._muted else self.volume)
            self._show(tr("Muted") if self._muted else tr("Volume {percent} %", percent=round(self.volume * 100)))
        return None

    def _show(self, text: str) -> None:
        self._overlay = (text, self._now() + OVERLAY_SECONDS)

    def _seek_to(self, to: float) -> None:
        if self.engine is None:
            return
        duration = self.info.duration if self.info else 0.0
        self._seek_target = min(max(0.0, to), max(0.0, duration - 0.2)) if duration else max(0.0, to)
        self._seek_at = self._now() + SEEK_SETTLE

    def background_label(self) -> str:
        """What the explorer's footer says while this layer plays in the background."""
        e = self.engine
        paused = e is not None and not e.playing and not e.ended
        duration = self.info.duration if self.info else 0.0
        clock = f"{format_duration(self.position())} / {format_duration(duration)}" if duration else format_duration(self.position())
        return f"{'⏸' if paused else '♪'} {self.path.name}  {clock}"

    def tick(self) -> None:
        self._tick()

    def _tick(self) -> None:
        """Called at every draw: apply a settled seek, go on to the next file when this one has ended."""
        e = self.engine
        now = self._now()
        if self._overlay and now > self._overlay[1]:
            self._overlay = None
        if e is None:
            return
        if now - self._saved_at >= FLUSH_SECONDS and e.playing:      # the device may lose power: keep the place fresh
            self._saved_at = now
            self._remember()
        if self._seek_target is not None and now >= self._seek_at:
            target, self._seek_target = self._seek_target, None
            e.seek(target)
        elif self._seek_target is None and e.ended and e.playing and self.get("playback.autoplay_next"):
            if not self.step_track(1):
                e.set_playing(False)

    # --- drawing
    def draw(self, p: Painter) -> None:
        self._tick()
        skin, m = p.skin, p.m
        pal = skin.palette
        p.fill(p.rect, (0, 0, 0) if sum(pal.bg) < 384 else pal.bg)
        bar_h = skin.viewer_bar_h(m)
        top = bar_h if self.bars else 0
        bottom = p.rect.h - (bar_h if self.bars else 0)
        view = pygame.Rect(0, top, p.rect.w, max(1, bottom - top))
        if self.error or self.engine is None:
            skin.paint_message(p, view, self.error or tr("Loading…"), self.path.name)
        elif self.info and self.info.has_video:
            self._draw_frame(p, view)
        else:
            self._draw_cover(p, view)
        if self.note and not self.error:
            p.text(self.note, "small", pal.dim, (view.centerx, view.bottom - m.px(10)), anchor="midbottom")
        duration = self.info.duration if self.info else 0.0
        if self.bars:
            state = tr("Paused") if self.engine is not None and not self.engine.playing and not self.engine.ended else ""
            if self._overlay:
                state = self._overlay[0]
            count = f"{self.index + 1} / {len(self.playlist)}" if len(self.playlist) > 1 else ""
            skin.paint_viewer_bar(p, pygame.Rect(0, 0, p.rect.w, bar_h), self.path.name, "   ·   ".join(x for x in (state, count) if x))
            clock = f"{format_duration(self.position())} / {format_duration(duration)}" if duration else format_duration(self.position())
            skin.paint_viewer_bar(p, pygame.Rect(0, p.rect.h - bar_h, p.rect.w, bar_h), self._hint(), clock, top=False)
            self._draw_progress(p, pygame.Rect(0, p.rect.h - bar_h - m.px(4), p.rect.w, m.px(4)), duration)
        if self.show_info and self.rows:
            width = min(p.rect.w // 3, m.px(150))
            skin.paint_viewer_info(p, pygame.Rect(p.rect.w - width, top, width, max(1, bottom - top)), tuple(self.rows))

    def _hint(self) -> str:
        return tr("? shortcuts")

    def _draw_progress(self, p: Painter, rect: pygame.Rect, duration: float) -> None:
        pal = p.skin.palette
        p.fill(rect, pal.line)
        if duration > 0:
            p.fill(pygame.Rect(rect.x, rect.y, int(rect.w * min(1.0, self.position() / duration)), rect.h), pal.accent)

    def _draw_frame(self, p: Painter, view: pygame.Rect) -> None:
        frame = self.engine.frame()
        if frame is None:
            p.skin.paint_message(p, view, tr("Loading…"), "")
            return
        w, h, data = frame
        scale = min(view.w / w, view.h / h)
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        key = (id(data), size)
        if key != self._surface_key:
            surface = pygame.image.frombuffer(data, (w, h), "RGB").convert()
            self._surface = surface if surface.get_size() == size else pygame.transform.scale(surface, size)
            self._surface_key = key
        p.surface.blit(self._surface, self._surface.get_rect(center=view.center))

    def _draw_cover(self, p: Painter, view: pygame.Rect) -> None:
        if self.cover is not None and self._cover_surface is None:
            w, h, data = self.cover
            self._cover_surface = pygame.image.frombuffer(data, (w, h), "RGBA").convert_alpha()
        if self._cover_surface is not None:
            cw, ch = self._cover_surface.get_size()
            scale = min(view.w * 0.7 / cw, view.h * 0.8 / ch)
            p.surface.blit(pygame.transform.smoothscale(self._cover_surface, (max(1, round(cw * scale)), max(1, round(ch * scale)))),
                           (view.centerx - round(cw * scale) // 2, view.centery - round(ch * scale) // 2))
            return
        title = next((v for k, v in self.rows if k == tr("Title")), self.path.stem)
        artist = next((v for k, v in self.rows if k == tr("Artist")), "")
        p.skin.paint_message(p, view, title, artist)


def _mixer_sink(device_buffer: int):
    from .player_audio import MixerSink
    return MixerSink(device_buffer)
