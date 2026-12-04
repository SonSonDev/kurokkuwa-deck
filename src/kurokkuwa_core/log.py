"""Logging for every Kurokkuwa app: one rotating file per app, nothing on the screen.

    log = get(__name__)               # at the top of a module; harmless before setup() runs
    ...
    except OSError as exc:
        log.debug("could not remove %s: %s", path, exc)       # an error we choose to survive still leaves a trace

An app calls `setup("name")` once at start. The file is `~/.cache/kurokkuwa/<name>.log` (`$XDG_CACHE_HOME` is honoured), 200 kB
and three older files. Level: `KUROKKUWA_LOG=DEBUG` (default INFO). Uncaught exceptions, in the main thread or in a worker, are
written there too, so a crash is readable after the screen is gone.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import threading
from pathlib import Path

ROOT = "kurokkuwa"
MAX_BYTES, BACKUPS = 200_000, 3
_MARK = "_kurokkuwa_handler"


def get(name: str) -> logging.Logger:
    """The logger of a module (`get(__name__)`); every one lives under the `kurokkuwa` logger so third-party noise stays out."""
    return logging.getLogger(f"{ROOT}.{name}")


def log_dir() -> Path:
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "kurokkuwa"


def setup(app: str, level: str | None = None) -> Path | None:
    """Start writing `<app>.log`; returns its path, or None when the folder cannot be written (the app runs on, unlogged)."""
    root = logging.getLogger(ROOT)
    shutdown()
    try:
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(folder / f"{app}.log", maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
    except OSError:
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    setattr(handler, _MARK, True)
    root.addHandler(handler)
    root.setLevel(_level(level or os.environ.get("KUROKKUWA_LOG", "")))
    root.propagate = False
    _hook_exceptions(root)
    root.info("%s started (pid %d)", app, os.getpid())
    return Path(handler.baseFilename)


def shutdown() -> None:
    """Close the file (the apps call it on exit; the tests, between two runs)."""
    root = logging.getLogger(ROOT)
    for handler in [h for h in root.handlers if getattr(h, _MARK, False)]:
        root.removeHandler(handler)
        handler.close()
    sys.excepthook, threading.excepthook = sys.__excepthook__, threading.__excepthook__


def _level(name: str) -> int:
    value = logging.getLevelName(name.upper()) if name else logging.INFO
    return value if isinstance(value, int) else logging.INFO


def _hook_exceptions(root: logging.Logger) -> None:
    def main_thread(kind, value, trace):
        root.critical("uncaught exception", exc_info=(kind, value, trace))
        sys.__excepthook__(kind, value, trace)

    def worker_thread(args):
        root.critical("uncaught exception in thread %s", args.thread.name if args.thread else "?",
                      exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
        threading.__excepthook__(args)

    sys.excepthook, threading.excepthook = main_thread, worker_thread
