"""Clock and battery text for status bars. Pure: reads /sys, never raises.

The charge comes from the `batt` command (usable charge estimated from the voltage; the power chip's own
gauge does not reach zero when the uConsole shuts down). Without `batt`, or on another machine, it falls back
to the gauge the system reports. `batt` runs in a background thread and is cached, so drawing never waits.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
from pathlib import Path
from .log import get as get_logger
log = get_logger(__name__)

POWER_SUPPLY = Path("/sys/class/power_supply")
BATT_COMMAND = "batt"
REFRESH_SECONDS = 5.0

_cache: dict = {"at": float("-inf"), "info": None, "busy": False}


def _gauge(root: Path) -> tuple[int, bool] | None:
    """Charge and charging flag of the first battery found under `root` (no hard-coded name), or None."""
    try:
        for dev in sorted(root.iterdir()):
            if (dev / "type").read_text().strip() == "Battery":
                pct = max(0, min(100, int((dev / "capacity").read_text().strip())))
                try:
                    charging = (dev / "status").read_text().strip() == "Charging"
                except OSError:
                    charging = False
                return pct, charging
    except (OSError, ValueError) as exc:
        log.debug("_gauge: ignored %s", exc)
    return None


def _from_batt() -> tuple[int, bool] | None:
    exe = shutil.which(BATT_COMMAND) or str(Path.home() / ".local" / "bin" / BATT_COMMAND)
    try:
        out = subprocess.run([exe, "--json"], capture_output=True, text=True, timeout=3, check=True).stdout
        data = json.loads(out)
        return max(0, min(100, int(data["pct"]))), bool(data["charging"])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return None


def _refresh() -> None:
    try:
        _cache["info"] = _from_batt() or _gauge(POWER_SUPPLY)
    finally:
        _cache["at"], _cache["busy"] = time.monotonic(), False


def battery_info(root: Path = POWER_SUPPLY) -> tuple[int, bool] | None:
    """(charge %, charging) or None. The default root uses `batt` (cached); another root reads that gauge."""
    if root != POWER_SUPPLY:
        return _gauge(root)
    if time.monotonic() - _cache["at"] >= REFRESH_SECONDS and not _cache["busy"]:
        _cache["busy"] = True
        if _cache["info"] is None:
            _refresh()   # first call: wait once, so the first frame is right
        else:
            threading.Thread(target=_refresh, daemon=True).start()
    return _cache["info"]


def battery_percent(root: Path = POWER_SUPPLY) -> int | None:
    info = battery_info(root)
    return None if info is None else info[0]


def battery_text(root: Path = POWER_SUPPLY) -> str:
    """'82 %' or '82 % +' while charging; empty without a battery."""
    info = battery_info(root)
    return "" if info is None else f"{info[0]} %" + (" +" if info[1] else "")


def status_text(now: float | None = None, battery_root: Path = POWER_SUPPLY) -> str:
    """'14:27 · 82 %' (just the time when there is no battery)."""
    clock = time.strftime("%H:%M", time.localtime(now))
    text = battery_text(battery_root)
    return f"{clock} · {text}" if text else clock
