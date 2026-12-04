"""The sections of Silent Fill's Actions menu, with only what can be done now. Pure: no Pygame."""
from __future__ import annotations

from kurokkuwa_core.i18n import N_, tr_var
from kurokkuwa_ui.actionmenu import place_in_groups

from .state import ListState

GROUPS = (
    ("item", N_("Selected item"), ("items.open", "items.copy", "items.download", "items.open_link", "items.delete")),
    ("add", N_("Add"), ("items.upload", "items.add", "items.paste")),
    ("view", N_("View"), ("items.search", "items.filter_next", "items.filter_prev", "items.tags", "items.refresh", "items.layout")),
)
IN_SETTINGS = ("items.server", "items.logout")      # rows of the settings; their shortcuts still work
_NEEDS_SERVER = frozenset({"items.upload", "items.add", "items.paste", "items.search", "items.tags", "items.refresh"})


def available(action: str, state: ListState, *, connected: bool) -> bool:
    item = state.current
    rules = {"items.open": lambda: item is not None,
             "items.copy": lambda: item is not None,
             "items.delete": lambda: item is not None and connected,
             "items.download": lambda: item is not None and item.kind == "file" and connected,
             "items.open_link": lambda: item is not None and item.kind == "link"}
    if action in _NEEDS_SERVER:
        return connected
    return rules[action]() if action in rules else True


def sections(ids: list[str], state: ListState, *, connected: bool) -> list[tuple[str, list[str]]]:
    now = [a for a in ids if a not in IN_SETTINGS and available(a, state, connected=connected)]
    return [(tr_var(title), have) for _, title, have in place_in_groups(GROUPS, now)]
