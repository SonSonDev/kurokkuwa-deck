"""The windows of a running operation: progress, a name clash to answer, a report of what went wrong."""
from __future__ import annotations

from typing import Protocol

import pygame

from kurokkuwa_core.formatting import format_date, format_size
from kurokkuwa_core.i18n import N_, tr, tr_var, trn
from kurokkuwa_ui.dialogs import choice_layer
from kurokkuwa_ui.layers import CLOSE, ActionListLayer, _dialog_frame
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.views import MenuRow

from .fileops import Answer, Conflict, Decision
from .jobs import Job

_PHASES = {"scanning": N_("Preparing…"), "copying": N_("Working…"), "verifying": N_("Checking…"), "removing": N_("Removing…"),
           "done": N_("Done")}


class LayerHost(Protocol):
    def push(self, layer) -> None: ...
    def remove(self, layer) -> None: ...


class JobLayer:
    """Progress of the running job. Esc cancels it. The controller closes this layer when the job ends."""

    context = "dialog"
    wants_raw_keys = False
    live = True

    def __init__(self, job: Job, title: str):
        self.job, self.title = job, title
        self.closed = False
        self.after_close = None

    def handle(self, action: str) -> str | None:
        if action in ("nav.cancel", "ui.confirm_dialog"):
            self.job.cancel()
        return None

    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        content, row_h = _dialog_frame(p, self.title, 3)
        prog = self.job.progress
        fraction = prog.percent if prog.percent is not None else prog.done_bytes / prog.total_bytes if prog.total_bytes else (prog.done_files / prog.total_files if prog.total_files else 0)
        bar = pygame.Rect(content.x + m.px(skin.margin_u), content.y + row_h // 2, content.w - 2 * m.px(skin.margin_u), max(4, m.px(5)))
        p.fill(bar, skin.palette.line)
        p.fill(pygame.Rect(bar.x, bar.y, max(1, int(bar.w * min(1.0, fraction))), bar.h), skin.palette.accent)
        counts = f"{round(prog.percent * 100)} %" if prog.percent is not None else tr("{done} of {total} items", done=prog.done_files, total=prog.total_files) if prog.total_files else tr_var(_PHASES.get(prog.phase, _PHASES["copying"]))
        if prog.total_bytes:
            counts += "  ·  " + tr("{done} of {total}", done=format_size(prog.done_bytes), total=format_size(prog.total_bytes))
        skin.paint_banner(p, pygame.Rect(content.x, bar.bottom + m.px(4), content.w, row_h), prog.current or tr_var(_PHASES.get(prog.phase, _PHASES["copying"])), True)
        skin.paint_banner(p, pygame.Rect(content.x, bar.bottom + m.px(4) + row_h, content.w, row_h), counts, False)


def conflict_layer(conflict: Conflict, on_answer, *, kind: str) -> ActionListLayer:
    """Ask what to do with a name that is already taken. Left/Right toggle "do this for all"; Enter picks."""
    labels = {Decision.REPLACE: tr("Replace"), Decision.KEEP_BOTH: tr("Keep both"), Decision.MERGE: tr("Merge the folders"),
              Decision.SKIP: tr("Skip"), Decision.CANCEL: tr("Cancel the operation")}
    options = list(conflict.allowed)
    state = {"all": False}

    def details(path, is_dir: bool) -> str:
        try:
            st = path.lstat()
        except OSError:
            return "—"
        return (tr("Folder") if is_dir else format_size(st.st_size)) + "  ·  " + format_date(st.st_mtime)

    def rows() -> list[MenuRow]:
        out = [MenuRow(labels[d]) for d in options]
        out.append(MenuRow(tr("Do this for all the other clashes"), tr("yes") if state["all"] else tr("no")))
        return out

    def on_action(action: str, cursor: int) -> str | None:
        if action in ("nav.left", "nav.right"):
            state["all"] = not state["all"]
        elif action == "nav.cancel":
            on_answer(Answer(Decision.CANCEL))
            return CLOSE
        elif action in ("ui.confirm_dialog", "ui.confirm"):
            if cursor == len(options):
                state["all"] = not state["all"]
                return None
            on_answer(Answer(options[cursor], remember=state["all"] and options[cursor] is not Decision.CANCEL))
            return CLOSE
        return None

    title = tr("“{name}” already exists", name=conflict.dst.name)
    lines = lambda: [tr("New: {info}", info=details(conflict.src, conflict.src_is_dir)),
                     tr("Existing: {info}", info=details(conflict.dst, conflict.dst_is_dir))]
    layer = ActionListLayer(title, "dialog", rows, on_action, lines, compact=True)
    layer.cursor = options.index(Decision.KEEP_BOTH) if Decision.KEEP_BOTH in options else 0   # the choice that loses nothing
    return layer


def report_layer(title: str, entries: list[tuple[object, str]], on_close) -> ActionListLayer:
    """What was skipped or failed, one line each (the first few), with an OK to close."""
    shown = entries[:5]
    lines = [f"{getattr(path, 'name', None) or path or '—'} — {reason}" for path, reason in shown]
    if len(entries) > len(shown):
        lines.append(trn("… and {n} more", "… and {n} more", len(entries) - len(shown)))
    return choice_layer(title, lines, [tr("OK")], lambda i: on_close(), cancel_index=0)
