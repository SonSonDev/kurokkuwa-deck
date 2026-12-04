"""Kurokkuwa media toolkit: what the media apps share (page sources, thumbnails, comics, the picture wall, the player engine).

Dependencies only downward: kurokkuwa_core <- kurokkuwa_ui <- kurokkuwa_media <- the apps (explorer, comics, gallery, player, videos).
Pure modules stay free of Pygame (listed in tests/test_architecture.py). See docs/MEDIA-APPS.md."""

__version__ = "0.1.0"

from pathlib import Path as _Path

from kurokkuwa_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
