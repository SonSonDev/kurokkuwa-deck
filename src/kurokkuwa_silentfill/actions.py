"""Actions of the Silent Fill client, added to the common ones (see kurokkuwa_core.common_actions)."""
from kurokkuwa_core.actions import Action, Context, action as _a
from kurokkuwa_core.common_actions import COMMON_ACTIONS, COMMON_CONTEXTS

CONTEXTS: dict[str, Context] = {
    **COMMON_CONTEXTS,
    "items": Context("list", "Items"),
}

SILENTFILL_ACTIONS: tuple[Action, ...] = (
    _a("items.open", "Copy or download", "items", "enter"),
    _a("items.copy", "Copy the text or the link", "items", "ctrl+c"),
    _a("items.download", "Download the file", "items", "ctrl+s"),
    _a("items.open_link", "Open the link in the browser", "items", "ctrl+o"),
    _a("items.upload", "Upload a file…", "items", "ctrl+u"),
    _a("items.add", "Add a text or a link", "items", "ctrl+n"),
    _a("items.paste", "Add what is in the clipboard", "items", "ctrl+v"),
    _a("items.delete", "Delete", "items", "delete"),
    _a("items.search", "Search", "items", "ctrl+f", "/"),
    _a("items.filter_next", "Next filter", "items", "ctrl+right", "]"),
    _a("items.filter_prev", "Previous filter", "items", "ctrl+left", "["),
    _a("items.tags", "Filter by tag", "items", "ctrl+g"),
    _a("items.refresh", "Refresh", "items", "f5", "ctrl+r"),
    _a("items.layout", "Next layout", "items", "ctrl+shift+l"),
    _a("items.server", "Change the server…", "items", "ctrl+shift+s"),
    _a("items.logout", "Sign out", "items", "ctrl+shift+q"),
)

ACTIONS: tuple[Action, ...] = COMMON_ACTIONS + SILENTFILL_ACTIONS
