"""A short journal of reversible file operations (rename, move, trash) so Ctrl+Z can take them back. Pure logic over the
filesystem: each step knows how to reverse itself and refuses, with a reason, when the world changed since.

Copies are not recorded: undoing one would mean deleting, which is never done without being asked."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import batch_rename
from .fileops import Answer, Decision, Transfer
from .trash import Trash, TrashEntry


@dataclass(frozen=True)
class Step:
    kind: str                                   # "rename" | "move" | "trash"
    label: str                                  # shown in the message, e.g. the item's name or "3 items"
    pairs: tuple[tuple[Path, Path], ...] = ()   # rename/move: (original path, path now)
    entries: tuple[TrashEntry, ...] = ()        # trash: what went to the trash


class UndoJournal:
    def __init__(self, depth: int = 20):
        self.depth = depth
        self._steps: list[Step] = []

    def record(self, step: Step) -> None:
        self._steps.append(step)
        del self._steps[:-max(1, self.depth)]

    @property
    def last(self) -> Step | None:
        return self._steps[-1] if self._steps else None

    def __len__(self) -> int:
        return len(self._steps)

    def undo(self, trash: Trash) -> tuple[Step | None, str]:
        """Reverse the newest step. Returns (step, problem): problem is "" on success; the step is dropped either way."""
        if not self._steps:
            return None, "nothing"
        step = self._steps.pop()
        try:
            return step, _reverse(step, trash)
        except OSError as exc:
            return step, exc.strerror or str(exc)


def _reverse(step: Step, trash: Trash) -> str:
    if step.kind == "rename":
        back = []
        for old, new in step.pairs:
            if not os.path.lexists(new):
                return "gone"
            if os.path.lexists(old) and old.name.lower() != new.name.lower() and old not in {n for _, n in step.pairs}:
                return "taken"
            back.append((new, old.name))
        batch_rename.apply(batch_rename.Plan(tuple(back)))
        return ""
    if step.kind == "move":
        problems = 0
        for old, now in step.pairs:
            if not os.path.lexists(now) or os.path.lexists(old):
                problems += 1
                continue
            res = Transfer("move", [now], old.parent, ask=lambda c: Answer(Decision.SKIP)).run()
            if not res.ok or (res.done and res.done[0][1] != old):
                problems += 1
        return "partial" if problems else ""
    if step.kind == "trash":
        missing = 0
        for entry in step.entries:
            current = next((e for e in trash.entries() if e.trash_dir == entry.trash_dir and e.name == entry.name), None)
            if current is None:
                missing += 1
                continue
            trash.restore(current)
        return "partial" if missing else ""
    return "unknown"
