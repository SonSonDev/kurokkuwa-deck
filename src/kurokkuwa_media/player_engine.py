"""Playback of one audio or video file: ffmpeg decodes, this module paces and seeks. Pure: no Pygame.

Two ffmpeg processes read the file from the same start time: one writes raw video frames (already scaled to the size they
will be shown at), the other raw 16-bit stereo sound. A reader thread per stream fills a small bounded buffer, so the
decoders never run far ahead. The *clock* is the sound actually handed to the speakers (an `AudioSink`); a file without
sound uses the wall clock. `frame()` returns the newest video frame that is due. Seeking restarts both processes at the new
time; everything stale is recognised by a generation number and dropped.

The sink and the process launcher are injected so the logic is tested without a sound card and without ffmpeg.
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Protocol

from .media_preview import _number, probe_streams
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

RATE, CHANNELS = 44100, 2
BYTES_PER_SECOND = RATE * CHANNELS * 2
CHUNK_SECONDS = 0.1
DECODER_NICENESS = 10     # ffmpeg yields to the interface and the audio thread when the processors are all busy
FRAME_BUFFER = 6          # decoded video frames kept ahead of the clock


@dataclass(frozen=True)
class MediaInfo:
    duration: float
    width: int = 0
    height: int = 0
    fps: float = 0.0
    has_audio: bool = False
    has_video: bool = False


def probe_media(path: Path, run: Callable | None = None) -> MediaInfo | None:
    data = probe_streams(path, run)
    if data is None:
        return None
    video = next((s for s in data["streams"] if s.get("codec_type") == "video" and not _is_cover(s)), None)
    has_audio = any(s.get("codec_type") == "audio" for s in data["streams"])
    if video is None and not has_audio:
        return None
    duration = _number(data.get("format", {}).get("duration") or (video or {}).get("duration"))
    fps = 0.0
    if video:
        num, _, den = str(video.get("avg_frame_rate") or "0/1").partition("/")
        fps = _number(num) / _number(den or 1) if _number(den or 1) else 0.0
    return MediaInfo(duration, int(video["width"]) if video else 0, int(video["height"]) if video else 0, fps, has_audio, video is not None)


def _is_cover(stream: dict) -> bool:
    """An album cover is a video stream of one picture: it is not a film."""
    return bool((stream.get("disposition") or {}).get("attached_pic"))


def fit_size(width: int, height: int, max_width: int, max_height: int) -> tuple[int, int]:
    """The decoded size: the video's shape inside the limits, never enlarged, even numbers (ffmpeg wants them)."""
    scale = min(max_width / width, max_height / height, 1.0)
    return max(2, int(width * scale) // 2 * 2), max(2, int(height * scale) // 2 * 2)


class AudioSink(Protocol):
    def write(self, data: bytes, alive: Callable[[], bool]) -> None: ...   # blocks while full, gives up when `alive()` is False
    def played(self) -> float: ...        # seconds of sound that have started playing since the last flush
    def drained(self) -> bool: ...        # nothing left to play
    def pause(self) -> None: ...
    def resume(self) -> None: ...
    def flush(self) -> None: ...
    def set_volume(self, volume: float) -> None: ...
    def close(self) -> None: ...


class PlayerEngine:
    def __init__(self, path: Path, info: MediaInfo, sink: AudioSink | None, *, max_size: tuple[int, int] = (640, 360),
                 fps: float = 24.0, popen: Callable = subprocess.Popen, now: Callable[[], float] = time.monotonic):
        self.path, self.info, self.sink = Path(path), info, sink if info.has_audio else None
        self.fps = max(1.0, min(fps, info.fps or fps))
        self.size = fit_size(info.width, info.height, *max_size) if info.has_video else (0, 0)
        self._popen, self._now = popen, now
        self._lock = threading.Condition()
        self._generation = 0
        self._frames: deque[tuple[float, bytes]] = deque()
        self._shown: tuple[float, bytes] | None = None
        self._procs: list = []
        self._done = {"audio": True, "video": True}    # a stream with nothing to read counts as finished
        self._origin = 0.0                              # media time where the current pipelines started
        self._ref = now()                               # wall time of the last change of play state (no-sound clock)
        self._playing = False
        self._volume = 1.0
        self.error = ""

    # --- control
    def start(self, at: float = 0.0, playing: bool = True) -> None:
        self._playing = playing
        self._launch(max(0.0, at))

    def toggle(self) -> bool:
        self.set_playing(not self._playing)
        return self._playing

    def set_playing(self, playing: bool) -> None:
        if playing == self._playing:
            return
        if self.sink is None:
            self._origin, self._ref = self.position(), self._now()
        self._playing = playing
        if self.sink is not None:
            (self.sink.resume if playing else self.sink.pause)()

    @property
    def playing(self) -> bool:
        return self._playing

    def seek(self, to: float) -> None:
        limit = max(0.0, self.info.duration - 0.2) if self.info.duration else to
        self._launch(min(max(0.0, to), limit))

    def seek_by(self, delta: float) -> None:
        self.seek(self.position() + delta)

    @property
    def volume(self) -> float:
        return self._volume

    def set_volume(self, volume: float) -> float:
        self._volume = min(1.0, max(0.0, volume))
        if self.sink is not None:
            self.sink.set_volume(self._volume)
        return self._volume

    # --- reading the state
    def position(self) -> float:
        if self.sink is not None:
            pos = self._origin + self.sink.played()
        elif self._playing:
            pos = self._origin + (self._now() - self._ref)
        else:
            pos = self._origin
        return min(pos, self.info.duration) if self.info.duration else pos

    @property
    def ended(self) -> bool:
        with self._lock:
            if not all(self._done.values()):
                return False
            if self.sink is not None:
                return self.sink.drained()
            return not self._frames or self.position() >= self.info.duration - 0.05

    def frame(self) -> tuple[int, int, bytes] | None:
        """(width, height, RGB bytes) of the video frame due now, or None before the first one arrives."""
        pos = self.position()
        with self._lock:
            moved = False
            while self._frames and self._frames[0][0] <= pos + 0.02:
                self._shown = self._frames.popleft()
                moved = True
            if moved:
                self._lock.notify_all()
            elif self._shown is None and self._frames and not self._playing:
                self._shown = self._frames[0]        # paused at the start: show the first picture
            shown = self._shown
        return (self.size[0], self.size[1], shown[1]) if shown is not None else None

    # --- processes
    def _launch(self, at: float) -> None:
        self._stop_processes()
        with self._lock:
            self._generation += 1
            generation = self._generation
            self._frames.clear()
            self._shown = None
            self._origin, self._ref = at, self._now()
            self._done = {"audio": self.sink is None, "video": not self.info.has_video}
        if self.sink is not None:
            self.sink.flush()
            self.sink.set_volume(self._volume)
            (self.sink.resume if self._playing else self.sink.pause)()
        try:
            if self.info.has_video:
                self._spawn(self._video_cmd(at), self._read_video, generation, at)
            if self.sink is not None:
                self._spawn(self._audio_cmd(at), self._read_audio, generation, at)
        except OSError as exc:
            self.error = str(exc)
            with self._lock:
                self._done = {"audio": True, "video": True}

    def _spawn(self, cmd: list[str], reader: Callable, generation: int, at: float) -> None:
        proc = self._popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
        self._procs.append(proc)
        _lower_priority(proc)
        threading.Thread(target=reader, args=(proc, generation, at), daemon=True, name="player").start()

    def _base(self, at: float) -> list[str]:
        return ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{at:.3f}", "-i", str(self.path)]

    def _video_cmd(self, at: float) -> list[str]:
        w, h = self.size
        return [*self._base(at), "-an", "-sn", "-sws_flags", "fast_bilinear", "-vf", f"fps={self.fps:g},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "pipe:1"]

    def _audio_cmd(self, at: float) -> list[str]:
        return [*self._base(at), "-vn", "-sn", "-f", "s16le", "-acodec", "pcm_s16le", "-ar", str(RATE), "-ac", str(CHANNELS), "pipe:1"]

    def _alive(self, generation: int) -> bool:
        return generation == self._generation

    def _read_video(self, proc, generation: int, at: float) -> None:
        w, h = self.size
        size, n = w * h * 3, 0
        try:
            while self._alive(generation):
                data = proc.stdout.read(size)
                if len(data) < size:
                    break
                with self._lock:
                    while self._alive(generation) and len(self._frames) >= FRAME_BUFFER:
                        self._lock.wait(0.1)
                    if not self._alive(generation):
                        return
                    self._frames.append((at + n / self.fps, data))
                n += 1
        except (OSError, ValueError) as exc:
            log.debug("_read_video: ignored %s", exc)
        finally:
            self._finish("video", generation)

    def _read_audio(self, proc, generation: int, at: float) -> None:
        size = int(BYTES_PER_SECOND * CHUNK_SECONDS)
        try:
            while self._alive(generation):
                data = proc.stdout.read(size)
                if not data:
                    break
                self.sink.write(data, lambda: self._alive(generation))
        except (OSError, ValueError) as exc:
            log.debug("_read_audio: ignored %s", exc)
        finally:
            self._finish("audio", generation)

    def _finish(self, stream: str, generation: int) -> None:
        with self._lock:
            if self._alive(generation):
                self._done[stream] = True

    def _stop_processes(self) -> None:
        procs, self._procs = self._procs, []
        for proc in procs:
            try:
                proc.kill()
            except OSError as exc:
                log.debug("_stop_processes: ignored %s", exc)
        for proc in procs:                       # reap them without ever blocking the interface for long
            threading.Thread(target=_reap, args=(proc,), daemon=True).start()

    def close(self) -> None:
        with self._lock:
            self._generation += 1
            self._lock.notify_all()
        self._stop_processes()
        if self.sink is not None:
            self.sink.close()


def _lower_priority(proc) -> None:
    """Decoding is the heaviest work: it must never starve the sound, whose gaps are heard as crackling."""
    pid = getattr(proc, "pid", None)
    if isinstance(pid, int):
        try:
            os.setpriority(os.PRIO_PROCESS, pid, DECODER_NICENESS)
        except (OSError, AttributeError) as exc:
            log.debug("_lower_priority: ignored %s", exc)


def _reap(proc) -> None:
    """Wait for a killed process and close its pipe (without this every seek would leak a file descriptor)."""
    try:
        proc.wait(timeout=2)
    except (subprocess.TimeoutExpired, OSError) as exc:
        log.warning("_reap: the process did not end: %r", exc)
    try:
        proc.stdout.close()
    except (OSError, AttributeError) as exc:
        log.debug("_reap: ignored %r", exc)
