"""Scaling decoded pages to the size they are shown at, on a worker thread.

Scaling a whole page (a hundred milliseconds on the uConsole) must never happen on the thread that draws: a strip gliding at
sixty frames a second would stop for six of them each time a page comes into view. Pillow lets other threads run while it
resizes (Pygame does not), so the work is done here and the window's thread only picks up the result.
No Pygame: bytes in, bytes out."""
from __future__ import annotations

import threading
from collections import OrderedDict

from PIL import Image
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

Key = tuple          # whatever names a page and the size wanted, chosen by the caller


class Prescaler:
    def __init__(self, capacity: int = 6):
        self.capacity = max(1, capacity)
        self._done: OrderedDict[Key, bytes] = OrderedDict()
        self._queue: list[tuple] = []                                                   # the most recently asked for is done first
        self._asked: set[Key] = set()                                                   # queued, running or done: never asked twice
        self._failed: set[Key] = set()                                                  # could not be made: not asked again, not awaited
        self._busy = False
        self._stop = False
        self._cond = threading.Condition()
        self._thread: threading.Thread | None = None
        self.built = 0

    def request(self, key: Key, size_in: tuple[int, int], rgb: bytes, size_out: tuple[int, int], smooth: bool = True,
                crop: tuple[int, int, int, int] | None = None) -> None:
        """Ask for `rgb` (a picture of `size_in`), cut to `crop` (left, top, right, bottom) if given, scaled to `size_out`,
        smoothly or not; asking again for the same `key` (while it is queued, being done or kept) does nothing."""
        with self._cond:
            if self._stop or key in self._asked or key in self._failed:
                return
            self._asked.add(key)
            self._queue.append((key, size_in, rgb, size_out, smooth, crop))
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True, name="prescale")
                self._thread.start()
            self._cond.notify()

    def get(self, key: Key) -> bytes | None:
        """The scaled picture (RGB bytes of `size_out`), or None if it is not ready (or was forgotten)."""
        with self._cond:
            if key in self._done:
                self._done.move_to_end(key)
                return self._done[key]
        return None

    def forget_except(self, keys: set[Key]) -> None:
        """Drop what is not in `keys` (pages that have left the window), queued or done; they may be asked for again later."""
        with self._cond:
            self._queue = [job for job in self._queue if job[0] in keys]
            for key in [k for k in self._done if k not in keys]:
                del self._done[key]
            self._asked = {k for k in self._asked if k in keys or k in self._done}

    def pending(self, key: Key) -> bool:
        """Whether `key` has been asked for and is still to come (false once it is done, failed, or the worker was stopped)."""
        with self._cond:
            return not self._stop and key in self._asked and key not in self._done and key not in self._failed

    def wait_idle(self, timeout: float = 10.0) -> bool:
        """Block until everything asked for is done (for tests)."""
        with self._cond:
            return self._cond.wait_for(lambda: not self._queue and not self._busy, timeout)

    def stop(self) -> None:
        with self._cond:
            self._stop = True
            self._queue.clear()
            self._cond.notify_all()

    def _work(self) -> None:
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._queue or self._stop)
                if self._stop:
                    return
                key, size_in, rgb, size_out, smooth, crop = self._queue.pop()    # the newest request: the page about to appear
                self._busy = True
            try:
                if size_in == size_out and crop is None:
                    out = rgb
                else:
                    image = Image.frombytes("RGB", size_in, rgb)
                    if crop is not None:
                        image = image.crop(crop)
                    if image.size != size_out:
                        image = image.resize(size_out, Image.Resampling.BILINEAR if smooth else Image.Resampling.NEAREST)
                    out = image.tobytes()
            except Exception as exc:                                       # noqa: BLE001 - a bad page stays unscaled (drawn the slower way)
                log.debug("_work: %r", exc)
                out = None
            with self._cond:
                self._busy = False
                if out is None:
                    self._failed.add(key)
                    if len(self._failed) > 64:
                        self._failed.pop()
                elif key in self._asked:
                    self._done[key] = out
                    self.built += 1
                    while len(self._done) > self.capacity:
                        evicted, _ = self._done.popitem(last=False)
                        self._asked.discard(evicted)                       # it may be asked for again if it comes back
                self._cond.notify_all()
