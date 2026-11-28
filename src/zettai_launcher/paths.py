"""Every file the launcher reads or writes, in one place (tests build their own)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from zettai_core.paths import app_config_dir, shared_config_dir

from .desktop import APP_DIRS

HOME = os.path.expanduser("~")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")


@dataclass(frozen=True)
class Paths:
    conf: Path = Path(HOME) / ".config" / "launcher.conf"
    state: Path = Path(os.environ.get("LAUNCHER_STATE", HOME + "/.config/launcher-state.json"))
    pad: Path = Path(os.environ.get("LAUNCHER_PAD", HOME + "/.config/launcher-pad.json"))
    pad_map: Path = Path(os.environ.get("LAUNCHER_PAD_MAP", "/run/gamepad-keys.map"))   # read by gamepad-keys
    pad_mode: Path = Path("/run/gamepad-keys.mode")                                       # "keys" or "raw"
    registry: Path = Path(RUNTIME) / "launcher-running.json"                              # read by launcher-kill
    mainpid: Path = Path(RUNTIME) / "launcher-main.pid"                                   # launcher-home sends USR1
    keymap: Path = field(default_factory=lambda: app_config_dir("zettai-launcher") / "keymap.json")
    shared: Path = field(default_factory=shared_config_dir)
    app_dirs: tuple[str, ...] = APP_DIRS
