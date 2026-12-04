"""Kurokkuwa launcher: the home screen of the uConsole (labwc session), built on kurokkuwa_core and kurokkuwa_ui."""

from pathlib import Path as _Path

from kurokkuwa_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
