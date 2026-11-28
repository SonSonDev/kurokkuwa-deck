"""User settings (theme, scale, folder view). Pure: JSON in the config folder, atomic write, never crashes on bad data."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


def config_dir() -> Path:
    """`$ZETTAI_CONFIG_DIR`, else `$XDG_CONFIG_HOME/zettai-explorer-pi`, else `~/.config/zettai-explorer-pi`."""
    if os.environ.get("ZETTAI_CONFIG_DIR"):
        return Path(os.environ["ZETTAI_CONFIG_DIR"])
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return Path(base) / "zettai-explorer-pi"


@dataclass
class Settings:
    theme: str = "tokyo"
    ui_scale: float = 1.0          # user size factor on top of the screen density, 0.6 to 2.0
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
        if not isinstance(self.ui_scale, (int, float)) or isinstance(self.ui_scale, bool):
            self.ui_scale = d.ui_scale
        self.ui_scale = min(2.0, max(0.6, float(self.ui_scale)))
        for name in ("show_hidden", "sort_reverse", "dirs_first"):
            if not isinstance(getattr(self, name), bool):
                setattr(self, name, getattr(d, name))
        if not isinstance(self.theme, str):
            self.theme = d.theme

    def save(self, path: Path) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {k: v for k, v in asdict(self).items() if k != "problems"}
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
        os.replace(tmp, path)


def load_settings(path: Path) -> Settings:
    s = Settings()
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return s
    except (OSError, ValueError) as exc:
        s.problems.append(f"{path}: unreadable ({exc}); defaults used")
        return s
    if not isinstance(data, dict):
        s.problems.append(f"{path}: not a JSON object; defaults used")
        return s
    for f in fields(Settings):
        if f.name != "problems" and f.name in data:
            setattr(s, f.name, data[f.name])
    s.validate()
    return s
