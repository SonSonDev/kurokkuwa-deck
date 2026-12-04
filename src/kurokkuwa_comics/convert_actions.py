"""Converting a .zip, .rar, .7z, .cbr or .cb7 to a CBZ from the shelf or the sheet. Mixed into `App`.

The work runs in a worker thread (a big archive takes a while). What the owner attached to the old file (tags, favourite,
collections, the order under a tag, the reading place) goes to the new CBZ, which is then the comic."""
from __future__ import annotations

import os
from pathlib import Path

from kurokkuwa_core.i18n import tr
from kurokkuwa_media import comic_edit
from kurokkuwa_media.comic_convert import can_convert, convert_to_cbz, reason_text
from kurokkuwa_ui.dialogs import choice_layer


class ConvertActions:
    def _convert_current(self) -> None:
        e = self.state.current if self.state.zone != "rail" and not self.state.is_list else None
        self._ask_convert(e.path if e is not None else "")

    def _ask_convert(self, path: str) -> None:
        if not path or not can_convert(path) or not self.catalogue.can_open(path):
            self.toast(tr("Only a .zip, .rar, .7z, .cbr or .cb7 can be converted"))
            return
        lines = [os.path.basename(path), tr("A new .cbz is made beside it; its tags, lists and reading place go with it.")]
        options = [tr("Cancel"), tr("Convert, keep the original"), tr("Convert, move the original to the copies folder")]

        def chosen(i: int) -> None:
            if i == 0:
                return
            folder = comic_edit.backup_folder(self._data_dir) if i == 2 else None
            self.toast(tr("Converting…"))
            self.converter.submit(lambda: convert_to_cbz(Path(path), folder), lambda res, exc: self._converted(path, res, exc))

        self.push(choice_layer(tr("Convert to CBZ"), lines, options, chosen, cancel_index=0, default=0))

    def _converted(self, old: str, result, error) -> None:
        if error is not None or result is None or not result.ok:
            self.toast(reason_text(result.reason if result is not None else "failed"))
            return
        self.catalogue.carry(old, str(result.target))
        self.rescan()                                          # the new CBZ comes into the library (and the old file may leave it)
        self.toast(tr("Converted: {name}", name=result.target.name))
