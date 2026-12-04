"""Converting a comic archive to a CBZ: a .zip, a .rar or .7z (or a .cbr, .cb7, which are the same) becomes a zip of its pages,
next to it, never over anything. A zip is copied as it is; a RAR or 7z is read page by page (through `7z`, by `CbzSource`) and
written as a zip without recompressing (images are compressed already). The result is checked before anything else happens, and
the original is left alone, or moved to a folder of copies when the owner says so. Pure: no Pygame."""
from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from kurokkuwa_core.i18n import N_, tr_var

from .comics import CbzSource

CONVERTIBLE = (".zip", ".rar", ".7z", ".cbr", ".cb7")
NOT_CONVERTIBLE, NO_PAGES, NO_SPACE, FAILED = "not-convertible", "no-pages", "no-space", "failed"
REASONS = {
    NOT_CONVERTIBLE: N_("Only a .zip, .rar, .7z, .cbr or .cb7 can be converted"),
    NO_PAGES: N_("No page could be read in this archive"),
    NO_SPACE: N_("Not enough free space"),
    FAILED: N_("The conversion failed"),
}


def reason_text(code: str) -> str:
    return tr_var(REASONS.get(code, REASONS[FAILED]))


@dataclass(frozen=True)
class ConvertResult:
    ok: bool
    reason: str = ""
    target: Path | None = None            # the CBZ made
    original: Path | None = None          # where the original went when it was moved away (else None: it stayed)


def can_convert(path: str | Path) -> bool:
    return str(path).lower().endswith(CONVERTIBLE)


def target_for(src: Path) -> Path:
    """`name.cbz` beside the archive; a name already taken gets a number (nothing is ever overwritten)."""
    target, n = src.with_suffix(".cbz"), 1
    while target.exists():
        n += 1
        target = src.with_name(f"{src.stem} ({n}).cbz")
    return target


def _safe(name: str) -> str:
    """A member name as a label: forward slashes, no empty, `.` or `..` part, never absolute."""
    parts = [p for p in PurePosixPath(name.replace("\\", "/")).parts if p not in ("/", "", ".", "..")]
    return "/".join(parts)


def convert_to_cbz(src: Path, originals_dir: Path | None = None, *, book: Callable[[Path], CbzSource] = CbzSource) -> ConvertResult:
    """Make `src.cbz` from the archive. With `originals_dir` the original is then moved there (a taken name gets a number)."""
    src = Path(src)
    if not can_convert(src) or not src.is_file():
        return ConvertResult(False, NOT_CONVERTIBLE)
    source = book(src)
    if not source.count:
        return ConvertResult(False, NO_PAGES)
    try:
        if shutil.disk_usage(src.parent).free < src.stat().st_size + 16 * 1024 * 1024:
            return ConvertResult(False, NO_SPACE)
        target = target_for(src)
        fd, tmp = tempfile.mkstemp(dir=src.parent, prefix=f".{target.name}.", suffix=".part")
        os.close(fd)
        try:
            _write(source, src, Path(tmp))
            with zipfile.ZipFile(tmp) as check:
                if check.testzip() is not None or CbzSource(Path(tmp)).count != source.count:
                    raise OSError("the new archive does not match the original")
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        moved = _put_away(src, originals_dir) if originals_dir is not None else None
    except (OSError, zipfile.BadZipFile, ValueError):
        return ConvertResult(False, FAILED)
    return ConvertResult(True, target=target, original=moved)


def _write(source: CbzSource, src: Path, out: Path) -> None:
    if zipfile.is_zipfile(src):
        shutil.copyfile(src, out)                              # already what a CBZ is: copied byte for byte
        return
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        used: set[str] = set()
        for member in source.pages:
            name = _safe(member)
            if not name or name in used:
                raise OSError(f"cannot name the page {member!r}")
            used.add(name)
            z.writestr(name, source._read(member))              # (the member names are labels: the pages keep their order)


def _put_away(src: Path, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target, n = folder / src.name, 1
    while target.exists():
        n += 1
        target = folder / f"{src.stem} ({n}){src.suffix}"
    shutil.move(str(src), target)
    return target
