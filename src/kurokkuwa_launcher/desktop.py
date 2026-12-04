"""Applications installed on the system: parse `.desktop` files, apply the user's `launcher.conf`. Pure (reads files)."""
from __future__ import annotations

import glob
import os
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

HOME = os.path.expanduser("~")
APP_DIRS = ("/usr/share/applications", HOME + "/.local/share/applications")


@dataclass(frozen=True)
class AppEntry:
    name: str
    command: str
    icon: str = ""
    terminal: bool = False
    special: str = ""  # "" for a real app; "quit" and "hidden" are entries the launcher adds itself
    wm_class: str = ""  # StartupWMClass: the window class the app opens, when the file says it


QUIT_ENTRY = AppEntry("Quit", "", special="quit")
HIDDEN_ENTRY = AppEntry("Hidden", "", special="hidden")


def read_desktop(path: str) -> AppEntry | None:
    """The app a `.desktop` file describes, or None if it must not be shown."""
    d: dict[str, str] = {}
    in_entry = False
    try:
        for line in open(path, encoding="utf-8", errors="replace"):
            line = line.strip()
            if line.startswith("["):
                in_entry = line == "[Desktop Entry]"
            elif in_entry and "=" in line and not re.match(r"^\w+\[", line):
                k, v = line.split("=", 1)
                d.setdefault(k, v)
    except OSError:
        return None
    if d.get("Type") != "Application" or d.get("NoDisplay") == "true" or d.get("Hidden") == "true":
        return None
    if "Exec" not in d or "Name" not in d:
        return None
    if d.get("OnlyShowIn") and not re.search(r"LXDE|X-Generic|wlroots", d["OnlyShowIn"]):
        return None
    cmd = re.sub(r"%[a-zA-Z]", "", d["Exec"]).replace("%%", "%").strip()
    return AppEntry(d["Name"], cmd, d.get("Icon", ""), d.get("Terminal") == "true", wm_class=d.get("StartupWMClass", ""))


def command_missing(cmd: str, path_dirs: list[str] | None = None) -> bool:
    """True if the first real word of a command line is not an executable (apps that cannot work here)."""
    try:
        argv = shlex.split(cmd)
    except ValueError:
        return False
    while argv and (argv[0] == "env" or re.match(r"^\w+=", argv[0])):
        argv.pop(0)
    if not argv:
        return False
    exe = argv[0]
    if "/" in exe:
        return not os.access(exe, os.X_OK)
    dirs = (path_dirs if path_dirs is not None else os.environ.get("PATH", "").split(":")) + [HOME + "/.local/bin"]
    return not any(os.access(os.path.join(d, exe), os.X_OK) for d in dirs if d)


@dataclass
class LauncherConf:
    """`~/.config/launcher.conf`: hide = Name, raw = Name, add = Name | command | icon | terminal (yes)."""
    hide: set[str]
    raw: set[str]       # apps that need the raw gamepad buttons (emulators)
    add: list[AppEntry]


def load_conf(path: str | Path) -> LauncherConf:
    conf = LauncherConf(set(), set(), [])
    try:
        lines = open(path, encoding="utf-8")
    except OSError:
        return conf
    with lines:
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = (x.strip() for x in line.split("=", 1))
            if key == "hide":
                conf.hide.add(value)
            elif key == "raw":
                conf.raw.add(value)
            elif key == "add":
                p = [x.strip() for x in value.split("|")] + ["", "", ""]
                conf.add.append(AppEntry(p[0], p[1], p[2], p[3].lower() in ("yes", "y", "1", "true")))
    return conf


def load_apps(conf: LauncherConf, dirs=APP_DIRS) -> tuple[list[AppEntry], dict[str, str]]:
    """(every app sorted by name, {name: "conf" | "missing"} for those hidden by default)."""
    apps: dict[str, AppEntry] = {}
    for folder in dirs:
        for f in sorted(glob.glob(folder + "/*.desktop")):
            e = read_desktop(f)
            if e:
                apps[e.name] = e
    for a in conf.add:
        apps[a.name] = a
    default_hidden = {n: "conf" if n in conf.hide else "missing" for n, a in apps.items()
                      if n in conf.hide or command_missing(a.command)}
    return sorted(apps.values(), key=lambda a: a.name.lower()), default_hidden
