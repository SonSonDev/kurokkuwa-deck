"""The speakers: sound chunks from the engine are queued on one `pygame.mixer` channel.

`played()` counts the chunks that have started, so the clock is exact to one chunk (0.1 s), which is plenty to keep a video
in step. The mixer is opened when playback starts and closed with the sink, so the sound card is free for other programs
as soon as the player closes."""
from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable

import pygame

from .player_engine import CHANNELS, RATE
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

BUFFERED_CHUNKS = 6      # 0.6 s of sound waiting in front of the channel
DEFAULT_DEVICE_BUFFER = 4096   # samples held by the sound card driver (93 ms): 1024 crackled when the processor was busy


_open_lock = threading.Lock()
_channels_in_use: set[int] = set()    # the mixer is shared: a player and the music kept in the background may overlap briefly


class MixerSink:
    def __init__(self, device_buffer: int = DEFAULT_DEVICE_BUFFER) -> None:
        with _open_lock:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=RATE, size=-16, channels=CHANNELS, buffer=device_buffer)
            self._channel_id = next(i for i in range(pygame.mixer.get_num_channels() + 1) if i not in _channels_in_use)
            if self._channel_id >= pygame.mixer.get_num_channels():
                pygame.mixer.set_num_channels(self._channel_id + 1)
            _channels_in_use.add(self._channel_id)
        self._chan = pygame.mixer.Channel(self._channel_id)
        self._queue: queue.Queue[bytes] = queue.Queue(BUFFERED_CHUNKS)
        self._lock = threading.Lock()
        self._current: pygame.mixer.Sound | None = None
        self._next: pygame.mixer.Sound | None = None
        self._played = 0.0
        self._paused = False
        self._stop = threading.Event()
        self._volume = 1.0
        threading.Thread(target=self._pump, daemon=True, name="player-audio").start()

    # --- engine side
    def write(self, data: bytes, alive: Callable[[], bool]) -> None:
        while alive() and not self._stop.is_set():
            try:
                self._queue.put(data, timeout=0.1)
                return
            except queue.Full:
                continue

    def played(self) -> float:
        with self._lock:
            return self._played

    def drained(self) -> bool:
        with self._lock:
            return self._queue.empty() and self._current is None and self._next is None

    def pause(self) -> None:
        with self._lock:
            self._paused = True
            self._chan.pause()

    def resume(self) -> None:
        with self._lock:
            self._paused = False
            self._chan.unpause()

    def flush(self) -> None:
        with self._lock:
            self._chan.stop()
            self._current = self._next = None
            self._played = 0.0
            while True:
                try:
                    self._queue.get_nowait()
                except queue.Empty:
                    break

    def set_volume(self, volume: float) -> None:
        self._volume = volume
        self._chan.set_volume(volume)

    def close(self) -> None:
        self._stop.set()
        with self._lock:
            try:
                self._chan.stop()
            except pygame.error as exc:
                log.debug("close: ignored %s", exc)
        with _open_lock:
            _channels_in_use.discard(self._channel_id)
            if not _channels_in_use:          # the last one out frees the sound card
                try:
                    pygame.mixer.quit()
                except pygame.error as exc:
                    log.debug("close: ignored %s", exc)

    # --- the pump: keeps at most one sound queued behind the one playing
    def _pump(self) -> None:
        while not self._stop.is_set():
            try:
                self._pump_once()
            except pygame.error:              # mixer closed while closing: nothing left to feed
                return
            time.sleep(0.01)

    def _pump_once(self) -> None:
        with self._lock:
            if self._next is not None and self._chan.get_queue() is None:   # the queued chunk has started
                self._played += self._length(self._current)
                self._current, self._next = self._next, None
            if self._current is not None and not self._chan.get_busy() and not self._paused and self._next is None:
                self._played += self._length(self._current)                  # the last chunk ended
                self._current = None
            if self._next is None and not self._queue.empty():
                sound = pygame.mixer.Sound(buffer=self._queue.get_nowait())
                if self._current is None:
                    self._chan.play(sound)
                    self._chan.set_volume(self._volume)
                    if self._paused:
                        self._chan.pause()
                    self._current = sound
                else:
                    self._chan.queue(sound)
                    self._next = sound

    @staticmethod
    def _length(sound) -> float:
        return sound.get_length() if sound is not None else 0.0
