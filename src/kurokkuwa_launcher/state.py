"""What the launcher remembers: order, usage counts, hidden apps, background limit. Pure, atomic JSON.

The file is the same `~/.config/launcher-state.json` the previous launcher used; its appearance keys (theme, icon
shape and size, columns) are ignored now: the look is shared by all Kurokkuwa apps (kurokkuwa_core.appearance).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.jsonstore import read_json, write_json

from kurokkuwa_core.i18n import tr

from .desktop import HIDDEN_ENTRY, QUIT_ENTRY, AppEntry

SORTS = ("az", "custom", "usage")
BG_OPTIONS = (2, 3, 4, 6, 8)  # how many apps may stay in the background


@dataclass
class LauncherState:
    sort: str = "az"
    order: list[str] = field(default_factory=list)      # names, for the "custom" sort
    usage: dict[str, int] = field(default_factory=dict)  # launches per app, for the "usage" sort
    bg_max: int = 4
    hidden: list[str] = field(default_factory=list)     # apps the user hid
    shown: list[str] = field(default_factory=list)      # apps the user restored although hidden by default
    extra: dict = field(default_factory=dict, repr=False, compare=False)  # keys of other versions: kept on save
    problems: list = field(default_factory=list, repr=False, compare=False)

    def validate(self) -> None:
        if self.sort not in SORTS:
            self.sort = "az"
        if self.bg_max not in BG_OPTIONS:
            self.bg_max = 4
        self.order = [n for n in self.order if isinstance(n, str)] if isinstance(self.order, list) else []
        self.hidden = [n for n in self.hidden if isinstance(n, str)] if isinstance(self.hidden, list) else []
        self.shown = [n for n in self.shown if isinstance(n, str)] if isinstance(self.shown, list) else []
        self.usage = ({k: v for k, v in self.usage.items() if isinstance(k, str) and isinstance(v, int)}
                      if isinstance(self.usage, dict) else {})

    # --- hiding
    def is_hidden(self, name: str, default_hidden: dict[str, str]) -> bool:
        return name in self.hidden or (name in default_hidden and name not in self.shown)

    def set_hidden(self, name: str, hide: bool, default_hidden: dict[str, str]) -> None:
        hid, shown = set(self.hidden) - {name}, set(self.shown) - {name}
        if hide:
            hid.add(name)
        elif name in default_hidden:
            shown.add(name)
        self.hidden, self.shown = sorted(hid), sorted(shown)

    def hide_reason(self, name: str, default_hidden: dict[str, str]) -> str:
        if name in self.hidden:
            return tr("hidden by you")
        return tr("command not found") if default_hidden.get(name) == "missing" else tr("hidden by default (launcher.conf)")

    # --- order
    def record_use(self, name: str) -> None:
        self.usage[name] = self.usage.get(name, 0) + 1

    def arrange(self, apps: list[AppEntry], *, has_hidden: bool) -> list[AppEntry]:
        """Apps in the chosen order, then the « Hidden » entry (if any app is hidden), then « Quit »."""
        if self.sort == "custom":
            pos = {n: i for i, n in enumerate(self.order)}
            apps = sorted(apps, key=lambda a: (pos.get(a.name, 10 ** 6), a.name.lower()))
        elif self.sort == "usage":
            apps = sorted(apps, key=lambda a: (-self.usage.get(a.name, 0), a.name.lower()))
        else:
            apps = sorted(apps, key=lambda a: a.name.lower())
        return [*apps, *([HIDDEN_ENTRY] if has_hidden else []), QUIT_ENTRY]

    def move(self, shown_names: list[str], name: str, delta: int) -> None:
        """Move `name` by `delta` places in the custom order (`shown_names` = the order on screen now)."""
        self.order, self.sort = list(shown_names), "custom"
        i = self.order.index(name)
        j = min(max(i + delta, 0), len(self.order) - 1)
        self.order.insert(j, self.order.pop(i))

    def reset_order(self) -> None:
        self.order, self.usage, self.sort = [], {}, "az"

    def save(self, path: Path) -> None:
        write_json(path, {**self.extra, "sort": self.sort, "order": self.order, "usage": self.usage,
                          "bg_max": self.bg_max, "hidden": self.hidden, "shown": self.shown})


def load_state(path: Path) -> LauncherState:
    s = LauncherState()
    try:
        data = read_json(path)
    except (OSError, ValueError) as exc:
        s.problems.append(tr("{path}: unreadable ({error}); defaults used", path=path, error=exc))
        return s
    if not isinstance(data, dict):
        if data is not None:
            s.problems.append(tr("{path}: not a JSON object; defaults used", path=path))
        return s
    known = ("sort", "order", "usage", "bg_max", "hidden", "shown")
    for name in known:
        if name in data:
            setattr(s, name, data[name])
    s.extra = {k: v for k, v in data.items() if k not in known}
    s.validate()
    return s
