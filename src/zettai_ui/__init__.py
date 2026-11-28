"""Pygame toolkit shared by every Zettai app: metrics, fonts, the skin engine, common widgets and layers."""

from pathlib import Path as _Path

from zettai_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
