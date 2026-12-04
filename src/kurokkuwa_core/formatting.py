"""Human-readable sizes and dates. Pure. Units and names come from the translation catalogs."""
import time

from .i18n import N_, decimal_point, tr, tr_var

_MONTHS = (N_("Jan"), N_("Feb"), N_("Mar"), N_("Apr"), N_("May"), N_("Jun"), N_("Jul"), N_("Aug"), N_("Sep"), N_("Oct"),
           N_("Nov"), N_("Dec"))
_WEEKDAYS = (N_("Mon"), N_("Tue"), N_("Wed"), N_("Thu"), N_("Fri"), N_("Sat"), N_("Sun"))
_UNITS = (N_("kB"), N_("MB"), N_("GB"), N_("TB"))


def format_size(n: int) -> str:
    """Decimal units: 999 B, 1.2 kB, 34 MB, 1.5 GB (the unit names and the decimal mark follow the language)."""
    if n < 1000:
        return tr("{n} B", n=n)
    value = float(n)
    for unit in _UNITS:
        value /= 1000
        if value < 1000 or unit is _UNITS[-1]:
            text = f"{value:.1f}" if value < 10 else f"{value:.0f}"
            return f"{text.replace('.', decimal_point())} {tr_var(unit)}"
    return tr("{n} B", n=n)  # unreachable


def format_date(mtime: float, *, short: bool = False) -> str:
    if mtime <= 0:
        return ""
    return time.strftime("%Y-%m-%d" if short else "%Y-%m-%d %H:%M", time.localtime(mtime))


def format_day(now: float | None = None) -> str:
    """'Sat 28 Nov' with the day and month names of the language (strftime would follow the system locale instead)."""
    t = time.localtime(now)
    return f"{tr_var(_WEEKDAYS[t.tm_wday])} {t.tm_mday:02d} {tr_var(_MONTHS[t.tm_mon - 1])}"
