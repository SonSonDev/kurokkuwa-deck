"""Actions and contexts every Kurokkuwa app has. An app extends them with its own (see kurokkuwa_files.actions)."""
from __future__ import annotations

from .actions import Action, Context, action as _a

COMMON_CONTEXTS: dict[str, Context] = {
    "global": Context(None, "Application"),      # always available: help, quit, actions menu, appearance
    "list": Context("global", "Moving around"),  # anything with a focus moving over items
    "menu": Context("list", "Menus"),
    "dialog": Context("list", "Dialogs"),
    "help": Context("list", "Help"),
    "keymap": Context("list", "Shortcut editor"),
    "settings": Context("list", "Settings"),
}

COMMON_ACTIONS: tuple[Action, ...] = (
    _a("app.help", "Show shortcuts", "global", "shift+/", "f1"),
    _a("app.menu", "Actions menu", "global", "tab"),
    _a("app.look", "Appearance…", "global", "ctrl+t"),
    _a("app.theme", "Next colours", "global", "ctrl+shift+t"),
    _a("app.scale_up", "Larger interface", "global", "ctrl+=", "ctrl++"),
    _a("app.scale_down", "Smaller interface", "global", "ctrl+-"),
    _a("app.settings", "Settings", "global", "ctrl+,"),
    _a("app.keymap", "Customize shortcuts", "global", "ctrl+k"),
    _a("app.quit", "Quit", "global", "ctrl+q"),
    _a("vault.toggle", "Open or lock the vault", "global", "ctrl+alt+v"),
    _a("nav.up", "Move up", "list", "up", "ball+up"),
    _a("nav.down", "Move down", "list", "down", "ball+down"),
    _a("nav.left", "Move left", "list", "left", "ball+left"),
    _a("nav.right", "Move right", "list", "right", "ball+right"),
    _a("nav.page_up", "Page up", "list", "pageup", "ball+pageup"),
    _a("nav.page_down", "Page down", "list", "pagedown", "ball+pagedown"),
    _a("nav.scroll_up", "Scroll up", "list", "wheel+up", "ball+scrollup"),
    _a("nav.scroll_down", "Scroll down", "list", "wheel+down", "ball+scrolldown"),
    _a("nav.first", "First item", "list", "home"),
    _a("nav.last", "Last item", "list", "end"),
    _a("nav.cancel", "Back / cancel", "list", "escape"),
    _a("ui.confirm", "Confirm", "menu", "enter"),
    _a("ui.validate", "Validate the choices", "menu", "ctrl+enter", "pause"),      # Start on the pad: the one key that finishes a multiple choice
    _a("ui.confirm_dialog", "Confirm", "dialog", "enter"),
    _a("ui.confirm_help", "Close", "help", "enter"),
    _a("settings.activate", "Change the setting", "settings", "enter"),
    _a("settings.reset", "Restore the default", "settings", "r"),
    _a("settings.reset_group", "Restore the whole group", "settings", "ctrl+shift+r"),
    _a("keymap.rebind", "Change the shortcut", "keymap", "enter"),
    _a("keymap.add", "Add a shortcut", "keymap", "a"),
    _a("keymap.clear", "Remove the shortcut", "keymap", "delete"),
    _a("keymap.reset", "Restore the default", "keymap", "r"),
    _a("keymap.reset_all", "Restore all defaults", "keymap", "ctrl+shift+r"),
)
