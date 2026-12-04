"""Removing pages from a comic archive (CBZ only: a zip can be rewritten, RAR and 7z cannot, safely).

The archive is rewritten beside the original under a temporary name, checked, then renamed over it, so the book is
either untouched or complete. Pages are named by their member name, never by position, so a stale page list cannot make
the wrong page disappear. Nothing here knows about the screen: the result says what happened, with a reason code that
the interface turns into a sentence."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from kurokkuwa_core import log as _log
from kurokkuwa_core.i18n import N_, tr_var
from kurokkuwa_core.paths import shared_data_dir

from .comics import page_names

log = _log.get(__name__)

# Reason codes of a refusal (the interface maps each one to a translated sentence).
NOT_ZIP, NOT_WRITABLE, NO_SUCH_PAGE, NO_PAGE_LEFT, NO_SPACE, FAILED = (
    "not-zip", "not-writable", "no-such-page", "no-page-left", "no-space", "failed")


REASONS = {
    NOT_ZIP: N_("Only CBZ comics can be edited"),
    NOT_WRITABLE: N_("This file cannot be written to"),
    NO_SUCH_PAGE: N_("These pages are no longer in the file"),
    NO_PAGE_LEFT: N_("A comic needs at least one page"),
    NO_SPACE: N_("Not enough free space"),
    FAILED: N_("Could not remove the pages"),
}


def reason_text(code: str) -> str:
    return tr_var(REASONS.get(code, REASONS[FAILED]))


def page_after_removal(pages: list[str], removed, current: int) -> int:
    """Where to read on once `removed` pages are gone from `pages`: the same page if it stays, else the one before it."""
    gone = set(removed)
    if not 0 <= current < len(pages):
        return 0
    before = sum(1 for n in pages[:current] if n not in gone)
    return before if pages[current] not in gone else max(0, before - 1)


@dataclass(frozen=True)
class RemovalResult:
    ok: bool
    reason: str = ""                  # one of the codes above when `ok` is false
    removed: tuple[str, ...] = ()
    kept: tuple[str, ...] = ()        # the pages left, in reading order
    backup: Path | None = None


def can_edit(path: Path) -> str:
    """Empty when the pages of this comic can be removed, else the reason code (so a menu can show why it is disabled)."""
    path = Path(path)
    if not path.is_file() or not zipfile.is_zipfile(path):
        return NOT_ZIP
    if not os.access(path, os.W_OK) or not os.access(path.parent, os.W_OK):
        return NOT_WRITABLE
    return ""


def remove_pages(path: Path, members, backup_dir: Path | None = None) -> RemovalResult:
    """Remove the pages `members` (member names) from the comic at `path`.

    When `backup_dir` is given, the original is copied there first (a name already taken gets a number). Members that are
    not pages (`ComicInfo.xml`, …) are kept as they are, not recompressed; a `PageCount` in `ComicInfo.xml` is updated."""
    path = Path(path)
    why = can_edit(path)
    if why:
        return RemovalResult(False, why)
    wanted = set(members)
    try:
        with zipfile.ZipFile(path) as z:
            pages = page_names(z.namelist())
            if not wanted or not wanted <= set(pages):
                return RemovalResult(False, NO_SUCH_PAGE)
            kept = tuple(p for p in pages if p not in wanted)
            if not kept:
                return RemovalResult(False, NO_PAGE_LEFT)
            needed = path.stat().st_size * (2 if backup_dir and _same_disk(path, backup_dir) else 1)
            if shutil.disk_usage(path.parent).free < needed:
                return RemovalResult(False, NO_SPACE)
            backup = _backup(path, backup_dir) if backup_dir else None
            _rewrite(z, path, wanted, len(kept))
    except (OSError, zipfile.BadZipFile):
        return RemovalResult(False, FAILED)
    return RemovalResult(True, removed=tuple(sorted(wanted)), kept=kept, backup=backup)


def _same_disk(a: Path, b: Path) -> bool:
    try:
        b.mkdir(parents=True, exist_ok=True)
        return a.stat().st_dev == b.stat().st_dev
    except OSError:
        return True


def _backup(path: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target, n = folder / path.name, 1
    while target.exists():
        n += 1
        target = folder / f"{path.stem} ({n}){path.suffix}"
    shutil.copy2(path, target)
    return target


def _rewrite(src: zipfile.ZipFile, path: Path, drop: set[str], count: int) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")
    os.close(fd)
    try:
        with zipfile.ZipFile(tmp, "w") as out:
            for info in src.infolist():
                if info.filename in drop:
                    continue
                data = src.read(info)
                if info.filename.lower().endswith("comicinfo.xml"):
                    data = _with_page_count(data, count)
                out.writestr(info, data, compress_type=info.compress_type)
        with zipfile.ZipFile(tmp) as check:
            if check.testzip() is not None or len(check.infolist()) != len(src.infolist()) - len(drop):
                raise OSError("the rewritten archive does not match")
        shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _with_page_count(xml: bytes, count: int) -> bytes:
    text = xml.decode("utf-8", "surrogateescape")
    text = re.sub(r"(<PageCount>)\s*\d+\s*(</PageCount>)", rf"\g<1>{count}\g<2>", text)
    return text.encode("utf-8", "surrogateescape")


KEEP_DAYS = {"week": 7, "month": 30, "quarter": 90, "never": None}      # the values of the `comics.backup_keep` setting


def backup_folder(data_dir: Path | None = None) -> Path:
    return (Path(data_dir) if data_dir else shared_data_dir()) / "comic-backups"


def purge_backups(folder: Path, keep: str, now: float | None = None) -> int:
    """Delete the copies in `folder` older than the `comics.backup_keep` choice `keep`; returns how many went.

    Only files directly inside the folder are touched, and only comic files (never anything else the owner may have put there)."""
    days = KEEP_DAYS.get(keep)
    folder = Path(folder)
    if days is None or not folder.is_dir():
        return 0
    limit = (time.time() if now is None else now) - days * 86400
    gone = 0
    for f in folder.iterdir():
        try:
            if f.is_file() and not f.is_symlink() and f.suffix.lower() == ".cbz" and f.stat().st_mtime < limit:
                f.unlink()
                gone += 1
        except OSError as exc:
            log.warning("cannot purge %s: %s", f, exc)
    return gone
