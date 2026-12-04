"""Where configuration lives. `KUROKKUWA_CONFIG_ROOT` moves everything (tests, trials)."""
from __future__ import annotations

import os
from pathlib import Path


def shared_config_dir() -> Path:
    """Settings shared by all Kurokkuwa apps (appearance): `$KUROKKUWA_CONFIG_ROOT/kurokkuwa` or `~/.config/kurokkuwa`."""
    return _root() / "kurokkuwa"


def shared_cache_dir() -> Path:
    """Disposable data shared by the Kurokkuwa apps (thumbnails): `$XDG_CACHE_HOME/kurokkuwa` or `~/.cache/kurokkuwa`."""
    return Path(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")) / "kurokkuwa"


def shared_data_dir() -> Path:
    """Data kept by the Kurokkuwa apps (the media index): `$KUROKKUWA_DATA_ROOT/kurokkuwa`, else `$XDG_DATA_HOME/kurokkuwa` or `~/.local/share/kurokkuwa`."""
    root = os.environ.get("KUROKKUWA_DATA_ROOT") or os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(root) / "kurokkuwa"


def shared_runtime_dir() -> Path | None:
    """State that must not outlive the session (the open vault), in memory: `$XDG_RUNTIME_DIR/kurokkuwa`, or `runtime` under
    `$KUROKKUWA_CONFIG_ROOT` (tests, trials). None when the system gives no such folder."""
    if os.environ.get("KUROKKUWA_CONFIG_ROOT"):
        return _root() / "runtime"
    base = os.environ.get("XDG_RUNTIME_DIR")
    return Path(base) / "kurokkuwa" if base else None


def app_config_dir(app_name: str) -> Path:
    """Settings of one app: `~/.config/<app_name>`."""
    return _root() / app_name


def _root() -> Path:
    if os.environ.get("KUROKKUWA_CONFIG_ROOT"):
        return Path(os.environ["KUROKKUWA_CONFIG_ROOT"])
    return Path(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"))


def migrate_config(old_name: str, new_name: str) -> bool:
    """Move an app's config folder to its new name (once: nothing happens if the new one exists). True if moved."""
    old, new = app_config_dir(old_name), app_config_dir(new_name)
    if old.is_dir() and not new.exists():
        try:
            old.rename(new)
            return True
        except OSError:
            return False
    return False
