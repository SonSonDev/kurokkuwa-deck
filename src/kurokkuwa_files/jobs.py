"""Run a long file operation in a worker thread and talk to it from the UI thread. Pure (standard library).

The UI polls: `progress` (a copy, safe to read), `conflict` (a name clash waiting for an answer), `done`. The worker never
touches the UI: when it needs an answer it publishes the conflict and waits; `answer()` releases it; `cancel()` makes any
wait end with Decision.CANCEL and stops the work between two chunks.
"""
from __future__ import annotations

import copy
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from .fileops import Answer, Conflict, Decision, OpResult, Progress
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)


@dataclass
class JobContext:
    ask: Callable[[Conflict], Answer]
    progress: Callable[[Progress], None]
    cancel: threading.Event


class Job:
    def __init__(self, title: str, work: Callable[[JobContext], OpResult]):
        self.title = title
        self._work = work
        self._lock = threading.Lock()
        self._progress = Progress()
        self._conflict: Conflict | None = None
        self._answer: Answer | None = None
        self._answered = threading.Event()
        self.cancel_event = threading.Event()
        self.result: OpResult | None = None
        self.error: BaseException | None = None
        self.started = 0.0
        self._thread: threading.Thread | None = None

    # --- worker side
    def _ask(self, conflict: Conflict) -> Answer:
        with self._lock:
            self._conflict, self._answer = conflict, None
            self._answered.clear()
        while not self._answered.wait(0.05):
            if self.cancel_event.is_set():
                break
        with self._lock:
            answer = self._answer or Answer(Decision.CANCEL)
            self._conflict = None
        return answer

    def _report(self, p: Progress) -> None:
        with self._lock:
            self._progress = copy.copy(p)

    def _run(self) -> None:
        try:
            self.result = self._work(JobContext(self._ask, self._report, self.cancel_event))
        except BaseException as exc:  # noqa: BLE001 - a bug in the work must reach the UI as a failed job, not die silently in a thread
            log.warning("job %r failed", self.title, exc_info=True)
            self.error = exc
            self.result = OpResult(failed=[(None, f"{type(exc).__name__}: {exc}")])  # type: ignore[list-item]

    # --- UI side
    def start(self) -> "Job":
        self.started = time.monotonic()
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"job-{self.title}")
        self._thread.start()
        return self

    @property
    def done(self) -> bool:
        return self._thread is not None and not self._thread.is_alive()

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self.started

    @property
    def progress(self) -> Progress:
        with self._lock:
            return copy.copy(self._progress)

    @property
    def conflict(self) -> Conflict | None:
        with self._lock:
            return self._conflict

    def answer(self, answer: Answer) -> None:
        with self._lock:
            self._answer = answer
        self._answered.set()

    def cancel(self) -> None:
        self.cancel_event.set()

    def wait(self, timeout: float = 10.0) -> bool:
        """For tests and shutdown: block until done."""
        if self._thread:
            self._thread.join(timeout)
        return self.done
