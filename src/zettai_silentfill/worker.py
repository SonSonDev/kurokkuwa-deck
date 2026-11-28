"""Runs network calls off the UI thread. Results come back through `poll()`, called by the main loop, so every callback
runs on the UI thread and screens never need locks. Pure (no Pygame)."""
from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from typing import Any

Done = Callable[[Any, "Exception | None"], None]


class Worker:
    def __init__(self) -> None:
        self._jobs: queue.Queue = queue.Queue()
        self._results: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="silentfill-net", daemon=True)
        self._thread.start()
        self.pending = 0                      # jobs submitted whose callback has not run yet (UI thread only)

    def submit(self, fn: Callable[[], Any], done: Done) -> None:
        self.pending += 1
        self._jobs.put((fn, done))

    def _run(self) -> None:
        while (job := self._jobs.get()) is not None:
            fn, done = job
            try:
                self._results.put((done, fn(), None))
            except Exception as exc:          # noqa: BLE001 - handed to the callback, which decides what to tell the user
                self._results.put((done, None, exc))

    def poll(self) -> bool:
        """Run the callbacks of finished jobs. True when at least one ran (the screen must be redrawn)."""
        ran = False
        while True:
            try:
                done, value, error = self._results.get_nowait()
            except queue.Empty:
                return ran
            self.pending -= 1
            done(value, error)
            ran = True

    def stop(self) -> None:
        self._jobs.put(None)
