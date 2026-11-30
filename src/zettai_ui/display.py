"""Find the real pixel density of the screen (impure: runs `wlr-randr`)."""
import os
import re
import subprocess

from .metrics import BASE_PPI
from zettai_core.log import get as get_logger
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
    """Hide the mouse pointer over this window. Zettai apps are driven by keys, the gamepad and trackball steps, never by
    clicking on things, so a pointer would only be in the way (programs that really point, like a browser, keep theirs)."""
    import pygame
    pygame.mouse.set_visible(False)


def detect_ppi() -> float:
    """`$ZETTAI_PPI`, else the value read from wlr-randr, else 160 (one unit = one pixel)."""
    try:
        return float(os.environ["ZETTAI_PPI"])
    except (KeyError, ValueError) as exc:
        log.debug("detect_ppi: ignored %s", exc)
    try:
        out = subprocess.run(["wlr-randr"], capture_output=True, text=True, timeout=1.5).stdout
    except (OSError, subprocess.SubprocessError):
        return BASE_PPI
    return parse_wlr_randr(out) or BASE_PPI
