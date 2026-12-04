"""Every file the launcher reads or writes, in one place (tests build their own)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from kurokkuwa_core.paths import app_config_dir, shared_config_dir

from .desktop import APP_DIRS
from .pad import current_vt

HOME = os.path.expanduser("~")
RUNTIME = os.environ.get("XDG_RUNTIME_DIR", "/tmp")


@dataclass(frozen=True)
class Paths:
    conf: Path = Path(HOME) / ".config" / "launcher.conf"
    state: Path = Path(os.environ.get("LAUNCHER_STATE", HOME + "/.config/launcher-state.json"))
    pad: Path = Path(os.environ.get("LAUNCHER_PAD", HOME + "/.config/launcher-pad.json"))
    pad_state: Path = Path(RUNTIME) / "kurokkuwa-pad"                  # one file per console, read by gamepad-keys
    vt: int = field(default_factory=current_vt)                      # the console of this home
    registry: Path | None = None                                     # read by launcher-kill; per console
    mainpid: Path | None = None                                      # launcher-home sends USR1; per console
    keymap: Path = field(default_factory=lambda: app_config_dir("kurokkuwa-launcher") / "keymap.json")
    shared: Path = field(default_factory=shared_config_dir)
    app_dirs: tuple[str, ...] = APP_DIRS

    def __post_init__(self):
        for name, pattern in (("registry", "launcher-running.vt{}.json"), ("mainpid", "launcher-main.vt{}.pid")):
            if getattr(self, name) is None:
                object.__setattr__(self, name, Path(RUNTIME) / pattern.format(self.vt))
