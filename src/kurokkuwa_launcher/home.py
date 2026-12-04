"""State of the home grid: which app is selected, hidden apps, moving an icon. Pure: no Pygame, no files."""
from __future__ import annotations

from collections.abc import Callable

from .desktop import AppEntry
from .state import LauncherState


class HomeState:
    def __init__(self, all_apps: list[AppEntry], default_hidden: dict[str, str], state: LauncherState,
                 concealed: Callable[[AppEntry], bool] = lambda a: False):
        """`concealed`: apps that do not exist for now (the vault): in no list, but they keep their place in the order."""
        self.all_apps, self.default_hidden, self.state, self.concealed = all_apps, default_hidden, state, concealed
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
        listed = [a for a in self.all_apps if not self.concealed(a)]
        visible = [a for a in listed if not self.state.is_hidden(a.name, self.default_hidden)]
        self.hidden_apps = [a for a in listed if self.state.is_hidden(a.name, self.default_hidden)]
        self.apps = self.state.arrange(visible, has_hidden=bool(self.hidden_apps))
        self.selected = next((i for i, a in enumerate(self.apps) if a.name == keep), min(self.selected, len(self.apps) - 1))

    @property
    def current(self) -> AppEntry:
        return self.apps[self.selected]

    @property
    def real_apps(self) -> list[AppEntry]:
        return [a for a in self.apps if not a.special]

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
        self.state.order = self._with_concealed(self.state.order, [a.name for a in self.real_apps])
        self.state.sort = "custom"
        self.moving = True
        return True

    def move_icon(self, delta: int) -> None:
        name = self.current.name
        if self.current.special:
            return
        before = self.state.order
        self.state.move([a.name for a in self.real_apps], name, delta)
        self.state.order = self._with_concealed(before, self.state.order)
        self.refilter(name)

    def _with_concealed(self, before: list[str], shown: list[str]) -> list[str]:
        """The new order of the apps on screen, the concealed ones put back after the neighbour they had."""
        gone = {a.name for a in self.all_apps if self.concealed(a)}
        order = [n for n in shown if n not in gone]
        for i, name in enumerate(before):
            if name in gone:
                earlier = next((n for n in reversed(before[:i]) if n in order), None)
                order.insert(order.index(earlier) + 1 if earlier else 0, name)
        return order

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
