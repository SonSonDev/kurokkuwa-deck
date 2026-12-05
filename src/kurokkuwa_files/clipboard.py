"""What the explorer's copy and cut remember. Pure: no Pygame."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Clipboard:
    paths: list[str] = field(default_factory=list)
    mode: str = "copy"  # "copy" or "cut"
