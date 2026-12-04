"""The files that say a home runs on its console: written when it starts, removed when it leaves (never another home's)."""
from __future__ import annotations

import os

from kurokkuwa_core.log import get as get_logger

from .pad import PadPublisher
from .paths import Paths
log = get_logger(__name__)


def write_pids(paths: Paths) -> None:
    """The pid `launcher-home` signals."""
    try:
        paths.mainpid.write_text(str(os.getpid()))
    except OSError as exc:
        log.debug("write_pids: ignored %s", exc)


def leave(paths: Paths) -> None:
    """Give this console back to the console buttons and remove this home's files."""
    PadPublisher(paths.pad_state, paths.vt).clear()
    for path in (paths.mainpid, paths.registry):
        try:
            os.remove(path)
        except OSError as exc:
            log.debug("leave: ignored %s", exc)
