"""Find the real pixel density of the screen (impure: runs `wlr-randr`)."""
import os
import re
import subprocess

from .metrics import BASE_PPI


def parse_wlr_randr(text: str) -> float | None:
    """ppi of the first enabled output from `wlr-randr` text (long edge of the mode over long edge of the panel)."""
    phys = re.search(r"Physical size:\s*(\d+)x(\d+) mm", text)
    mode = re.search(r"(\d+)x(\d+) px,[^\n]*current", text)
    if not phys or not mode:
        return None
    mm = max(int(phys.group(1)), int(phys.group(2)))
    px = max(int(mode.group(1)), int(mode.group(2)))
    return px / mm * 25.4 if mm else None


def detect_ppi() -> float:
    """`$ZETTAI_PPI`, else the value read from wlr-randr, else 160 (one unit = one pixel)."""
    try:
        return float(os.environ["ZETTAI_PPI"])
    except (KeyError, ValueError):
        pass
    try:
        out = subprocess.run(["wlr-randr"], capture_output=True, text=True, timeout=1.5).stdout
    except (OSError, subprocess.SubprocessError):
        return BASE_PPI
    return parse_wlr_randr(out) or BASE_PPI
