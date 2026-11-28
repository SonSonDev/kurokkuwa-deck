"""Clock and battery text for status bars. Pure: reads /sys, never raises."""
from __future__ import annotations

import time
from pathlib import Path

POWER_SUPPLY = Path("/sys/class/power_supply")


def battery_percent(root: Path = POWER_SUPPLY) -> int | None:
    """Charge of the first battery found under `root` (no hard-coded name), or None."""
    try:
        for dev in sorted(root.iterdir()):
            if (dev / "type").read_text().strip() == "Battery":
                return max(0, min(100, int((dev / "capacity").read_text().strip())))
    except (OSError, ValueError):
        pass
    return None


def status_text(now: float | None = None, battery_root: Path = POWER_SUPPLY) -> str:
    """'14:27 · 82 %' (just the time when there is no battery)."""
    clock = time.strftime("%H:%M", time.localtime(now))
    pct = battery_percent(battery_root)
    return clock if pct is None else f"{clock} · {pct} %"
