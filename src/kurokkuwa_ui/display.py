"""Find the real pixel density of the screen (impure: runs `wlr-randr`)."""
import os
import re
import subprocess

from .metrics import BASE_PPI
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)


def parse_wlr_randr(text: str) -> float | None:
    """ppi of the first enabled output from `wlr-randr` text (long edge of the mode over long edge of the panel)."""
    phys = re.search(r"Physical size:\s*(\d+)x(\d+) mm", text)
    mode = re.search(r"(\d+)x(\d+) px,[^\n]*current", text)
    if not phys or not mode:
        return None
    mm = max(int(phys.group(1)), int(phys.group(2)))
    px = max(int(mode.group(1)), int(mode.group(2)))
    return px / mm * 25.4 if mm else None


def hide_pointer() -> None:
    """Hide the mouse pointer over this window. Kurokkuwa apps are driven by keys, the gamepad and trackball steps, never by
    clicking on things, so a pointer would only be in the way (programs that really point, like a browser, keep theirs)."""
    import pygame
    pygame.mouse.set_visible(False)


def open_window(caption: str, wm_class: str, size: tuple[int, int] | None = None, *, fullscreen: bool = False):
    """Open the app's window: Wayland first, then X11, no mouse pointer. `wm_class` is the window's app_id, which the
    launcher follows each app by: an entry that starts the same program for another purpose (the Gallery, a picker) must
    not share it, or it would be taken for the other. `size` defaults to 1280x720 and the window may be resized."""
    import pygame
    os.environ.setdefault("SDL_VIDEODRIVER", "wayland,x11")
    os.environ.setdefault("SDL_VIDEO_WAYLAND_WMCLASS", wm_class)
    os.environ.setdefault("SDL_VIDEO_X11_WMCLASS", wm_class)
    pygame.display.init()
    pygame.font.init()
    pygame.display.set_caption(caption)
    hide_pointer()
    if fullscreen:
        return pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    return pygame.display.set_mode(size or (1280, 720), pygame.RESIZABLE)


def detect_ppi() -> float:
    """`$KUROKKUWA_PPI`, else the value read from wlr-randr, else 160 (one unit = one pixel)."""
    try:
        return float(os.environ["KUROKKUWA_PPI"])
    except (KeyError, ValueError) as exc:
        log.debug("detect_ppi: ignored %s", exc)
    try:
        out = subprocess.run(["wlr-randr"], capture_output=True, text=True, timeout=1.5).stdout
    except (OSError, subprocess.SubprocessError):
        return BASE_PPI
    return parse_wlr_randr(out) or BASE_PPI
