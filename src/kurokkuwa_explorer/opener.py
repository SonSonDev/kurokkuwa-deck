"""Opening a file with the system's applications (default or chosen). Standard library only; `run`/`spawn` are parameters so
tests launch nothing. Applications are the freedesktop ones: `gio mime` lists them, `gio launch` starts one."""
from __future__ import annotations

import mimetypes
import os
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from kurokkuwa_media.filekinds import kind_of
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

APP_DIRS = ("/usr/share/applications", os.path.expanduser("~/.local/share/applications"))


@dataclass(frozen=True)
class App:
    desktop_id: str   # "eom.desktop"
    name: str
    path: str


def mime_of(name: str) -> str:
    guessed = mimetypes.guess_type(name)[0]
    if guessed:
        return guessed
    return "text/plain" if kind_of(name) in ("text", "markdown") else "application/octet-stream"


def _run(cmd: list[str]) -> tuple[int, str]:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return res.returncode, res.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _spawn(cmd: list[str]) -> None:
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def _find_desktop(desktop_id: str, dirs=APP_DIRS) -> str:
    for d in reversed(dirs):
        path = os.path.join(d, desktop_id)
        if os.path.exists(path):
            return path
    return ""


def _name_in(path: str) -> str:
    try:
        for line in open(path, encoding="utf-8", errors="replace"):
            if line.startswith("Name="):
                return line[5:].strip()
    except OSError as exc:
        log.debug("_name_in: ignored %s", exc)
    return ""


def parse_gio_mime(text: str) -> tuple[str, list[str]]:
    """(default id, registered ids in order, default first) from the output of `gio mime TYPE`."""
    default, ids, in_list = "", [], False
    for line in text.splitlines():
        if line.startswith("Default application"):
            default = line.rsplit(":", 1)[-1].strip()
        elif line.startswith(("Registered applications", "Recommended applications")):
            in_list = True
        elif line.startswith("No ") and "application" in line:
            in_list = False
        elif in_list and line.startswith(("\t", " ")) and line.strip().endswith(".desktop"):
            if line.strip() not in ids:
                ids.append(line.strip())
    if default and default in ids:
        ids.remove(default)
        ids.insert(0, default)
    return default, ids


def apps_for(name: str, run: Callable[[list[str]], tuple[int, str]] = _run, dirs=APP_DIRS) -> list[App]:
    _, ids = parse_gio_mime(run(["gio", "mime", mime_of(name)])[1])
    out = []
    for i in ids:
        path = _find_desktop(i, dirs)
        if path:
            out.append(App(i, _name_in(path) or i[:-8], path))
    return out


def open_default(path: str, spawn: Callable[[list[str]], None] = _spawn) -> str:
    """Start the default application. "" on success, else the reason."""
    try:
        spawn(["xdg-open", path])
    except OSError as exc:
        return exc.strerror or str(exc)
    return ""


def open_with(app: App, paths: list[str], spawn: Callable[[list[str]], None] = _spawn) -> str:
    try:
        spawn(["gio", "launch", app.path, *paths])
    except OSError as exc:
        return exc.strerror or str(exc)
    return ""
