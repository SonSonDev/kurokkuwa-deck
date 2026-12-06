"""The screen where the user chooses the folders a media app scans: a checklist (see `kurokkuwa_media.folders`).

Enter checks or unchecks the row (the A button), the last row (and the A / Insert keys) add a folder through `add_folder`,
Esc (B) closes and `on_close` runs, where the app rescans if `folders.changed`. Built on the toolkit's action list, so
every skin draws it. The folder chooser itself is the explorer in pick mode (`kurokkuwa_media.pick_layer`)."""
from __future__ import annotations

from collections.abc import Callable

from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_ui.layers import CLOSE, ActionListLayer
from kurokkuwa_ui.views import MenuRow

from .folders import LibraryFolders


def shown(path: str, home: str) -> str:
    """`/home/me/Pictures` as `~/Pictures`."""
    home = home.rstrip("/")
    return "~" + path[len(home):] if home and (path == home or path.startswith(home + "/")) else path


def folders_layer(folders: LibraryFolders, title: str, add_folder: Callable[[Callable[[str], None]], None],
                  on_close: Callable[[], None] = lambda: None, listed_here: Callable[[str], bool] = lambda path: True) -> ActionListLayer:
    """`add_folder(done)` lets the user pick a folder and calls `done(path)` with it (the explorer in pick mode).
    `listed_here` leaves out folders that must not be named now."""
    def folder_rows():
        return [r for r in folders.rows() if listed_here(r.path)]

    def rows() -> list[MenuRow]:
        out = [MenuRow(shown(r.path, folders.home), tr("not found") if r.missing else "", r.checked) for r in folder_rows()]
        return out + [MenuRow(tr("Add a folder…"))]

    def on_action(action: str, cursor: int) -> str | None:
        if action == "nav.cancel":
            return CLOSE
        listed = folder_rows()
        if action == "folders.add" or (action == "folders.toggle" and cursor >= len(listed)):
            add_folder(folders.add)
        elif action == "folders.toggle":
            folders.toggle(listed[cursor].path)
        return None

    def banner() -> list[str]:
        chosen = len(folders.chosen())
        return [tr("Enter checks or unchecks a folder  ·  the last row adds one  ·  Esc closes"),
                trn("{n} folder chosen", "{n} folders chosen", chosen)]

    def menu() -> list[tuple[str, list[str]]]:
        on_folder = layer.cursor < len(folder_rows())
        return [(tr("Folders"), (["folders.toggle"] if on_folder else []) + ["folders.add"])]

    layer = ActionListLayer(title, "folders", rows, on_action, banner, menu=menu)

    def closed() -> None:
        folders.settle()
        on_close()

    layer.after_close = closed
    return layer
