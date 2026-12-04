"""Look and size shared by all Kurokkuwa apps: one file, so that changing the skin changes every app."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .i18n import tr
from .jsonstore import read_json, write_json

DEFAULT_SKIN = "silkscreen"


@dataclass
class Appearance:
    skin: str = DEFAULT_SKIN
    variant: str = ""        # "" = the skin's default variant
    ui_scale: float = 1.0    # user size factor on top of the screen density, 0.6 to 2.0
    language: str = ""       # "" = automatic ($KUROKKUWA_LANG, then $LANG); else a code with a catalog: "en", "fr"…
    problems: list = field(default_factory=list, repr=False, compare=False)

    def validate(self) -> None:
        if not isinstance(self.skin, str) or not self.skin:
            self.skin = DEFAULT_SKIN
        if not isinstance(self.variant, str):
            self.variant = ""
        if not isinstance(self.language, str):
            self.language = ""
        if not isinstance(self.ui_scale, (int, float)) or isinstance(self.ui_scale, bool):
            self.ui_scale = 1.0
        self.ui_scale = min(2.0, max(0.6, float(self.ui_scale)))

    def save(self, path: Path) -> None:
        write_json(path, {"skin": self.skin, "variant": self.variant, "ui_scale": self.ui_scale, "language": self.language})


def load_appearance(path: Path) -> Appearance:
    a = Appearance()
    try:
        data = read_json(path)
    except (OSError, ValueError) as exc:
        a.problems.append(tr("{path}: unreadable ({error}); defaults used", path=path, error=exc))
        return a
    if data is None:
        return a
    if not isinstance(data, dict):
        a.problems.append(tr("{path}: not a JSON object; defaults used", path=path))
        return a
    for name in ("skin", "variant", "ui_scale", "language"):
        if name in data:
            setattr(a, name, data[name])
    a.validate()
    return a
