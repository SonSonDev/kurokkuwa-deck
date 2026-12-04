"""The files that say a home runs on its console: written when it starts, removed when it leaves (never another home's)."""
from __future__ import annotations

import os

from zettai_core.log import get as get_logger

from .pad import PadPublisher, write_map, write_map_mode
from .paths import Paths
log = get_logger(__name__)


def write_pids(paths: Paths) -> None:
    """The pid `launcher-home` signals; the old name too while the previous gamepad service looks for it."""
    for path in (paths.mainpid, *([paths.legacy_pid] if paths.pad_map.exists() else [])):
        try:
            path.write_text(str(os.getpid()))
        except OSError as exc:
            log.debug("write_pids: ignored %s", exc)


def leave(paths: Paths) -> None:
    """Give this console back to the terminal buttons and remove this home's files."""
    PadPublisher(paths.pad_state, paths.vt).clear()
    write_map_mode(paths.pad_mode, False)
    write_map(paths.pad_map, None)
    mine = [paths.mainpid, paths.registry]
    try:
        if paths.legacy_pid.read_text().strip() == str(os.getpid()):
            mine.append(paths.legacy_pid)
    except OSError as exc:
        log.debug("leave: ignored %s", exc)
    for path in mine:
        try:
            os.remove(path)
        except OSError as exc:
            log.debug("leave: ignored %s", exc)
