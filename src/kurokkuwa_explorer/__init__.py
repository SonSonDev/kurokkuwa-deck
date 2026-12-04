"""Kurokkuwa Explorer: the file manager and gallery of Kurokkuwa Deck, for the ClockworkPi uConsole."""

__version__ = "0.1.0"

from pathlib import Path as _Path

from kurokkuwa_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
