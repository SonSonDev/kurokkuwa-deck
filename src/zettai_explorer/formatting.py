"""Human-readable sizes and dates. Pure."""
import time


def format_size(n: int) -> str:
    """Decimal units, like the Android app: 999 B, 1.2 kB, 34 MB, 1.5 GB."""
    if n < 1000:
        return f"{n} B"
    value = float(n)
    for unit in ("kB", "MB", "GB", "TB"):
        value /= 1000
        if value < 1000 or unit == "TB":
            return f"{value:.1f} {unit}" if value < 10 else f"{value:.0f} {unit}"
    return f"{n} B"  # unreachable


def format_date(mtime: float, *, short: bool = False) -> str:
    if mtime <= 0:
        return ""
    return time.strftime("%Y-%m-%d" if short else "%Y-%m-%d %H:%M", time.localtime(mtime))
