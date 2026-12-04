"""Pygame toolkit shared by every Kurokkuwa app: metrics, fonts, the skin engine, common widgets and layers."""

from pathlib import Path as _Path

from kurokkuwa_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
