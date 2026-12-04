"""The sections of Silent Fill's Actions menu, with only what can be done now. Pure: no Pygame."""
from __future__ import annotations

from kurokkuwa_core.i18n import N_, tr_var
from kurokkuwa_ui.actionmenu import place_in_groups

from .state import ListState

GROUPS = (
    ("item", N_("Selected item"), ("items.open", "items.copy", "items.download", "items.open_link", "items.delete")),
    ("add", N_("Add"), ("items.upload", "items.add", "items.paste")),
    ("view", N_("View"), ("items.search", "items.filter_next", "items.filter_prev", "items.tags", "items.refresh", "items.layout")),
    ("server", N_("Server"), ("items.server", "items.logout")),
)
_NEEDS_SERVER = frozenset({"items.upload", "items.add", "items.paste", "items.search", "items.tags", "items.refresh"})


def available(action: str, state: ListState, *, connected: bool, signed_in: bool) -> bool:
    item = state.current
    rules = {"items.open": lambda: item is not None,
             "items.copy": lambda: item is not None,
             "items.delete": lambda: item is not None and connected,
             "items.download": lambda: item is not None and item.kind == "file" and connected,
             "items.open_link": lambda: item is not None and item.kind == "link",
             "items.logout": lambda: signed_in}
    if action in _NEEDS_SERVER:
        return connected
    return rules[action]() if action in rules else True


def sections(ids: list[str], state: ListState, *, connected: bool, signed_in: bool) -> list[tuple[str, list[str]]]:
    now = [a for a in ids if available(a, state, connected=connected, signed_in=signed_in)]
    return [(tr_var(title), have) for _, title, have in place_in_groups(GROUPS, now)]
