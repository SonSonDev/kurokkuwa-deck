"""Atomic file replacement: the file is either the old content or the new one, never half of it, even if the power goes."""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path

DEFAULT_MODE = 0o644
PRIVATE_MODE = 0o600


def write_atomic(path: str | Path, data: bytes | str, *, private: bool = False, fsync: bool = False) -> None:
    """Write `data` (text is UTF-8) beside `path` under a temporary name, then rename it over `path`.

    Missing parent folders are created. The permissions are those of the file being replaced, `0o644` for a new one, or
    `0o600` when `private` (cookies, tokens). `fsync` also waits for the disk (files the user typed). Raises OSError and leaves
    the original untouched; the temporary file never survives a failure."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = data.encode("utf-8") if isinstance(data, str) else data
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".part")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            if fsync:
                f.flush()
                os.fsync(f.fileno())
        os.chmod(tmp, _mode(path, private))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _mode(path: Path, private: bool) -> int:
    if private:
        return PRIVATE_MODE
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return DEFAULT_MODE
