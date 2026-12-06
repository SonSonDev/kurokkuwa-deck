"""Waiting for the explorer while the user chooses a folder or file there (the pick protocol, `kurokkuwa_media.pick`).

The app keeps its window and shows this layer: it polls the child explorer every frame, closes itself when the child ends
and hands the chosen paths over. Esc closes the explorer too. Without this layer an app would freeze its own window."""
from __future__ import annotations

from collections.abc import Callable

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.log import get as get_logger
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.painter import Painter

from .pick import PickProcess, PickRequest

log = get_logger(__name__)


class PickWaitLayer:
    context = "list"                      # Esc is "nav.cancel" there
    wants_raw_keys = False
    live = True                           # redrawn every frame: the child may end at any moment

    def __init__(self, process: PickProcess, on_chosen: Callable[[list[str]], None], on_failed: Callable[[], None] = lambda: None):
        self.process, self._on_chosen, self._on_failed = process, on_chosen, on_failed
        self.closed = False
        self.after_close: Callable[[], None] | None = None

    @classmethod
    def start(cls, request: PickRequest, on_chosen: Callable[[list[str]], None], **kw) -> "PickWaitLayer":
        return cls(PickProcess(request, **kw), on_chosen)

    def poll(self) -> str:
        """Settle once the explorer has ended: hand over the paths, or tell that it failed (a cancel does nothing)."""
        if self.closed:
            return "closed"
        state = self.process.poll()
        if state == "waiting":
            return state
        self.closed = True
        log.info("the explorer ended: %s %s", state, self.process.paths)
        if state == "chosen":
            self._on_chosen(self.process.paths)
        elif state == "failed":
            self._on_failed()
        return state

    def handle(self, action: str) -> str | None:
        if action == "nav.cancel":
            self.process.cancel()
            self.closed = True
            return CLOSE
        self.poll()
        return CLOSE if self.closed else None

    def draw(self, p: Painter) -> None:
        self.poll()
        pal = p.skin.palette
        p.fill(p.rect, pal.bg)
        p.skin.paint_message(p, p.rect, tr("Waiting for Files…"), tr("Choose there, then come back  ·  Esc cancels"))
