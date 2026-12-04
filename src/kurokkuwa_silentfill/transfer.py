"""An upload or a download in progress: what the screen shows and what cancels it. Pure (no Pygame); written by the network thread,
read by the UI thread (plain integers, so no lock is needed)."""
from __future__ import annotations

import threading
from dataclasses import dataclass, field


@dataclass
class TransferJob:
    name: str
    down: bool = False                 # a download (otherwise an upload)
    sent: int = 0
    total: int = 0
    cancel: threading.Event = field(default_factory=threading.Event)

    def progress(self, sent: int, total: int) -> None:
        self.sent, self.total = sent, total

    @property
    def percent(self) -> int:
        return min(100, self.sent * 100 // self.total) if self.total else 0


UploadJob = TransferJob                 # the name used before downloads were tracked too
