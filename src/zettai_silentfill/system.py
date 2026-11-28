"""The desktop around the app: clipboard, default browser, download folder. Pure (no Pygame); the runner is injectable."""
from __future__ import annotations

import subprocess
import urllib.parse
from collections.abc import Callable
from pathlib import Path

Runner = Callable[..., subprocess.CompletedProcess]


def download_dir() -> Path:
    return Path.home() / "Downloads"


def copy_to_clipboard(text: str, run: Runner = subprocess.run) -> bool:
    """Put `text` on the X clipboard (xclip also serves Wayland apps through Xwayland). False when it did not work."""
    try:
        run(["xclip", "-selection", "clipboard"], input=text.encode(), check=True, timeout=5, capture_output=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def read_clipboard(run: Runner = subprocess.run) -> str:
    try:
        return run(["xclip", "-selection", "clipboard", "-o"], check=True, timeout=5, capture_output=True).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return ""


def is_web_address(text: str | None) -> bool:
    if not text:
        return False
    parts = urllib.parse.urlsplit(text.strip())
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def open_in_browser(url: str, run: Runner = subprocess.Popen) -> bool:
    """Hand a web address to the system's browser. Only http(s): a saved 'link' is user data, not a command."""
    if not is_web_address(url):
        return False
    try:
        run(["xdg-open", url.strip()], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False
