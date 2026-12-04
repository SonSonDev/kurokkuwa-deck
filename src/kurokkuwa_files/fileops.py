"""File operations: copy, move, rename, create, delete. Standard library only, no Pygame, safe by construction.

Rules (they come from the project's data-safety policy, and the tests check each one):
- nothing is ever overwritten silently: an existing destination is a *conflict* the caller must answer;
- a file is written under a temporary name and renamed into place when complete and verified, so a name never holds a
  half-written file, even after a crash or a cancel;
- across volumes a move is copy, verify, then delete the source, per file: a source is never removed before its copy is
  verified (size, or a full checksum if asked);
- errors are values (`OpResult.failed`), one item failing does not stop the others;
- work can be cancelled between two chunks and reports progress.
Long operations run in a worker thread (see `jobs.py`); everything here is synchronous and takes callbacks.
"""
from __future__ import annotations

import errno
import hashlib
import os
import shutil
import stat
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

CHUNK = 1 << 20
PART_SUFFIX = ".kurokkuwa-part"
_DOUBLE_EXT = (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst")


class Decision(Enum):
    REPLACE = "replace"      # files only: the existing file is replaced by the new one (atomically)
    KEEP_BOTH = "keep_both"  # the new item gets a free name: "photo (1).jpg"
    MERGE = "merge"          # folders only: copy the content into the existing folder, asking again for each clash
    SKIP = "skip"
    CANCEL = "cancel"        # stop the whole operation


@dataclass(frozen=True)
class Conflict:
    src: Path
    dst: Path
    src_is_dir: bool
    dst_is_dir: bool

    @property
    def allowed(self) -> tuple[Decision, ...]:
        if self.src_is_dir and self.dst_is_dir:
            return (Decision.MERGE, Decision.KEEP_BOTH, Decision.SKIP, Decision.CANCEL)
        if self.src_is_dir or self.dst_is_dir:  # a file against a folder: never replace one by the other
            return (Decision.KEEP_BOTH, Decision.SKIP, Decision.CANCEL)
        return (Decision.REPLACE, Decision.KEEP_BOTH, Decision.SKIP, Decision.CANCEL)


@dataclass(frozen=True)
class Answer:
    decision: Decision
    remember: bool = False  # apply to the following conflicts of the same operation


@dataclass
class Progress:
    total_bytes: int = 0
    done_bytes: int = 0
    total_files: int = 0
    done_files: int = 0
    current: str = ""
    phase: str = "scanning"  # scanning, copying, verifying, removing
    percent: float | None = None   # 0..1 when the work knows its progress as a share (a video being made), else None


@dataclass
class OpResult:
    done: list[tuple[Path, Path]] = field(default_factory=list)       # (source, final destination)
    skipped: list[tuple[Path, str]] = field(default_factory=list)
    failed: list[tuple[Path, str]] = field(default_factory=list)
    cancelled: bool = False

    @property
    def ok(self) -> bool:
        return not self.failed and not self.cancelled


class Cancelled(Exception):
    pass


# ---- names ---------------------------------------------------------------------------------
def validate_name(name: str) -> str | None:
    """Why `name` cannot be a file name (None if it can). The texts are translated by the caller's catalog."""
    if not name.strip():
        return "empty"
    if name in (".", "..") or "/" in name or "\0" in name:
        return "invalid"
    if len(name.encode("utf-8")) > 255:
        return "too long"
    return None


def split_ext(name: str) -> tuple[str, str]:
    low = name.lower()
    for ext in _DOUBLE_EXT:
        if low.endswith(ext) and len(name) > len(ext):
            return name[:-len(ext)], name[-len(ext):]
    stem, ext = os.path.splitext(name)
    return (name, "") if not stem else (stem, ext)


def unique_name(directory: Path, name: str) -> Path:
    """`directory/name`, or `directory/name (1).ext`, `(2)`… the first one that does not exist."""
    candidate = directory / name
    if not os.path.lexists(candidate):
        return candidate
    stem, ext = split_ext(name)
    n = 1
    while True:
        candidate = directory / f"{stem} ({n}){ext}"
        if not os.path.lexists(candidate):
            return candidate
        n += 1


def is_inside(child: Path, parent: Path) -> bool:
    """True if `child` is `parent` or lies below it (symbolic links resolved)."""
    try:
        c, p = Path(os.path.realpath(child)), Path(os.path.realpath(parent))
    except OSError:
        return False
    return c == p or p in c.parents


# ---- simple operations -----------------------------------------------------------------------
def rename(path: Path, new_name: str) -> Path:
    """Rename inside the same folder. Never overwrites: FileExistsError if the name is taken."""
    problem = validate_name(new_name)
    if problem:
        raise ValueError(problem)
    target = path.with_name(new_name)
    if target == path:
        return path
    if os.path.lexists(target) and not _same_file_ignoring_case(path, target):
        raise FileExistsError(str(target))
    os.rename(path, target)
    return target


def _same_file_ignoring_case(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def make_dir(parent: Path, name: str) -> Path:
    problem = validate_name(name)
    if problem:
        raise ValueError(problem)
    target = parent / name
    os.mkdir(target)  # FileExistsError if taken
    return target


def make_file(parent: Path, name: str) -> Path:
    problem = validate_name(name)
    if problem:
        raise ValueError(problem)
    target = parent / name
    with open(target, "x"):
        pass
    return target


def measure(paths: list[Path]) -> tuple[int, int]:
    """(bytes, files) under `paths`, links not followed."""
    size = files = 0
    for p in paths:
        for root, dirs, names in os.walk(p, followlinks=False) if p.is_dir() and not p.is_symlink() else [(str(p.parent), [], [p.name])]:
            for n in names:
                try:
                    st = os.lstat(os.path.join(root, n))
                except OSError as exc:
                    log.debug("measure: ignored %s", exc)
                    continue
                files += 1
                size += st.st_size if stat.S_ISREG(st.st_mode) else 0
    return size, files


def delete_permanently(paths: list[Path], cancel: threading.Event | None = None) -> OpResult:
    """Delete for good (no trash). Folders recursively, links as links."""
    res = OpResult()
    for p in paths:
        if cancel and cancel.is_set():
            res.cancelled = True
            break
        try:
            if p.is_dir() and not p.is_symlink():
                shutil.rmtree(p)
            else:
                os.unlink(p)
            res.done.append((p, p))
        except OSError as exc:
            res.failed.append((p, exc.strerror or str(exc)))
    return res


# ---- copy and move -----------------------------------------------------------------------------
class Transfer:
    """Copy or move `sources` into `dst_dir`.

    `ask(conflict) -> Answer` is called for every name that already exists at the destination (it may block: the UI
    answers from another thread). `verify`: "size" (default) or "full" (checksum) before a source is removed."""

    def __init__(self, kind: str, sources: list[Path], dst_dir: Path, *, ask: Callable[[Conflict], Answer],
                 progress: Callable[[Progress], None] = lambda p: None, cancel: threading.Event | None = None,
                 verify: str = "size", report_interval: float = 0.05):
        assert kind in ("copy", "move")
        self.kind, self.sources, self.dst_dir = kind, [Path(s) for s in sources], Path(dst_dir)
        self.ask, self.progress, self.cancel, self.verify = ask, progress, cancel or threading.Event(), verify
        self.result = OpResult()
        self.prog = Progress()
        self._remembered: Decision | None = None
        self._last_report = 0.0
        self._interval = report_interval  # seconds between progress reports (0: after every chunk)

    # --- reporting
    def _report(self, force: bool = False) -> None:
        now = time.monotonic()
        if force or now - self._last_report >= self._interval:
            self._last_report = now
            self.progress(self.prog)

    def _check_cancel(self) -> None:
        if self.cancel.is_set():
            raise Cancelled

    # --- entry point
    def run(self) -> OpResult:
        try:
            if not self.dst_dir.is_dir():
                self.result.failed += [(s, "the destination is not a folder") for s in self.sources]
                return self.result
            self.prog.total_bytes, self.prog.total_files = measure(self.sources)
            self.prog.phase = "copying"
            self._report(True)
            for src in self.sources:
                self._check_cancel()
                self._top_level(src)
        except Cancelled:
            self.result.cancelled = True
        self.prog.phase = "done"
        self._report(True)
        return self.result

    # --- one source
    def _top_level(self, src: Path) -> None:
        if not os.path.lexists(src):
            self.result.failed.append((src, "no longer exists"))
            return
        if src.is_dir() and not src.is_symlink() and is_inside(self.dst_dir, src):
            self.result.failed.append((src, "a folder cannot be put inside itself"))
            return
        same_folder = os.path.realpath(src.parent) == os.path.realpath(self.dst_dir)
        if same_folder and self.kind == "move":
            self.result.skipped.append((src, "already in this folder"))
            return
        dst = self.dst_dir / src.name
        if same_folder:  # copying next to the original: a free name, no question to ask
            dst = unique_name(self.dst_dir, src.name)
        self._item(src, dst)

    def _decide(self, src: Path, dst: Path) -> Decision:
        conflict = Conflict(src, dst, src.is_dir() and not src.is_symlink(), dst.is_dir() and not dst.is_symlink())
        if self._remembered and self._remembered in conflict.allowed:
            return self._remembered
        answer = self.ask(conflict)
        if answer.decision not in conflict.allowed:
            raise ValueError(f"{answer.decision} is not allowed for this conflict")
        if answer.remember:
            self._remembered = answer.decision
        return answer.decision

    def _item(self, src: Path, dst: Path) -> None:
        """Transfer `src` to the exact path `dst` (asking first if it exists)."""
        self._check_cancel()
        merge = False
        if os.path.lexists(dst):
            d = self._decide(src, dst)
            if d is Decision.CANCEL:
                raise Cancelled
            if d is Decision.SKIP:
                self.result.skipped.append((src, "already exists"))
                self._advance(src)
                return
            if d is Decision.KEEP_BOTH:
                dst = unique_name(dst.parent, dst.name)
            merge = d is Decision.MERGE
        try:
            if src.is_symlink():
                self._link(src, dst)
            elif src.is_dir():
                self._folder(src, dst, merge)
            elif stat.S_ISREG(os.lstat(src).st_mode):
                self._file(src, dst)
            else:
                self.result.skipped.append((src, "not a regular file"))
                return
        except Cancelled:
            raise
        except OSError as exc:
            self.result.failed.append((src, exc.strerror or str(exc)))

    def _advance(self, src: Path) -> None:
        size, files = measure([src])
        self.prog.done_bytes += size
        self.prog.done_files += files
        self._report()

    # --- links, files, folders
    def _link(self, src: Path, dst: Path) -> None:
        if os.path.lexists(dst):
            os.unlink(dst)
        os.symlink(os.readlink(src), dst)
        if self.kind == "move":
            os.unlink(src)
        self.prog.done_files += 1
        self.result.done.append((src, dst))

    def _file(self, src: Path, dst: Path) -> None:
        if self.kind == "move" and not os.path.lexists(dst):
            try:
                os.rename(src, dst)          # same volume: instant and atomic
                self._advance_known(os.lstat(dst).st_size)
                self.result.done.append((src, dst))
                return
            except OSError as exc:
                if exc.errno != errno.EXDEV:
                    raise
        self._copy_file(src, dst)
        if self.kind == "move":
            self.prog.phase = "removing"
            os.unlink(src)
            self.prog.phase = "copying"
        self.result.done.append((src, dst))

    def _advance_known(self, size: int) -> None:
        self.prog.done_bytes += size
        self.prog.done_files += 1
        self._report()

    def _copy_file(self, src: Path, dst: Path) -> None:
        tmp = dst.with_name(f".{dst.name}{PART_SUFFIX}")
        self.prog.current = src.name
        try:
            with open(src, "rb") as fin, open(tmp, "wb") as fout:
                while True:
                    self._check_cancel()
                    chunk = fin.read(CHUNK)
                    if not chunk:
                        break
                    fout.write(chunk)
                    self.prog.done_bytes += len(chunk)
                    self._report()
                fout.flush()
                os.fsync(fout.fileno())
            shutil.copystat(src, tmp)
            self._verify(src, tmp)
            os.replace(tmp, dst)             # appears under its name only when complete and verified
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError as exc:
                log.debug("_copy_file: ignored %s", exc)
            raise
        self.prog.done_files += 1
        self._report()

    def _verify(self, src: Path, copy: Path) -> None:
        self.prog.phase = "verifying"
        try:
            if os.path.getsize(src) != os.path.getsize(copy):
                raise OSError(errno.EIO, "the copy has a different size")
            if self.verify == "full" and _digest(src, self.cancel) != _digest(copy, self.cancel):
                raise OSError(errno.EIO, "the copy differs from the original")
        finally:
            self.prog.phase = "copying"

    def _folder(self, src: Path, dst: Path, merge: bool) -> None:
        if self.kind == "move" and not merge:
            try:
                size, files = measure([src])
                os.rename(src, dst)          # same volume: the whole folder in one atomic step
                self._advance_known(size)
                self.prog.done_files += files - 1
                self.result.done.append((src, dst))
                return
            except OSError as exc:
                if exc.errno != errno.EXDEV:
                    raise
        if not merge:
            os.mkdir(dst)
        before = (len(self.result.failed), len(self.result.skipped), self.result.cancelled)
        for child in sorted(os.listdir(src)):
            self._check_cancel()
            self._item(src / child, dst / child)
        try:
            shutil.copystat(src, dst)
        except OSError as err:
            log.debug("_folder: ignored %s", err)
        incomplete = (len(self.result.failed), len(self.result.skipped)) != before[:2]
        if self.kind == "move" and not incomplete:
            try:
                os.rmdir(src)                # only an empty folder: nothing the user did not move is lost
            except OSError as err:
                log.debug("_folder: ignored %s", err)
        self.result.done.append((src, dst))


def _digest(path: Path, cancel: threading.Event) -> str:
    h = hashlib.blake2b()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            if cancel.is_set():
                raise Cancelled
            h.update(chunk)
    return h.hexdigest()
