"""Registry of every user action, with its context and default keys.

Screens never read keys: they receive action ids from the `Keymap`. To add a feature, register its action here
(id, English label, context, default chords); the remap screen and the help overlay pick it up automatically.

Keys the launcher's labwc already uses (see `keymap.RESERVED_CHORDS`) must not be used as defaults.
"""
from dataclasses import dataclass

# context -> parent context. A key is looked up in the active context, then in its parents.
CONTEXTS: dict[str, str | None] = {
    "global": None,    # always available: help, quit, actions menu, settings
    "list": "global",  # anything with a focus moving over items (arrows, pages, cancel)
    "browser": "list",
    "menu": "list",
    "dialog": "list",
    "help": "list",
    "keymap": "list",
    "viewer": "global",
}


@dataclass(frozen=True)
class Action:
    id: str  # "<group>.<name>", stable: it is the key of the user's keymap file
    label: str
    context: str
    keys: tuple[str, ...] = ()  # default chords (see keymap.normalize_chord)


def _a(id_: str, label: str, context: str, *keys: str) -> Action:
    return Action(id_, label, context, keys)


ACTIONS: tuple[Action, ...] = (
    # --- global
    _a("app.help", "Show shortcuts", "global", "shift+/", "f1"),
    _a("app.menu", "Actions menu", "global", "tab"),
    _a("app.theme", "Next theme", "global", "ctrl+t"),
    _a("app.scale_up", "Larger interface", "global", "ctrl+=", "ctrl++"),
    _a("app.scale_down", "Smaller interface", "global", "ctrl+-"),
    _a("app.keymap", "Customize shortcuts", "global", "ctrl+k"),
    _a("app.quit", "Quit", "global", "ctrl+q"),
    # --- moving the focus (every list-like context)
    _a("nav.up", "Move up", "list", "up"),
    _a("nav.down", "Move down", "list", "down"),
    _a("nav.left", "Move left", "list", "left"),
    _a("nav.right", "Move right", "list", "right"),
    _a("nav.page_up", "Page up", "list", "pageup"),
    _a("nav.page_down", "Page down", "list", "pagedown"),
    _a("nav.first", "First item", "list", "home"),
    _a("nav.last", "Last item", "list", "end"),
    _a("nav.cancel", "Back / cancel", "list", "escape"),
    # --- menus, dialogs, help
    _a("ui.confirm", "Confirm", "menu", "enter"),
    _a("ui.confirm_dialog", "Confirm", "dialog", "enter"),
    _a("ui.confirm_help", "Close", "help", "enter"),
    # --- browser: moving around
    _a("browser.open", "Open", "browser", "enter"),
    _a("browser.open_with", "Open with…", "browser", "shift+enter"),
    _a("browser.parent", "Parent folder", "browser", "backspace", "alt+up"),
    _a("browser.back", "History: back", "browser", "alt+left"),
    _a("browser.forward", "History: forward", "browser", "alt+right"),
    _a("browser.goto", "Go to path", "browser", "ctrl+l"),
    _a("browser.search", "Search", "browser", "ctrl+f", "/"),
    _a("browser.refresh", "Refresh", "browser", "f5", "ctrl+r"),
    _a("browser.hidden", "Show / hide hidden files", "browser", "ctrl+h"),
    _a("browser.sort", "Sort…", "browser", "s"),
    _a("browser.view", "List / grid", "browser", "v"),
    _a("browser.new_folder", "New folder", "browser", "ctrl+shift+n", "f7"),
    _a("browser.new_file", "New file", "browser", "ctrl+n"),
    # --- selection
    _a("select.toggle", "Select / unselect", "browser", "space", "insert"),
    _a("select.extend_up", "Extend selection up", "browser", "shift+up"),
    _a("select.extend_down", "Extend selection down", "browser", "shift+down"),
    _a("select.all", "Select all", "browser", "ctrl+a"),
    _a("select.none", "Select none", "browser", "ctrl+shift+a"),
    _a("select.invert", "Invert selection", "browser", "ctrl+i"),
    # --- file operations
    _a("file.copy", "Copy", "browser", "ctrl+c"),
    _a("file.cut", "Cut", "browser", "ctrl+x"),
    _a("file.paste", "Paste", "browser", "ctrl+v"),
    _a("file.rename", "Rename", "browser", "f2"),
    _a("file.trash", "Move to trash", "browser", "delete"),
    _a("file.delete", "Delete for good", "browser", "shift+delete"),
    _a("file.copy_path", "Copy path", "browser", "ctrl+shift+c"),
    _a("file.properties", "Properties", "browser", "alt+enter"),
    # --- viewer
    _a("viewer.next", "Next file", "viewer", "right", "pagedown"),
    _a("viewer.prev", "Previous file", "viewer", "left", "pageup"),
    _a("viewer.close", "Close", "viewer", "escape", "backspace"),
    _a("viewer.zoom_in", "Zoom in", "viewer", "=", "+"),
    _a("viewer.zoom_out", "Zoom out", "viewer", "-"),
    _a("viewer.zoom_fit", "Fit to screen", "viewer", "0"),
    _a("viewer.rotate", "Rotate", "viewer", "r"),
    _a("viewer.info", "Details", "viewer", "i"),
    _a("viewer.fullscreen", "Hide the bars", "viewer", "f"),
    # --- shortcut customisation screen
    _a("keymap.rebind", "Change the shortcut", "keymap", "enter"),
    _a("keymap.add", "Add a shortcut", "keymap", "a"),
    _a("keymap.clear", "Remove the shortcut", "keymap", "delete"),
    _a("keymap.reset", "Restore the default", "keymap", "r"),
    _a("keymap.reset_all", "Restore all defaults", "keymap", "ctrl+shift+r"),
)
