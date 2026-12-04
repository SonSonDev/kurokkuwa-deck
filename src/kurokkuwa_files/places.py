"""Places to go: the user's usual folders and the mounted drives (SD cards, USB sticks). Pure apart from the reads it is
told to do; every external fact (mount table, free space, the unmount command) is a parameter so tests need no hardware."""
from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from kurokkuwa_core.formatting import format_size
from kurokkuwa_core.i18n import N_

_USER_DIRS = (("DESKTOP", N_("Desktop")), ("DOCUMENTS", N_("Documents")), ("DOWNLOAD", N_("Downloads")), ("MUSIC", N_("Music")),
              ("PICTURES", N_("Pictures")), ("VIDEOS", N_("Videos")))
_MOUNT_ROOTS = ("/media/", "/run/media/", "/mnt/")


@dataclass(frozen=True)
class Place:
    label: str          # shown as is (volume labels are not translated); folder names are English keys, see `translate`
    path: str
    kind: str           # "home" | "folder" | "root" | "drive" | "trash"
    device: str = ""    # drives: "/dev/sda1"
    detail: str = ""    # drives: "12.3 GB free of 31.9 GB"
    translate: bool = False

    @property
    def ejectable(self) -> bool:
        return self.kind == "drive" and bool(self.device)


def _unescape(field: str) -> str:
    return field.replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")


def user_dirs(home: str, config_text: str | None = None) -> dict[str, str]:
    """XDG folders ("DOWNLOAD" → path) from `user-dirs.dirs`; defaults to `~/Name` when absent."""
    out = {}
    text = config_text if config_text is not None else _read(Path(home) / ".config" / "user-dirs.dirs")
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("XDG_") and "_DIR=" in line:
            key, _, value = line[4:].partition("_DIR=")
            out[key] = value.strip().strip('"').replace("$HOME", home)
    return out


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def parse_mounts(text: str) -> list[tuple[str, str]]:
    """(device, mount point) of the real block devices mounted where removable drives go."""
    out = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith("/dev/"):
            point = _unescape(parts[1])
            if point.startswith(_MOUNT_ROOTS):
                out.append((parts[0], point))
    return out


def drive_detail(point: str, usage: Callable[[str], tuple[int, int, int]] = shutil.disk_usage) -> str:
    try:
        total, _, free = usage(point)
    except OSError:
        return ""
    return f"{format_size(free)} free of {format_size(total)}"


def list_places(home: str, *, mounts_text: str | None = None, dirs_text: str | None = None,
                exists: Callable[[str], bool] = os.path.isdir,
                usage: Callable[[str], tuple[int, int, int]] = shutil.disk_usage) -> list[Place]:
    places = [Place(N_("Home"), home, "home", translate=True)]
    xdg = user_dirs(home, dirs_text)
    for key, label in _USER_DIRS:
        path = xdg.get(key) or os.path.join(home, label)
        if exists(path) and os.path.normpath(path) != os.path.normpath(home):
            places.append(Place(label, path, "folder", translate=True))
    places.append(Place(N_("Favourites"), "", "favourites", translate=True))
    places.append(Place(N_("Trash"), os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.join(home, ".local", "share"), "Trash", "files"),
                        "trash", translate=True))
    places.append(Place(N_("Computer"), "/", "root", translate=True))
    mounts = mounts_text if mounts_text is not None else _read(Path("/proc/self/mounts"))
    for device, point in parse_mounts(mounts):
        places.append(Place(os.path.basename(point.rstrip("/")) or point, point, "drive", device, drive_detail(point, usage)))
    return places


def eject(place: Place, run: Callable[[list[str]], tuple[int, str]] | None = None) -> str:
    """Unmount (and power off, when the tool allows) a drive. Returns "" on success, else the reason."""
    if not place.ejectable:
        return "not a drive"
    run = run or _run
    code, out = run(["udisksctl", "unmount", "-b", place.device])
    if code != 0:
        code2, out2 = run(["umount", place.path])
        if code2 != 0:
            return (out or out2).strip().splitlines()[-1] if (out or out2).strip() else "could not unmount"
    run(["udisksctl", "power-off", "-b", place.device])    # best effort: a failure here leaves the drive safely unmounted
    return ""


def _run(cmd: list[str]) -> tuple[int, str]:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return res.returncode, res.stdout + res.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
