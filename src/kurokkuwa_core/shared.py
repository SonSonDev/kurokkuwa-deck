"""What the apps built on the Kurokkuwa toolbox may use from `kurokkuwa_core`. Everything else in the package is internal.

A name leaves this list only with the apps that use it updated (`tests/test_shared.py` guards the list). A name used by one app only is marked: it belongs
in that app (see `docs/ARCHITECTURE.md`, « Position »)."""
from __future__ import annotations

from .actions import Action, Context, action
from .appearance import Appearance, load_appearance
# blackbox-view only today: a candidate to move into that app (AUDIT.md, « Toolbox or app? »)
from .chartmath import downsample, format_elapsed, nice_range, ticks, time_step
from .common_actions import COMMON_ACTIONS, COMMON_CONTEXTS
from .formatting import format_size
from .i18n import N_, add_catalogs, tr, tr_var, trn, use_language
from .keymap import Keymap, format_chord, load_keymap
from .log import setup as setup_log
from .paths import app_config_dir, shared_config_dir
from .settings_schema import Choice, Group, REGISTRY, Setting
from .settings_store import SettingsStore
from .status import status_text
from .textfield import TextField
from .worker import Worker

__all__ = [
    "Action",
    "Appearance",
    "COMMON_ACTIONS",
    "COMMON_CONTEXTS",
    "Choice",
    "Context",
    "Group",
    "Keymap",
    "N_",
    "REGISTRY",
    "Setting",
    "SettingsStore",
    "TextField",
    "Worker",
    "action",
    "add_catalogs",
    "app_config_dir",
    "downsample",
    "format_chord",
    "format_elapsed",
    "format_size",
    "load_appearance",
    "load_keymap",
    "nice_range",
    "setup_log",
    "shared_config_dir",
    "status_text",
    "ticks",
    "time_step",
    "tr",
    "tr_var",
    "trn",
    "use_language",
]
