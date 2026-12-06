"""The freedesktop.org trash: move to the trash, list, restore, empty. Pure (standard library), the folders are injectable.

Layout (https://specifications.freedesktop.org/trash-spec/): `files/` holds the trashed items, `info/<name>.trashinfo`
the original path and the deletion date. The home trash is `~/.local/share/Trash`; a file on another volume goes to
`<volume>/.Trash-<uid>` (rename is atomic and cheap), and when that is not possible the item is copied into the home trash.
A restore never overwrites: if the original name is taken the item comes back under a free name.
"""
from __future__ import annotations

import contextlib
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

from .fileops import OpResult, Transfer, Answer, Decision, unique_name
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)


@dataclass(frozen=True)
class TrashEntry:
    name: str                 # name inside files/
    original: Path            # where it was
    deleted: float            # timestamp
    size: int
    is_dir: bool
    trash_dir: Path           # the trash it lives in

    @property
    def path(self) -> Path:
        return self.trash_dir / "files" / self.name


def default_home_trash() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return Path(base) / "Trash"


def _mount_point(path: Path) -> Path:
    p = Path(os.path.realpath(path))
    dev = os.lstat(p).st_dev
    while p != p.parent and os.lstat(p.parent).st_dev == dev:
        p = p.parent
    return p


class Trash:
    def __init__(self, home_trash: Path | None = None, uid: int | None = None, volumes=lambda: []):
        self.home = Path(home_trash) if home_trash else default_home_trash()
        self.uid = os.getuid() if uid is None else uid
        self._volumes = volumes          # callable: mount points of removable volumes to look into
        self.on_purged = lambda originals: None       # the application sets it: where deleted items were (the vault)
        self._batch: list[Path] | None = None
        self.shown = lambda original: True            # the application sets it: what the screens may list (the vault)

    # --- which trash for a path
    def _trash_for(self, path: Path) -> Path:
        """The home trash for files on the home volume, else `<volume>/.Trash-<uid>` (the spec's per-volume trash)."""
        try:
            anchor = self.home
            while not anchor.exists():
                anchor = anchor.parent
            if os.lstat(anchor).st_dev == os.lstat(path.parent).st_dev:
                return self.home
            return _mount_point(path.parent) / f".Trash-{self.uid}"
        except OSError:
            return self.home

    @staticmethod
    def _prepare(trash: Path) -> None:
        for sub in ("files", "info"):
            (trash / sub).mkdir(parents=True, exist_ok=True)
        os.chmod(trash, 0o700)

    # --- trashing
    def trash(self, path: Path, now: float | None = None) -> TrashEntry:
        """Move `path` to the trash and return its entry. Raises OSError if it cannot be done."""
        path = Path(os.path.abspath(path))
        if not os.path.lexists(path):
            raise FileNotFoundError(str(path))
        trash = self._trash_for(path)
        try:
            self._prepare(trash)
        except OSError:
            trash = self.home
            self._prepare(trash)
        target = unique_name(trash / "files", path.name)
        info = trash / "info" / (target.name + ".trashinfo")
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now))
        size = _size(path)
        is_dir = path.is_dir() and not path.is_symlink()
        # the info file first: an item without info would be orphaned, an info without item is harmless and cleaned up
        info.write_text(f"[Trash Info]\nPath={quote(str(path))}\nDeletionDate={stamp}\n", encoding="utf-8")
        try:
            try:
                os.rename(path, target)
            except OSError:   # another volume and no usable trash there: copy into the trash, then remove
                res = Transfer("move", [path], target.parent, ask=lambda c: Answer(Decision.KEEP_BOTH)).run()
                if not res.ok:
                    raise OSError(res.failed[0][1] if res.failed else "could not move to the trash")
                moved = res.done[0][1]
                if moved != target:
                    os.rename(moved, target)
        except OSError:
            try:
                info.unlink()
            except OSError as exc:
                log.debug("trash: ignored %s", exc)
            raise
        return TrashEntry(target.name, path, time.mktime(time.strptime(stamp, "%Y-%m-%dT%H:%M:%S")), size, is_dir, trash)

    # --- reading
    def _trash_dirs(self) -> list[Path]:
        dirs = [self.home]
        for v in self._volumes():
            for cand in (Path(v) / f".Trash-{self.uid}", Path(v) / ".Trash" / str(self.uid)):
                if (cand / "info").is_dir() and cand not in dirs:
                    dirs.append(cand)
        return dirs

    def entries(self) -> list[TrashEntry]:
        """Everything in the trash(es), most recently deleted first."""
        out = []
        for trash in self._trash_dirs():
            info_dir = trash / "info"
            if not info_dir.is_dir():
                continue
            for info in info_dir.glob("*.trashinfo"):
                name = info.name[:-len(".trashinfo")]
                item = trash / "files" / name
                if not os.path.lexists(item):
                    continue
                meta = _read_info(info)
                if meta is None:
                    continue
                original, deleted = meta
                if not original.is_absolute():  # a volume trash may store paths relative to the volume
                    original = trash.parent / original
                out.append(TrashEntry(name, original, deleted, _size(item), item.is_dir() and not item.is_symlink(), trash))
        return sorted(out, key=lambda e: e.deleted, reverse=True)

    # --- restoring and emptying
    def restore(self, entry: TrashEntry) -> Path:
        """Put the item back where it was, under a free name if that place is taken. Returns the final path."""
        dest = unique_name(entry.original.parent, entry.original.name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.rename(entry.path, dest)
        except OSError:
            res = Transfer("move", [entry.path], dest.parent, ask=lambda c: Answer(Decision.KEEP_BOTH)).run()
            if not res.ok:
                raise OSError(res.failed[0][1] if res.failed else "could not restore")
            moved = res.done[0][1]
            if moved != dest:
                os.rename(moved, dest)
        self._drop_info(entry)
        return dest

    def purge(self, entry: TrashEntry) -> None:
        """Delete one item for good."""
        p = entry.path
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            os.unlink(p)
        self._drop_info(entry)
        if self._batch is None:
            self.on_purged([entry.original])
        else:
            self._batch.append(entry.original)

    @contextlib.contextmanager
    def batch(self):
        """Several purges, one `on_purged` at the end."""
        outer, self._batch = self._batch, []
        try:
            yield
        finally:
            done, self._batch = self._batch, outer
            if done:
                self.on_purged(done)

    def empty(self) -> OpResult:
        res = OpResult()
        with self.batch():
            for e in self.entries():
                try:
                    self.purge(e)
                    res.done.append((e.path, e.path))
                except OSError as exc:
                    res.failed.append((e.path, exc.strerror or str(exc)))
        return res

    @staticmethod
    def _drop_info(entry: TrashEntry) -> None:
        try:
            (entry.trash_dir / "info" / (entry.name + ".trashinfo")).unlink()
        except OSError as exc:
            log.debug("_drop_info: ignored %s", exc)


def _size(path: Path) -> int:
    total = 0
    if path.is_dir() and not path.is_symlink():
        for root, _, names in os.walk(path):
            for n in names:
                try:
                    total += os.lstat(os.path.join(root, n)).st_size
                except OSError as exc:
                    log.debug("_size: ignored %s", exc)
        return total
    try:
        return os.lstat(path).st_size
    except OSError:
        return 0


def _read_info(info: Path) -> tuple[Path, float] | None:
    original, deleted = None, 0.0
    try:
        for line in info.read_text(encoding="utf-8").splitlines():
            if line.startswith("Path="):
                original = Path(unquote(line[5:]))
            elif line.startswith("DeletionDate="):
                try:
                    deleted = time.mktime(time.strptime(line[13:], "%Y-%m-%dT%H:%M:%S"))
                except ValueError:
                    deleted = 0.0
    except (OSError, UnicodeDecodeError):
        return None
    return (original, deleted) if original else None
