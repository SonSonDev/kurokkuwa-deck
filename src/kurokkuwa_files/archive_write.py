"""Making a zip from files and folders (standard library). Written to a temporary name then renamed, like every write here;
links are stored as links, not followed. Cancellable, with progress. M8 builds archive reading on the same module."""
from __future__ import annotations

import os
import threading
import zipfile
from collections.abc import Callable
from pathlib import Path

from kurokkuwa_media.comics import page_names

from .fileops import Cancelled, OpResult, Progress
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)


def _walk(paths: list[Path]):
    """(file path, name inside the archive) for everything below `paths`, folders included (so empty ones survive)."""
    for top in paths:
        base = top.parent
        if top.is_dir() and not top.is_symlink():
            yield top, str(top.relative_to(base)) + "/"
            for root, dirs, files in os.walk(top):
                dirs.sort()
                for name in dirs + sorted(files):
                    p = Path(root, name)
                    rel = str(p.relative_to(base))
                    yield p, rel + ("/" if p.is_dir() and not p.is_symlink() else "")
        else:
            yield top, top.name


def default_zip_name(paths: list[Path]) -> str:
    return (paths[0].name if len(paths) == 1 else (paths[0].parent.name or "archive")) + ".zip"


def _pictures(paths: list[Path]) -> list[tuple[Path, str]]:
    """(file, name inside the CBZ) of every picture in the selection, in reading order: a folder gives its pictures (below it too)
    under their path in the folder, a picture chosen on its own gives its name; with several folders each name starts with its
    folder, so two folders with a `001.jpg` do not clash. Anything that is not a picture is left out."""
    folders = [p for p in paths if p.is_dir() and not p.is_symlink()]
    out: list[tuple[Path, str]] = []
    for top in paths:
        if top.is_dir() and not top.is_symlink():
            prefix = top.name + "/" if len(folders) > 1 else ""
            found = [Path(root, n) for root, dirs, files in os.walk(top) for n in files]
            out += [(p, prefix + p.relative_to(top).as_posix()) for p in found if page_names([p.name])]
        elif top.is_file() and page_names([top.name]):
            out.append((top, top.name))
    names = [n for _, n in out]
    order = {n: i for i, n in enumerate(page_names(names))}                    # reading order: numbers compared as numbers
    return sorted(out, key=lambda item: order.get(item[1], len(order)))


def default_cbz_name(paths: list[Path]) -> str:
    return (paths[0].name if len(paths) == 1 and paths[0].is_dir() else paths[0].parent.name or "comic") + ".cbz"


def make_cbz(paths: list[Path], dest: Path, *, progress: Callable[[Progress], None] = lambda p: None,
             cancel: threading.Event | None = None) -> OpResult:
    """A comic book from pictures: the pictures of `paths` in reading order, stored as they are (they are compressed already).
    `dest` must not exist. Nothing but pictures goes in; an empty selection is an error, not an empty file."""
    cancel = cancel or threading.Event()
    res = OpResult()
    items = _pictures(paths)
    if not items:
        res.failed.append((paths[0] if paths else dest, "no pictures"))
        return res
    total = sum(p.stat().st_size for p, _ in items)
    part = dest.with_name("." + dest.name + ".kurokkuwa-part")
    done_bytes = 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_STORED) as z:
            for i, (p, name) in enumerate(items):
                if cancel.is_set():
                    raise Cancelled
                try:
                    z.write(p, name)
                    done_bytes += p.stat().st_size
                except OSError as exc:
                    res.failed.append((p, exc.strerror or str(exc)))
                progress(Progress(total_bytes=total, done_bytes=done_bytes, total_files=len(items), done_files=i + 1,
                                  current=p.name, phase="copying"))
        if res.failed:
            os.unlink(part)
            return res
        os.rename(part, dest)
        res.done.append((paths[0], dest))
    except Cancelled:
        res.cancelled = True
        _drop(part)
    except OSError as exc:
        res.failed.append((dest, exc.strerror or str(exc)))
        _drop(part)
    return res


def make_zip(paths: list[Path], dest: Path, *, progress: Callable[[Progress], None] = lambda p: None,
             cancel: threading.Event | None = None) -> OpResult:
    """Zip `paths` into `dest` (a name that must not exist; the caller picks it with `unique_name`)."""
    cancel = cancel or threading.Event()
    res = OpResult()
    items = list(_walk(paths))
    total = sum(p.lstat().st_size for p, n in items if not n.endswith("/") and not p.is_symlink())
    part = dest.with_name("." + dest.name + ".kurokkuwa-part")
    done_bytes = 0
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for i, (p, name) in enumerate(items):
                if cancel.is_set():
                    raise Cancelled
                try:
                    if p.is_symlink():
                        info = zipfile.ZipInfo(name)
                        info.create_system = 3
                        info.external_attr = 0o120777 << 16
                        z.writestr(info, os.readlink(p))
                    elif name.endswith("/"):
                        z.write(p, name)
                    else:
                        z.write(p, name)
                        done_bytes += p.stat().st_size
                except OSError as exc:
                    res.failed.append((p, exc.strerror or str(exc)))
                progress(Progress(total_bytes=total, done_bytes=done_bytes, total_files=len(items), done_files=i + 1, current=p.name, phase="copying"))
        if res.failed:
            os.unlink(part)
            return res
        os.rename(part, dest)
        res.done.append((paths[0], dest))
    except Cancelled:
        res.cancelled = True
        _drop(part)
    except OSError as exc:
        res.failed.append((dest, exc.strerror or str(exc)))
        _drop(part)
    return res


def _drop(part: Path) -> None:
    try:
        os.unlink(part)
    except OSError as exc:
        log.debug("_drop: ignored %s", exc)
