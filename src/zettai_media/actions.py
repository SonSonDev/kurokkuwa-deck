"""Actions and contexts every media app shares (declared here, added to the app's own lists)."""
from zettai_core.actions import Action, Context, action as _a

MEDIA_CONTEXTS: dict[str, Context] = {
    "folders": Context("list", "Folders to scan"),
}

MEDIA_ACTIONS: tuple[Action, ...] = (
    _a("folders.toggle", "Choose or leave out this folder", "folders", "enter"),
    _a("folders.add", "Add a folder…", "folders", "a", "insert"),
)
