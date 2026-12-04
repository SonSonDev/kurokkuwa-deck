"""Kurokkuwa Silent Fill: a native client of the Silent Fill drive, for the ClockworkPi uConsole."""

__version__ = "0.1.0"

from pathlib import Path as _Path

from kurokkuwa_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
