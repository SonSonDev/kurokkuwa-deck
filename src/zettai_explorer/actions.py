"""Actions of the file explorer, added to the common ones (see zettai_core.common_actions).

Screens never read keys: they receive action ids from the `Keymap`. To add a feature, register its action here
(id, English label, context, default chords); the remap screen and the help overlay pick it up automatically.
Keys the launcher's labwc already uses (`keymap.RESERVED_CHORDS`) must not be used as defaults.
"""
from zettai_core.actions import Action, Context, action as _a
from zettai_core.common_actions import COMMON_ACTIONS, COMMON_CONTEXTS

CONTEXTS: dict[str, Context] = {
    **COMMON_CONTEXTS,
    "browser": Context("list", "Files and folders"),
    "viewer": Context("global", "Viewer"),
    "reader": Context("list", "Text viewer"),
    "places": Context("list", "Places"),
    "trash": Context("list", "Trash"),
    "dupes": Context("list", "Duplicates"),
}

EXPLORER_ACTIONS: tuple[Action, ...] = (
    # --- browser: moving around
    _a("browser.open", "Open", "browser", "enter"),
    _a("browser.edit", "Edit a text file", "browser", "f4"),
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
    _a("browser.places", "Places and drives", "browser", "ctrl+p", "alt+home"),
    _a("places.open", "Go there", "places", "enter"),
    _a("places.eject", "Eject the drive", "places", "e"),
    _a("browser.show_kind", "Show every file of a type", "browser", "ctrl+shift+k"),
    _a("browser.trash_view", "Open the trash", "browser", "ctrl+shift+delete"),
    _a("trash.restore", "Restore", "trash", "enter"),
    _a("trash.purge", "Delete for good", "trash", "delete"),
    _a("trash.empty", "Empty the trash", "trash", "shift+delete"),
    _a("file.favourite", "Add to or remove from the favourites", "browser", "ctrl+d"),
    _a("file.tag", "Tags", "browser", "alt+t"),
    _a("browser.favourites", "Show the favourites", "browser", "alt+f"),
    _a("browser.tags", "Show by tag", "browser", "alt+g"),
    _a("browser.duplicates", "Find duplicates here", "browser", "ctrl+shift+u"),
    _a("browser.exclude", "Leave this folder out of searches", "browser", "alt+x"),
    _a("browser.excluded", "Folders left out", "browser"),
    _a("library.export", "Export favourites and tags", "browser"),
    _a("library.import", "Import favourites and tags", "browser"),
    _a("library.tidy", "Forget missing items", "browser"),
    _a("dupes.open", "Choose the copy to keep", "dupes", "enter"),
    _a("dupes.keep_oldest", "Keep the oldest copy", "dupes", "o"),
    _a("dupes.keep_newest", "Keep the newest copy", "dupes", "n"),
    _a("browser.filter", "Filter this list", "browser", "ctrl+shift+f"),
    _a("browser.layout", "Next layout", "browser", "ctrl+shift+l"),
    _a("pane.switch", "Switch pane", "browser", "ctrl+tab"),
    _a("file.copy_other", "Copy to the other pane", "browser", "shift+f5"),
    _a("file.move_other", "Move to the other pane", "browser", "shift+f6"),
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
    _a("file.zip", "Compress to a zip", "browser", "ctrl+shift+z"),
    _a("file.undo", "Undo", "browser", "ctrl+z"),
    _a("file.paste", "Paste", "browser", "ctrl+v"),
    _a("file.rename", "Rename", "browser", "f2"),
    _a("file.trash", "Move to trash", "browser", "delete"),
    _a("file.delete", "Delete for good", "browser", "shift+delete"),
    _a("file.copy_path", "Copy path", "browser", "ctrl+shift+c"),
    _a("file.properties", "Properties", "browser", "alt+enter"),
    # --- viewer
    _a("viewer.next", "Next picture or page", "viewer", "pagedown", "space"),
    _a("viewer.prev", "Previous picture or page", "viewer", "pageup"),
    _a("viewer.pan_left", "Move left", "viewer", "left", "ball+left"),
    _a("viewer.pan_right", "Move right", "viewer", "right", "ball+right"),
    _a("viewer.pan_up", "Move up", "viewer", "up", "ball+up", "wheel+up"),
    _a("viewer.pan_down", "Move down", "viewer", "down", "ball+down", "wheel+down"),
    _a("viewer.close", "Close", "viewer", "escape", "backspace"),
    _a("viewer.zoom_in", "Zoom in", "viewer", "=", "+", "ctrl+wheel+up"),
    _a("viewer.zoom_out", "Zoom out", "viewer", "-", "ctrl+wheel+down"),
    _a("viewer.zoom_fit", "Whole picture", "viewer", "0"),
    _a("viewer.zoom_width", "Fit the width", "viewer", "w"),
    _a("viewer.zoom_actual", "Actual size", "viewer", "1"),
    _a("viewer.rotate", "Rotate", "viewer", "r"),
    _a("viewer.info", "Details", "viewer", "i"),
    _a("viewer.fullscreen", "Hide the bars", "viewer", "f"),
    # --- reader (text and Markdown)
    _a("reader.close", "Close", "reader", "backspace"),
    _a("reader.wrap", "Wrap long lines", "reader", "w"),
    _a("reader.edit", "Edit this file", "reader", "e"),
)

ACTIONS: tuple[Action, ...] = COMMON_ACTIONS + EXPLORER_ACTIONS
