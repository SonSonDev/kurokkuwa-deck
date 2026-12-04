"""Pure logic shared by every Kurokkuwa app (no Pygame): actions, keymap, appearance settings, formatting."""

from pathlib import Path as _Path

from . import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")

from . import settings_defs as _settings_defs  # noqa: E402,F401  (registers the shared settings)
