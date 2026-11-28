"""Zettai launcher: the home screen of the uConsole (labwc session), built on zettai_core and zettai_ui."""

from pathlib import Path as _Path

from zettai_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
