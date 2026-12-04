"""Comics: the library app for comic books (a shelf of covers, tags, collections), not a file viewer."""
from pathlib import Path as _Path

from kurokkuwa_core import i18n as _i18n

_i18n.add_catalogs(_Path(__file__).parent / "locales")
