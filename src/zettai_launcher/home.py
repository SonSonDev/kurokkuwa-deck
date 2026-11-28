"""State of the home grid: which app is selected, hidden apps, moving an icon. Pure: no Pygame, no files."""
from __future__ import annotations

from .desktop import AppEntry
from .state import LauncherState


class HomeState:
    def __init__(self, all_apps: list[AppEntry], default_hidden: dict[str, str], state: LauncherState):
        self.all_apps, self.default_hidden, self.state = all_apps, default_hidden, state
        self.selected = 0
        self.top = 0          # first visible grid row
        self.moving = False
        self.apps: list[AppEntry] = []
        self.hidden_apps: list[AppEntry] = []
        self.refilter()

    # --- the lists
    def refilter(self, keep: str | None = None) -> None:
        """Rebuild the visible grid (and the hidden list) after anything that can change them."""
        keep = keep or (self.current.name if self.apps else None)
        visible = [a for a in self.all_apps if not self.state.is_hidden(a.name, self.default_hidden)]
        self.hidden_apps = [a for a in self.all_apps if self.state.is_hidden(a.name, self.default_hidden)]
        self.apps = self.state.arrange(visible, has_hidden=bool(self.hidden_apps))
        self.selected = next((i for i, a in enumerate(self.apps) if a.name == keep), min(self.selected, len(self.apps) - 1))

    @property
    def current(self) -> AppEntry:
        return self.apps[self.selected]

    @property
    def real_apps(self) -> list[AppEntry]:
        return [a for a in self.apps if not a.special]

    def hotkey(self, index: int) -> str:
        """Label of the quick-launch key of the app at `index` ("1".."9", "0"), or ""."""
        return str((index + 1) % 10) if index < 10 and not self.apps[index].special else ""

    # --- moving the selection
    def move_selection(self, dx: int, dy: int, cols: int) -> None:
        self.selected = min(max(self.selected + dx + dy * cols, 0), len(self.apps) - 1)

    def scroll(self, rows: int, vis_rows: int, cols: int) -> None:
        """Scroll the grid by `rows`; the selection moves only when it would leave the view (like a mouse wheel)."""
        total_rows = -(-len(self.apps) // cols)
        self.top = min(max(self.top + rows, 0), max(0, total_rows - vis_rows))
        row = min(max(self.selected // cols, self.top), self.top + max(1, vis_rows) - 1)
        self.selected = min(len(self.apps) - 1, row * cols + self.selected % cols)

    def select_first(self) -> None:
        self.selected = 0

    def select_last(self) -> None:
        self.selected = len(self.apps) - 1

    def select_index(self, i: int) -> bool:
        if 0 <= i < len(self.apps):
            self.selected = i
            return True
        return False

    # --- hiding
    def hide_current(self) -> str | None:
        """Hide the selected app; returns its name (None for the launcher's own entries)."""
        a = self.current
        if a.special:
            return None
        self.set_hidden(a.name, True)
        return a.name

    def set_hidden(self, name: str, hide: bool) -> None:
        self.state.set_hidden(name, hide, self.default_hidden)
        self.refilter()

    # --- moving an icon (custom order)
    def start_moving(self) -> bool:
        if self.current.special:
            return False
        self.state.order, self.state.sort = [a.name for a in self.real_apps], "custom"
        self.moving = True
        return True

    def move_icon(self, delta: int) -> None:
        name = self.current.name
        if self.current.special:
            return
        self.state.move([a.name for a in self.real_apps], name, delta)
        self.refilter(name)

    def stop_moving(self) -> None:
        self.moving = False

    def reset_order(self) -> None:
        self.state.reset_order()
        self.refilter()

    def set_sort(self, sort: str) -> None:
        if sort == "custom" and not self.state.order:
            self.state.order = [a.name for a in self.real_apps]
        self.state.sort = sort
        self.refilter()
