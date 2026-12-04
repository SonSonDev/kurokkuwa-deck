"""Read the trackball straight from its input device (evdev), in a thread, so the movement never saturates at the screen edge.

The device is found by what it can do (relative X and Y plus a left button, no absolute axes), not by name, so this works
on any uConsole firmware. Reading needs the user to be in the `input` group (they are). Nothing here grabs the device: the
pointer, the clicks and the gamepad service keep working as before. `drain()` hands the movements to the application, which
must only use them while its window has the focus.
"""
from __future__ import annotations

import os
import queue
import select
import threading
import time

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)


class TrackballReader:
    def __init__(self, evdev_module=None, device_path: str | None = None):
        self._evdev = evdev_module
        self._path = device_path or os.environ.get("KUROKKUWA_TRACKBALL_DEVICE")
        self.status = tr("not started")
        self.device_name = ""
        self._q: queue.Queue = queue.Queue(maxsize=4096)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._wake_r, self._wake_w = os.pipe()

    # --- finding the device
    def _find(self):
        ev = self._evdev
        paths = [self._path] if self._path else ev.list_devices()
        for path in paths:
            try:
                dev = ev.InputDevice(path)
                caps = dev.capabilities()
            except (OSError, PermissionError) as exc:
                log.debug("_find: ignored %s", exc)
                continue
            rel, key = caps.get(ev.ecodes.EV_REL, []), caps.get(ev.ecodes.EV_KEY, [])
            if (ev.ecodes.REL_X in rel and ev.ecodes.REL_Y in rel and ev.ecodes.BTN_LEFT in key
                    and ev.ecodes.EV_ABS not in caps):
                return dev
            dev.close()
        return None

    def start(self) -> bool:
        """Open the device and start reading; False (with `status` saying why) when it cannot."""
        if self._evdev is None:
            try:
                import evdev
            except ImportError:
                self.status = tr("unavailable: python3-evdev is not installed")
                return False
            self._evdev = evdev
        try:
            dev = self._find()
        except Exception as exc:  # noqa: BLE001 - never let a device problem (evdev raises many kinds) reach the interface
            log.warning("trackball: %r", exc)
            self.status = tr("unavailable: {error}", error=exc)
            return False
        if dev is None:
            self.status = tr("unavailable: no trackball found (is the user in the input group?)")
            return False
        self.device_name = dev.name
        self.status = tr("reading {name}", name=dev.name)
        self._thread = threading.Thread(target=self._run, args=(dev,), daemon=True, name="trackball-reader")
        self._thread.start()
        return True

    def _run(self, dev) -> None:
        ec = self._evdev.ecodes
        dx = dy = 0
        try:
            while not self._stop.is_set():
                ready, _, _ = select.select([dev.fd, self._wake_r], [], [])
                if self._wake_r in ready:
                    break
                for e in dev.read():
                    if e.type == ec.EV_REL and e.code == ec.REL_X:
                        dx += e.value
                    elif e.type == ec.EV_REL and e.code == ec.REL_Y:
                        dy += e.value
                    elif e.type == ec.EV_SYN and (dx or dy):
                        try:
                            self._q.put_nowait((time.monotonic(), dx, dy))
                        except queue.Full:
                            pass
                        dx = dy = 0
        except OSError as exc:
            self.status = tr("unavailable: {error}", error=exc)
        finally:
            try:
                dev.close()
            except OSError as err:
                log.debug("_run: ignored %s", err)

    def drain(self) -> list[tuple[float, int, int]]:
        """Movements since the last call: [(time, dx, dy)]."""
        out = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                return out

    def stop(self) -> None:
        self._stop.set()
        try:
            os.write(self._wake_w, b"x")
        except OSError as exc:
            log.debug("stop: ignored %s", exc)
        if self._thread:
            self._thread.join(timeout=1.0)
