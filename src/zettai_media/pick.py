"""Choosing media in the explorer from another app, as two processes.

    app ──spawn──▶  zettai-explorer --pick [--kind K] [--multiple] [--dirs] [--start PATH] --result FILE
    app ◀─ FILE ──  {"paths": ["…"]}   written atomically; exit code 0 = chosen, 1 = cancelled

The app keeps its own window and polls the child (`PickProcess.poll()`), showing "Waiting for the explorer…". This module is
the shared contract: the request and its command line, the result file, the child's state. The explorer's side (what it does
while picking) lives in the explorer. Pure: no Pygame."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .filekinds import KINDS
from zettai_core.log import get as get_logger
log = get_logger(__name__)

EXIT_CHOSEN, EXIT_CANCELLED = 0, 1


@dataclass(frozen=True)
class PickRequest:
    kind: str = ""                     # a filekinds kind ("comic", "image", "audio", "video"); "" = anything
    multiple: bool = False
    dirs: bool = False                 # choose folders instead of files
    start: str = ""                    # folder to open on

    def __post_init__(self):
        if self.kind and self.kind not in KINDS:
            raise ValueError(f"unknown kind {self.kind!r}")

    def accepts(self, kind: str, is_dir: bool) -> bool:
        """Whether an entry of this kind may be chosen (folders only in `dirs` mode, files of the wanted kind otherwise)."""
        if self.dirs:
            return is_dir
        return not is_dir and (not self.kind or kind == self.kind)


def command(request: PickRequest, result: str | Path, executable: list[str] | None = None) -> list[str]:
    """The command line that starts the explorer in pick mode."""
    cmd = list(executable or [sys.executable, "-m", "zettai_explorer"]) + ["--pick", "--result", str(result)]
    if request.kind:
        cmd += ["--kind", request.kind]
    if request.multiple:
        cmd.append("--multiple")
    if request.dirs:
        cmd.append("--dirs")
    if request.start:
        cmd += ["--start", request.start]
    return cmd


def write_result(path: str | Path, paths: list[str]) -> None:
    """Atomic: the app never reads half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"paths": [str(p) for p in paths]}, f, ensure_ascii=False)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def read_result(path: str | Path) -> list[str] | None:
    """The chosen paths, or None when there is no usable result."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    paths = data.get("paths") if isinstance(data, dict) else None
    return [p for p in paths if isinstance(p, str)] if isinstance(paths, list) else None


class PickProcess:
    """The explorer started for one choice. `poll()` never blocks: "waiting", "chosen", "cancelled" or "failed"."""

    def __init__(self, request: PickRequest, result: str | Path | None = None, *, executable: list[str] | None = None,
                 popen: Callable = subprocess.Popen, env: dict | None = None):
        # an app sets its window class in its own environment: the child explorer must choose its own, not inherit that one
        env = env if env is not None else {k: v for k, v in os.environ.items() if not k.endswith("_WMCLASS")}
        self.request = request
        self._owned = result is None
        self.result = Path(result) if result else Path(tempfile.mkdtemp(prefix="zettai-pick-")) / "result.json"
        self.paths: list[str] = []
        self.state = "waiting"
        self._child = popen(command(request, self.result, executable), env=env, stdin=subprocess.DEVNULL)

    def poll(self) -> str:
        if self.state != "waiting":
            return self.state
        code = self._child.poll()
        if code is None:
            return "waiting"
        found = read_result(self.result) if code == EXIT_CHOSEN else None
        if code == EXIT_CHOSEN and found:
            self.paths, self.state = found, "chosen"
        elif code == EXIT_CANCELLED:
            self.state = "cancelled"
        else:
            self.state = "failed"                                 # crashed, killed, or "chosen" with no readable result
        self._cleanup()
        return self.state

    def cancel(self) -> None:
        """The app closed while the explorer was open: close the explorer too."""
        if self.state == "waiting":
            try:
                self._child.terminate()
            except OSError as exc:
                log.debug("cancel: ignored %s", exc)
            self.state = "cancelled"
            self._cleanup()

    def _cleanup(self) -> None:
        if self._owned:
            try:
                self.result.unlink(missing_ok=True)
                self.result.parent.rmdir()
            except OSError as exc:
                log.debug("_cleanup: ignored %s", exc)
