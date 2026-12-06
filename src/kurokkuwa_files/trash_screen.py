"""The trash as a list: restore, delete for good, empty. Built on the toolkit's ActionListLayer; the logic is in `Trash`."""
from __future__ import annotations

import time
from collections.abc import Callable

from kurokkuwa_core.formatting import format_date, format_size
from kurokkuwa_core.i18n import tr, trn
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_ui.dialogs import choice_layer
from kurokkuwa_ui.layers import CLOSE, ActionListLayer
from kurokkuwa_ui.views import MenuRow

from .trash import Trash, TrashEntry
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

RETENTION_DAYS = {"never": 0, "month": 30, "quarter": 90}
from .screen_menus import trash_menu


def expired(entries: list[TrashEntry], days: int, now: float | None = None) -> list[TrashEntry]:
    if days <= 0:
        return []
    limit = (now if now is not None else time.time()) - days * 86400
    return [e for e in entries if e.deleted < limit]


def apply_retention(trash: Trash, days: int, now: float | None = None) -> int:
    """Delete for good what is older than `days`; returns how many. Called when the trash screen opens, never in the background."""
    gone = 0
    with trash.batch():
        for e in expired(trash.entries(), days, now):
            try:
                trash.purge(e)
                gone += 1
            except OSError as exc:
                log.debug("apply_retention: ignored %s", exc)
    return gone


def listed(trash: Trash) -> list[TrashEntry]:
    """What the trash screen lists: not what the vault holds while it is closed."""
    return [e for e in trash.entries() if trash.shown(e.original)]


def trash_layer(trash: Trash, store: SettingsStore, host, notify: Callable[[str], None], on_change: Callable[[], None]) -> ActionListLayer:
    gone = apply_retention(trash, RETENTION_DAYS.get(store.get("files.trash_retention"), 0))
    state = {"entries": listed(trash)}
    if gone:
        notify(trn("{n} old item deleted for good", "{n} old items deleted for good", gone))

    def refresh() -> None:
        state["entries"] = listed(trash)
        on_change()

    def rows() -> list[MenuRow]:
        return [MenuRow(e.name + ("/" if e.is_dir else ""),
                        f"{e.original.parent}  ·  {format_size(e.size)}  ·  {format_date(e.deleted)}") for e in state["entries"]]

    def restore(entry: TrashEntry) -> None:
        try:
            dest = trash.restore(entry)
            notify(tr("Restored to {path}", path=str(dest.parent)))
        except OSError as exc:
            notify(tr("Could not restore: {reason}", reason=exc.strerror or str(exc)))
        refresh()

    def purge(entry: TrashEntry) -> None:
        try:
            trash.purge(entry)
            notify(tr("Deleted for good: {name}", name=entry.name))
        except OSError as exc:
            notify(tr("Could not delete: {reason}", reason=exc.strerror or str(exc)))
        refresh()

    def empty() -> None:
        res = trash.empty()
        notify(trn("{n} item deleted for good", "{n} items deleted for good", len(res.done)))
        refresh()

    def on_action(action: str, cursor: int) -> str | None:
        entries = state["entries"]
        if action == "nav.cancel":
            return CLOSE
        if action == "trash.empty":
            if not entries:
                notify(tr("The trash is empty"))
            elif store.get("files.confirm_empty"):
                host.push(choice_layer(tr("Empty the trash?"), [trn("{n} item will be deleted for good.", "{n} items will be deleted for good.", len(entries)),
                                                                  tr("This cannot be undone.")],
                                       [tr("Cancel"), tr("Empty the trash")], lambda i: empty() if i == 1 else None, cancel_index=0, default=0))
            else:
                empty()
        elif entries and action == "trash.restore":
            restore(entries[cursor])
        elif entries and action == "trash.purge":
            host.push(choice_layer(tr("Delete for good?"), [entries[cursor].name, tr("This cannot be undone.")],
                                   [tr("Cancel"), tr("Delete for good")], lambda i, e=entries[cursor]: purge(e) if i == 1 else None,
                                   cancel_index=0, default=0))
        return None

    return ActionListLayer(tr("Trash"), "trash", rows, on_action,
                           lambda: tr("The trash is empty") if not state["entries"] else tr("Enter restores, Delete deletes for good, Shift+Delete empties"),
                           menu=lambda: trash_menu(state["entries"]))
