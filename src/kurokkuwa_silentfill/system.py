"""The desktop around the app: clipboard, default browser, download folder. Pure (no Pygame); the runner is injectable."""
from __future__ import annotations

import subprocess
import urllib.parse
from collections.abc import Callable
from pathlib import Path
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

Runner = Callable[..., subprocess.CompletedProcess]


def download_dir() -> Path:
    return Path.home() / "Downloads"


COPY_WAIT_S = 2.0


def _tools(env: dict[str, str]) -> list[tuple[list[str], list[str]]]:
    """(copy command, paste command) to try: the Wayland tools in a Wayland session, xclip only in a plain X session.

    Never xclip under Wayland: it would make the compositor start Xwayland just for a clipboard, and on this device
    that Xwayland hung at 50 % of the CPU and froze the session (2026-11-28)."""
    tools = []
    if env.get("WAYLAND_DISPLAY"):
        tools.append((["wl-copy"], ["wl-paste", "--no-newline"]))
    elif env.get("DISPLAY"):
        tools.append((["xclip", "-selection", "clipboard", "-i"], ["xclip", "-selection", "clipboard", "-o"]))
    return tools


def copy_to_clipboard(text: str, env: dict[str, str] | None = None, popen=subprocess.Popen) -> str | None:
    """Put `text` on the clipboard. None when it worked, else the reason it did not (shown to the user).

    The tool is not waited for like a normal command: it stays alive to serve the clipboard (wl-copy, xclip) and, when
    the display server does not answer, it never returns. It must hand over quickly (exit 0) or be killed."""
    import os
    env = dict(os.environ) if env is None else env
    tools = _tools(env)
    if not tools:
        return "no display"
    reason = "no clipboard tool"
    for copy, _ in tools:
        try:
            proc = popen(copy, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            proc.stdin.write(text.encode())
            proc.stdin.close()
            try:
                code = proc.wait(timeout=COPY_WAIT_S)
            except subprocess.TimeoutExpired:
                proc.kill()
                reason = f"{copy[0]} did not answer"
                continue
            if code == 0:
                return None
            reason = f"{copy[0]} failed"
        except FileNotFoundError:
            reason = f"{copy[0]} is not installed"
        except OSError as exc:
            reason = f"{copy[0]}: {exc}"
    return reason


def read_clipboard(env: dict[str, str] | None = None, run: Runner = subprocess.run) -> str:
    import os
    env = dict(os.environ) if env is None else env
    for _, paste in _tools(env):
        try:
            return run(paste, check=True, timeout=3, capture_output=True).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError) as exc:
            log.debug("read_clipboard: ignored %s", exc)
            continue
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
