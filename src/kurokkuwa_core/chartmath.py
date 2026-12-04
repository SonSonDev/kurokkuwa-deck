"""Chart arithmetic: pleasant tick values and thinning a long series to what a screen can show. Pure."""
from __future__ import annotations

import math
from collections.abc import Sequence


def nice_step(span: float, target: int = 5) -> float:
    """A 1/2/5 × 10^n step that divides `span` into about `target` parts."""
    if span <= 0 or not math.isfinite(span):
        return 1.0
    raw = span / max(1, target)
    base = 10 ** math.floor(math.log10(raw))
    for mult in (1, 2, 5, 10):
        if raw <= mult * base:
            return mult * base
    return 10 * base


def nice_range(lo: float, hi: float, target: int = 5) -> tuple[float, float, float]:
    """(low, high, step) widened to multiples of the step, never empty."""
    if hi < lo:
        lo, hi = hi, lo
    if hi - lo < 1e-9:
        lo, hi = lo - 1, hi + 1
    step = nice_step(hi - lo, target)
    return math.floor(lo / step) * step, math.ceil(hi / step) * step, step


def ticks(lo: float, hi: float, step: float) -> list[float]:
    out, v = [], math.ceil(lo / step - 1e-9) * step
    while v <= hi + step * 1e-9:
        out.append(round(v, 10))
        v += step
    return out


def time_step(span_s: float, target: int = 6) -> float:
    """Tick spacing in seconds that lands on clock-friendly values (1, 5, 15, 30 s, 1, 5, 15, 30 min, 1, 3, 6 h…)."""
    for step in (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200, 10800, 21600, 43200, 86400):
        if span_s / step <= target:
            return float(step)
    return 86400.0


def format_elapsed(seconds: float) -> str:
    """'45s', '12m', '1h30', '2d' — compact labels for an axis."""
    s = abs(int(round(seconds)))
    sign = "-" if seconds < 0 else ""
    if s < 60:
        return f"{sign}{s}s"
    if s < 3600:
        m, r = divmod(s, 60)
        return f"{sign}{m}m" + (f"{r:02d}" if r else "")
    if s < 86400:
        h, r = divmod(s, 3600)
        return f"{sign}{h}h" + (f"{r // 60:02d}" if r else "")
    d, r = divmod(s, 86400)
    return f"{sign}{d}d" + (f"{r // 3600}h" if r else "")


def downsample(xs: Sequence[float], ys: Sequence[float], buckets: int) -> list[tuple[float, float]]:
    """At most ~2×`buckets` points keeping every peak: per bucket the minimum and maximum, in time order.
    A spike (a voltage dip) must survive thinning, so averaging would be wrong here."""
    n = len(xs)
    if n <= buckets * 2 or buckets < 1:
        return list(zip(xs, ys))
    out: list[tuple[float, float]] = []
    size = n / buckets
    for b in range(buckets):
        lo, hi = int(b * size), min(n, int((b + 1) * size))
        if lo >= hi:
            continue
        seg = range(lo, hi)
        i_min = min(seg, key=ys.__getitem__)
        i_max = max(seg, key=ys.__getitem__)
        for i in sorted({i_min, i_max}):
            out.append((xs[i], ys[i]))
    return out
