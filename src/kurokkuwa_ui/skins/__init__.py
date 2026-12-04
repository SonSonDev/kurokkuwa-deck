"""Built-in skins, plus the user's JSON skins. Importing this package registers them all."""
from . import phosphor, silkscreen, swiss  # noqa: F401
from .custom import load_custom_skins

CUSTOM_PROBLEMS: list[str] = []


def _load_user_skins() -> None:
    from kurokkuwa_core.paths import shared_config_dir
    CUSTOM_PROBLEMS[:] = load_custom_skins(shared_config_dir() / "skins")


_load_user_skins()
