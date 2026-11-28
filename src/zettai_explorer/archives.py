"""Reading and extracting archives (zip, tar and its compressions, 7z) safely. Standard library for zip and tar, the `7z`
program for 7z. No window, no explorer: paths in, members and files out.

Safety, in one place:
* a member name that is absolute, contains `..`, a NUL or a drive letter is refused, and nothing is ever written outside the
  destination, not even through a link that already exists there (`safe_target`);
* links, devices and other special members are not extracted (they are counted as skipped);
* an archive that claims too many members, too many bytes, or an absurd compression ratio is refused before anything is
  written, and while writing a member may not grow past what it declared (a lying header cannot fill the disk);
* the free space is checked first; the extraction goes into a hidden `.part` folder that is renamed at the end, removed on
  failure or cancel;
* encrypted archives are reported (`encrypted`), never guessed at."""
from __future__ import annotations

import os
import posixpath
import shutil
import subprocess
import tarfile
import threading
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from .fileops import Cancelled, OpResult, Progress, unique_name

MAX_MEMBERS = 200_000
CHUNK = 1 << 20
_TAR_SUFFIXES = (".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tbz", ".tar.xz", ".txz")


def archive_kind(name: str) -> str | None:
    low = name.lower()
    if low.endswith(".zip"):
        return "zip"
    if low.endswith(_TAR_SUFFIXES):
        return "tar"
    if low.endswith(".7z"):
        return "7z"
    return None


def stem_of(name: str) -> str:
    low = name.lower()
    for suffix in sorted((".zip", ".7z", *_TAR_SUFFIXES), key=len, reverse=True):
        if low.endswith(suffix):
            return name[: -len(suffix)] or name
    return name


class ArchiveError(Exception):
    """`reason` is one of: encrypted, corrupt, unsupported, missing_tool, too_many, too_big, too_dense, no_space, unsafe."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason, self.detail = reason, detail


@dataclass(frozen=True)
class Member:
    name: str              # posix path inside the archive, no leading or trailing slash
    is_dir: bool
    size: int = 0
    mtime: float = 0.0
    kind: str = "file"     # "file", "dir", "link" or "special"
    encrypted: bool = False

    @property
    def extractable(self) -> bool:
        return self.kind in ("file", "dir")


@dataclass(frozen=True)
class Limits:
    max_total: int = 4 * 1024 ** 3
    max_ratio: int = 400        # uncompressed / compressed, only judged for archives that unpack to more than `ratio_from`
    ratio_from: int = 256 * 1024 ** 2
    max_members: int = MAX_MEMBERS


# --- names -------------------------------------------------------------------------------------------------------------

def clean_name(raw: str) -> str | None:
    """A member name as a safe relative posix path, or None if it must be refused."""
    name = raw.replace("\\", "/")
    if "\x00" in name or name.startswith("/") or (len(name) > 1 and name[1] == ":" and name[0].isalpha()):
        return None
    parts = [p for p in PurePosixPath(name).parts if p not in ("", ".")]
    if not parts or ".." in parts:
        return None
    return "/".join(parts)


def safe_target(dest: Path, name: str) -> Path:
    """Where `name` goes under `dest`; raises ArchiveError("unsafe") if that would be outside, or through a link."""
    clean = clean_name(name)
    if clean is None:
        raise ArchiveError("unsafe", name)
    target = dest.joinpath(*clean.split("/"))
    base = os.path.realpath(dest)
    check = target.parent
    while check != dest and check != check.parent:       # no folder on the way may be a link
        if check.is_symlink():
            raise ArchiveError("unsafe", name)
        check = check.parent
    if not os.path.realpath(target.parent).startswith(base):
        raise ArchiveError("unsafe", name)
    if target.is_symlink():
        raise ArchiveError("unsafe", name)
    return target


# --- backends ------------------------------------------------------------------------------------------------------------

class _Backend:
    refused = 0              # members left out because their names were unsafe

    def members(self) -> list[Member]: ...
    def open_member(self, member: Member): ...      # a binary file-like object
    def compressed_size(self) -> int: ...


class _Zip(_Backend):
    def __init__(self, path: Path):
        try:
            self.z = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError, EOFError, NotImplementedError) as exc:
            raise ArchiveError("corrupt", str(exc)) from exc
        self.path = path
        self.infos = {}

    def members(self) -> list[Member]:
        out = []
        for info in self.z.infolist():
            name = info.filename
            is_dir = name.endswith("/")
            clean = clean_name(name)
            if clean is None:
                self.refused += 1
                continue
            mode = (info.external_attr >> 16) & 0o170000
            kind = "dir" if is_dir else "link" if mode == 0o120000 else "special" if mode and mode not in (0o100000, 0o040000) else "file"
            d = info.date_time
            try:
                import time
                mtime = time.mktime((*d, 0, 0, -1))
            except (OverflowError, ValueError):
                mtime = 0.0
            m = Member(clean, is_dir, info.file_size, mtime, kind, bool(info.flag_bits & 1))
            self.infos[clean] = info
            out.append(m)
        return out

    def open_member(self, member: Member):
        return self.z.open(self.infos[member.name])

    def compressed_size(self) -> int:
        return max(1, sum(i.compress_size for i in self.z.infolist()))


class _Tar(_Backend):
    def __init__(self, path: Path):
        try:
            self.t = tarfile.open(path, "r:*")
        except (tarfile.TarError, OSError, EOFError) as exc:
            raise ArchiveError("corrupt", str(exc)) from exc
        self.path = path
        self.infos = {}

    def members(self) -> list[Member]:
        out = []
        try:
            for info in self.t:
                clean = clean_name(info.name)
                if clean is None:
                    self.refused += 1
                    continue
                kind = "dir" if info.isdir() else "file" if info.isreg() else "link" if (info.issym() or info.islnk()) else "special"
                out.append(Member(clean, info.isdir(), info.size if info.isreg() else 0, float(info.mtime), kind))
                self.infos[clean] = info
                if len(out) > MAX_MEMBERS + 1:
                    break
        except (tarfile.TarError, OSError, EOFError) as exc:
            raise ArchiveError("corrupt", str(exc)) from exc
        return out

    def open_member(self, member: Member):
        f = self.t.extractfile(self.infos[member.name])
        if f is None:
            raise ArchiveError("unsupported", member.name)
        return f

    def compressed_size(self) -> int:
        try:
            return max(1, os.path.getsize(self.path))
        except OSError:
            return 1


class _SevenZip(_Backend):
    """Listing through `7z l -slt`; extraction by running `7z x` into a private folder and checking the result."""

    def __init__(self, path: Path, run: Callable | None = None):
        self.path = path
        self._run = run or (lambda cmd, **kw: subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=kw.get("timeout", 120)))
        self._cmd = shutil.which("7z") or shutil.which("7za") or shutil.which("7zr")
        if self._cmd is None and run is None:
            raise ArchiveError("missing_tool", "7z")
        self._cmd = self._cmd or "7z"
        self._members: list[Member] | None = None

    def members(self) -> list[Member]:
        res = self._run([self._cmd, "l", "-slt", "-ba", "-sccUTF-8", "--", str(self.path)])
        text = res.stdout.decode("utf-8", "replace")
        if res.returncode not in (0, 1):
            err = res.stderr.decode("utf-8", "replace") + text
            sealed = "password" in err.lower() or res.returncode == 255      # 7z asks for the password of an encrypted listing
            raise ArchiveError("encrypted" if sealed else "corrupt", err.strip()[-200:])
        out, block = [], {}
        for line in text.splitlines() + [""]:
            if line.strip() == "":
                if "Path" in block:
                    clean = clean_name(block["Path"])
                    if clean is None:
                        self.refused += 1
                    attrs = block.get("Attributes", "")
                    is_dir = block.get("Folder") == "+" or attrs.startswith("D")
                    if clean:
                        kind = "dir" if is_dir else "link" if "l" in attrs[:2] or attrs.startswith("L") else "file"
                        try:
                            mtime = __import__("time").mktime(__import__("time").strptime(block.get("Modified", "")[:19], "%Y-%m-%d %H:%M:%S"))
                        except (ValueError, OverflowError):
                            mtime = 0.0
                        out.append(Member(clean, is_dir, int(block.get("Size") or 0) if not is_dir else 0, mtime, kind, block.get("Encrypted") == "+"))
                block = {}
            elif " = " in line:
                k, _, v = line.partition(" = ")
                block[k.strip()] = v.strip()
        self._members = out
        return out

    def open_member(self, member: Member):
        import io
        res = self._run([self._cmd, "x", "-so", "-y", "--", str(self.path), member.name])
        if res.returncode != 0:
            raise ArchiveError("corrupt", res.stderr.decode("utf-8", "replace").strip()[-200:])
        return io.BytesIO(res.stdout)

    def compressed_size(self) -> int:
        try:
            return max(1, os.path.getsize(self.path))
        except OSError:
            return 1


# --- the archive ---------------------------------------------------------------------------------------------------------

class Archive:
    def __init__(self, path: str | Path, *, run: Callable | None = None):
        self.path = Path(path)
        kind = archive_kind(self.path.name)
        if kind is None:
            raise ArchiveError("unsupported", self.path.name)
        self.kind = kind
        self._b: _Backend = {"zip": _Zip, "tar": _Tar}.get(kind, lambda p: _SevenZip(p, run))(self.path)
        self.members: list[Member] = self._b.members()
        self.refused = self._b.refused
        self._index = {m.name: m for m in self.members}
        self._dirs = self._build_dirs()

    def _build_dirs(self) -> dict[str, dict[str, Member]]:
        """{folder: {child name: Member}}, with the folders the paths imply even when the archive lists no entry for them."""
        tree: dict[str, dict[str, Member]] = {"": {}}
        for m in self.members:
            parts = m.name.split("/")
            for i in range(len(parts) - 1):
                folder = "/".join(parts[:i])
                child = "/".join(parts[:i + 1])
                tree.setdefault(folder, {}).setdefault(child, Member(child, True, 0, m.mtime, "dir"))
                tree.setdefault(child, {})
            parent = "/".join(parts[:-1])
            tree.setdefault(parent, {})[m.name] = m
            if m.is_dir:
                tree.setdefault(m.name, {})
        return tree

    def close(self) -> None:
        closer = getattr(getattr(self._b, "z", None) or getattr(self._b, "t", None), "close", None)
        if closer:
            closer()

    def __enter__(self) -> "Archive":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # --- browsing
    def listdir(self, inner: str = "") -> list[Member] | None:
        """The direct children of a folder of the archive ("" = its top), or None if there is no such folder."""
        children = self._dirs.get(inner.strip("/"))
        return None if children is None else list(children.values())

    def member(self, name: str) -> Member | None:
        return self._index.get(name)

    @property
    def encrypted(self) -> bool:
        return any(m.encrypted for m in self.members)

    def read(self, name: str, limit: int = 8 * 1024 * 1024) -> bytes:
        m = self._index.get(name)
        if m is None or m.is_dir or not m.extractable:
            raise ArchiveError("unsupported", name)
        if m.encrypted:
            raise ArchiveError("encrypted", name)
        with self._b.open_member(m) as f:
            return f.read(limit + 1)[:limit]

    # --- checks
    def check(self, names: list[str] | None, limits: Limits) -> list[Member]:
        """The members that would be extracted; raises ArchiveError if the archive breaks a limit or is encrypted."""
        if len(self.members) > limits.max_members:
            raise ArchiveError("too_many", str(len(self.members)))
        chosen = self._select(names)
        if any(m.encrypted for m in chosen if not m.is_dir):
            raise ArchiveError("encrypted")
        total = sum(m.size for m in chosen if m.kind == "file")
        if total > limits.max_total:
            raise ArchiveError("too_big", str(total))
        if total > limits.ratio_from and total / self._b.compressed_size() > limits.max_ratio:
            raise ArchiveError("too_dense", f"{total // self._b.compressed_size()}:1")
        return chosen

    def _select(self, names: list[str] | None) -> list[Member]:
        if not names:
            return list(self.members)
        wanted = [n.strip("/") for n in names]
        out = []
        for m in self.members:
            if any(m.name == w or m.name.startswith(w + "/") for w in wanted):
                out.append(m)
        for w in wanted:                                     # an implied folder has no member of its own: its children are enough
            pass
        return out

    # --- extraction
    def extract(self, dest: Path, names: list[str] | None = None, *, limits: Limits = Limits(), cancel: threading.Event | None = None,
                progress: Callable[[Progress], None] = lambda p: None, strip: str = "") -> OpResult:
        """Extract into a new folder `dest` (must not exist). `names`: only these members and what is inside them.
        `strip`: a folder prefix removed from the names (extracting from inside a folder of the archive)."""
        cancel = cancel or threading.Event()
        res = OpResult()
        chosen = self.check(names, limits)
        need = sum(m.size for m in chosen if m.kind == "file")
        free = shutil.disk_usage(dest.parent).free
        if need > free:
            raise ArchiveError("no_space", f"{need} > {free}")
        if self.kind == "7z":
            return self._extract_7z(dest, names, chosen, need, cancel, progress, res)
        part = dest.with_name("." + dest.name + ".zettai-part")
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir(parents=True)
        done_bytes = 0
        try:
            for i, m in enumerate(chosen):
                if cancel.is_set():
                    raise Cancelled
                name = m.name[len(strip):].lstrip("/") if strip and m.name.startswith(strip) else m.name
                if not name:
                    continue
                if not m.extractable:
                    res.skipped.append((Path(m.name), "link or special file"))
                    continue
                try:
                    target = safe_target(part, name)
                except ArchiveError as exc:
                    res.failed.append((Path(m.name), exc.reason))
                    continue
                if m.is_dir:
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                written = 0
                with self._b.open_member(m) as src, open(target, "wb") as out:
                    while chunk := src.read(CHUNK):
                        written += len(chunk)
                        if written > m.size + 16 or done_bytes + written > limits.max_total:
                            raise ArchiveError("too_big", m.name)           # the header lied about the size
                        out.write(chunk)
                        if cancel.is_set():
                            raise Cancelled
                done_bytes += written
                if m.mtime:
                    os.utime(target, (m.mtime, m.mtime))
                res.done.append((Path(m.name), target))
                progress(Progress(total_bytes=need, done_bytes=done_bytes, total_files=len(chosen), done_files=i + 1, current=m.name.rsplit("/", 1)[-1],
                                  phase="copying"))
            if res.failed:
                shutil.rmtree(part, ignore_errors=True)
                return res
            os.rename(part, dest)
            res.done = [(s, dest / t.relative_to(part)) for s, t in res.done]
        except Cancelled:
            res.cancelled = True
            shutil.rmtree(part, ignore_errors=True)
        except BaseException:
            shutil.rmtree(part, ignore_errors=True)
            raise
        return res

    def _extract_7z(self, dest, names, chosen, need, cancel, progress, res) -> OpResult:
        part = dest.with_name("." + dest.name + ".zettai-part")
        shutil.rmtree(part, ignore_errors=True)
        part.mkdir(parents=True)
        cmd = [self._b._cmd, "x", "-y", "-aos", f"-o{part}", "--", str(self.path)] + ([] if not names else [n.strip("/") for n in names])
        progress(Progress(total_bytes=need, total_files=len(chosen), phase="copying", current=self.path.name))
        try:
            run = self._b._run(cmd, timeout=3600)
            if cancel.is_set():
                res.cancelled = True
                shutil.rmtree(part, ignore_errors=True)
                return res
            if run.returncode not in (0, 1):
                raise ArchiveError("corrupt", run.stderr.decode("utf-8", "replace").strip()[-200:])
            total = _sanitize_tree(part, res)
            if total > Limits().max_total:
                raise ArchiveError("too_big", str(total))
            os.rename(part, dest)
            res.done.append((self.path, dest))
        except BaseException:
            shutil.rmtree(part, ignore_errors=True)
            raise
        return res


def _sanitize_tree(root: Path, res: OpResult) -> int:
    """After a 7z extraction: remove anything that is not a plain file or folder (links, devices); returns the bytes kept."""
    total = 0
    for dirpath, dirs, files in os.walk(root):
        for n in list(dirs) + files:
            p = Path(dirpath, n)
            if p.is_symlink() or (not p.is_dir() and not p.is_file()):
                p.unlink()
                res.skipped.append((p, "link or special file"))
            elif p.is_file():
                total += p.stat().st_size
    return total


def default_extract_dir(archive: Path) -> Path:
    """A free folder name next to the archive, named after it: `photos.zip` → `photos`, `photos (1)`…"""
    return unique_name(archive.parent, stem_of(archive.name))
