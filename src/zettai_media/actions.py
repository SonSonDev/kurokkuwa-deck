"""Actions and contexts every media app shares (declared here, added to the app's own lists)."""
from zettai_core.actions import Action, Context, action as _a

MEDIA_CONTEXTS: dict[str, Context] = {
    "viewer": Context("global", "Viewer"),
    "comic": Context("viewer", "Comic book"),
    "folders": Context("list", "Folders to scan"),
}

MEDIA_ACTIONS: tuple[Action, ...] = (
    # --- the picture viewer and the comic reader (the explorer, EH, and the media apps to come)
    _a("viewer.next", "Next picture or page", "viewer", "pagedown", "space", "enter"),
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
    _a("viewer.retry", "Load the page again", "viewer", "t"),
    _a("viewer.info", "Details", "viewer", "i"),
    _a("viewer.fullscreen", "Hide the bars", "viewer", "f"),
    _a("viewer.edit", "Edit this picture", "viewer", "e"),
    _a("comic.layout", "Next page layout", "comic", "l"),
    _a("comic.direction", "Switch the reading direction", "comic", "d"),
    _a("comic.pairing", "Pair the pages differently", "comic", "c"),
    # --- choosing the folders a media app scans
    _a("folders.toggle", "Choose or leave out this folder", "folders", "enter"),
    _a("folders.add", "Add a folder…", "folders", "a", "insert"),
)
