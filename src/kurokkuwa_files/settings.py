"""Settings of the explorer (folder view). Appearance is shared by all apps: see kurokkuwa_core.appearance."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.jsonstore import read_json, write_json


@dataclass
class Settings:
    view: str = "list"             # "list" or "grid"
    show_hidden: bool = False
    sort_key: str = "name"         # name, size, date, kind
    sort_reverse: bool = False
    dirs_first: bool = True
    problems: list = field(default_factory=list, repr=False, compare=False)

    def validate(self) -> None:
        d = Settings()
        if self.view not in ("list", "grid"):
            self.view = d.view
        if self.sort_key not in ("name", "size", "date", "kind"):
            self.sort_key = d.sort_key
        for name in ("show_hidden", "sort_reverse", "dirs_first"):
            if not isinstance(getattr(self, name), bool):
                setattr(self, name, getattr(d, name))

    def save(self, path: Path) -> None:
        write_json(path, {k: v for k, v in asdict(self).items() if k != "problems"})


def load_settings(path: Path) -> Settings:
    s = Settings()
    try:
        data = read_json(path)
    except (OSError, ValueError) as exc:
        s.problems.append(tr("{path}: unreadable ({error}); defaults used", path=path, error=exc))
        return s
    if data is None:
        return s
    if not isinstance(data, dict):
        s.problems.append(tr("{path}: not a JSON object; defaults used", path=path))
        return s
    for f in fields(Settings):
        if f.name != "problems" and f.name in data:
            setattr(s, f.name, data[f.name])
    s.validate()
    return s
