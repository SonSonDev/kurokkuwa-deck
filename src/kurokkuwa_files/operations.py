"""The explorer's file actions: clipboard, paste, rename, create, trash, delete, properties, copy path.

The controller owns no pixels: it asks the host to show layers (dialogs, progress, reports), runs the work through
`fileops` / `trash` in a `Job`, and reports in toasts. Anything long runs in a worker thread; `tick()` (once per frame)
shows the progress layer when the settings say so, relays name clashes to the user and finishes the job.
"""
from __future__ import annotations

import os
import pwd
import shutil
import stat
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from kurokkuwa_core.formatting import format_date, format_size
from kurokkuwa_core.i18n import N_, tr, tr_var, trn
from kurokkuwa_core.settings_store import SettingsStore
from kurokkuwa_ui.dialogs import TextInputLayer, choice_layer
from kurokkuwa_ui.layers import ActionListLayer, CLOSE
from kurokkuwa_ui.views import MenuRow

from . import fileops
from .browser import BrowserState
from .clipboard import Clipboard
from .fileops import Answer, Decision, OpResult, Transfer
from .job_layers import JobLayer, conflict_layer, report_layer
from .jobs import Job, JobContext
from . import archive_write, batch_rename
from .trash import Trash
from .undo import Step, UndoJournal
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

HANDLED = frozenset({"file.undo", "file.zip", "file.copy", "file.cut", "file.paste", "file.rename", "file.trash", "file.delete", "file.copy_path",
                     "file.properties", "browser.new_folder", "browser.new_file", "file.copy_other", "file.move_other"})
SLOW_AFTER = 1.0  # seconds before the progress layer appears when the setting says "only when it takes time"
_NAME_PROBLEMS = {"empty": N_("The name cannot be empty"), "invalid": N_("A name cannot contain “/” and cannot be “.” or “..”"),
                  "too long": N_("The name is too long")}


class LayerHost(Protocol):
    def push(self, layer) -> None: ...
    def remove(self, layer) -> None: ...


@dataclass
class _Active:
    job: Job
    title: str
    on_done: object
    layer: JobLayer | None = None
    conflict: object = None


class FileController:
    def __init__(self, active, other, everyone, store: SettingsStore, trash: Trash, host: LayerHost, notify,
                 text_clipboard: list[str] | None = None, library=None):
        """`active()` is the browser the actions apply to, `other()` the second pane's browser (None unless two lists are
        shown), `everyone()` every browser (they are all reloaded after a change)."""
        self._get_active, self._get_other, self._get_all = active, other, everyone
        self.store, self.trash, self.host, self.notify = store, trash, host, notify
        self.clipboard = Clipboard()
        self.text_clipboard = text_clipboard if text_clipboard is not None else [""]
        self._active: _Active | None = None
        self.journal = UndoJournal(store.get("files.undo_depth"))
        self.library = library          # follows renames and moves so tags and favourites stay with their files

    @property
    def browser(self) -> BrowserState:
        return self._get_active()

    # --- entry point
    def handle(self, action: str) -> bool:
        if action not in HANDLED:
            return False
        if self.browser.site is not None and action != "file.undo":
            self.notify(tr("Archives are read-only: Ctrl+E extracts"))
            return True
        getattr(self, "_" + action.split(".", 1)[1])()
        return True

    @property
    def busy(self) -> bool:
        return self._active is not None

    @property
    def cut_paths(self) -> set[str]:
        return set(self.clipboard.paths) if self.clipboard.mode == "cut" else set()

    # --- clipboard
    def _copy(self) -> None:
        self._set_clipboard("copy")

    def _set_clipboard(self, mode: str) -> None:
        targets = self.browser.targets()
        if not targets:
            return
        self.clipboard = Clipboard(targets, mode)
        word = trn("{n} item copied", "{n} items copied", len(targets)) if mode == "copy" else trn("{n} item cut", "{n} items cut", len(targets))
        self.notify(word)

    def _cut(self) -> None:
        self._set_clipboard("cut")

    def _paste(self) -> None:
        clip = self.clipboard
        if not clip.paths:
            self.notify(tr("Nothing to paste"))
            return
        self._transfer("move" if clip.mode == "cut" else "copy", [Path(p) for p in clip.paths], Path(self.browser.path), from_clipboard=True)

    def _to_other(self, kind: str) -> None:
        other = self._get_other()
        if other is None:
            self.notify(tr("Show two lists to use this (Settings → Browsing → Layout)"))
            return
        targets = self.browser.targets()
        if targets:
            self._transfer(kind, [Path(t) for t in targets], Path(other.path), from_clipboard=False)

    def _copy_other(self) -> None:
        self._to_other("copy")

    def _move_other(self) -> None:
        self._to_other("move")

    def _transfer(self, kind: str, sources: list[Path], dest: Path, *, from_clipboard: bool, then=lambda result: None) -> None:
        if self._busy_notice():
            return
        policy, verify = self.store.get("files.on_conflict"), self.store.get("files.verify")

        def work(ctx: JobContext) -> OpResult:
            def ask(conflict):
                if policy == "keep_both":
                    return Answer(Decision.KEEP_BOTH, remember=True)
                if policy == "skip":
                    return Answer(Decision.SKIP, remember=True)
                return ctx.ask(conflict)
            return Transfer(kind, sources, dest, ask=ask, progress=ctx.progress, cancel=ctx.cancel, verify=verify).run()

        title = tr("Moving") if kind == "move" else tr("Copying")
        self._start(title, work, lambda res: self._after_transfer(kind, res, dest, from_clipboard, then))

    def _after_transfer(self, kind: str, res: OpResult, dest: Path, from_clipboard: bool = True, then=lambda result: None) -> None:
        for b in self._get_all():
            b.reload()
            if Path(b.path) == dest:
                b.select_paths(str(d) for _, d in res.done if Path(d).parent == dest)
        if kind == "move" and res.ok and from_clipboard:
            self.clipboard = Clipboard()
        then(res)
        if kind == "move" and res.done:
            self._follow([(s, d) for s, d in res.done])
            self._remember(Step("move", trn("{n} item", "{n} items", len(res.done)), tuple(res.done)))
        done = len(res.done)
        if res.cancelled:
            msg = tr("Cancelled: {n} done", n=done)
        else:
            word = trn("{n} item moved", "{n} items moved", done) if kind == "move" else trn("{n} item copied", "{n} items copied", done)
            extra = []
            if res.skipped:
                extra.append(tr("{n} skipped", n=len(res.skipped)))
            if res.failed:
                extra.append(tr("{n} failed", n=len(res.failed)))
            msg = word + (" · " + ", ".join(extra) if extra else "")
        self.notify(msg)
        # skipping because the name is taken is a choice (or a setting), not a problem worth a window
        unusual = [s for s in res.skipped if s[1] not in ("already exists", "already in this folder")]
        self._report(tr("Some items were not done"), [*res.failed, *unusual])

    def _report(self, title: str, entries) -> None:
        if not entries:
            return
        self.host.push(report_layer(title, [(p, tr_var(_REASONS.get(r, r))) for p, r in entries], lambda: None))

    # --- rename and create
    def _name_validator(self, directory: Path, current: str | None):
        def validate(value: str) -> str:
            problem = fileops.validate_name(value)
            if problem:
                return tr_var(_NAME_PROBLEMS[problem])
            if value != current and os.path.lexists(directory / value):
                return tr("An item with this name already exists")
            return ""
        return validate

    def _rename(self) -> None:
        targets = self.browser.targets()
        if len(targets) > 1:
            self._batch_rename([Path(t) for t in targets])
            return
        if not targets:
            self.notify(tr("Nothing to rename"))
            return
        path = Path(targets[0])

        def submit(value: str) -> str | None:
            try:
                new = fileops.rename(path, value)
            except OSError as exc:
                return exc.strerror or str(exc)
            self._reload_all()
            self.browser.focus_name(new.name)
            if new != path:
                self._follow([(path, new)])
                self._remember(Step("rename", path.name, ((path, new),)))
            self.notify(tr("Renamed to “{name}”", name=new.name))
            return None

        self.host.push(TextInputLayer(tr("Rename"), tr("New name for “{name}”", name=path.name), path.name, submit,
                                      self._name_validator(path.parent, path.name), select="stem", paste=lambda: self.text_clipboard[0]))

    def _new(self, make, default: str, title: str, prompt: str) -> None:
        directory = Path(self.browser.path)
        name = fileops.unique_name(directory, default).name

        def submit(value: str) -> str | None:
            try:
                made = make(directory, value)
            except OSError as exc:
                return exc.strerror or str(exc)
            self._reload_all()
            self.browser.focus_name(made.name)
            self.notify(tr("Created “{name}”", name=made.name))
            return None

        self.host.push(TextInputLayer(title, prompt, name, submit, self._name_validator(directory, None),
                                      select="stem" if make is fileops.make_file else "all", paste=lambda: self.text_clipboard[0]))

    def _new_folder(self) -> None:
        self._new(fileops.make_dir, tr("New folder"), tr("New folder"), tr("Name of the new folder"))

    def _new_file(self) -> None:
        self._new(fileops.make_file, tr("New file.txt"), tr("New file"), tr("Name of the new file"))

    # --- zip
    def _zip(self) -> None:
        targets = [Path(t) for t in self.browser.targets()]
        if not targets or self._busy_notice():
            return
        directory = Path(self.browser.path)
        dest = fileops.unique_name(directory, archive_write.default_zip_name(targets))

        def work(ctx: JobContext) -> OpResult:
            return archive_write.make_zip(targets, dest, progress=ctx.progress, cancel=ctx.cancel)

        def done(res: OpResult) -> None:
            self._reload_all()
            if res.ok:
                self.browser.focus_name(dest.name)
                self.notify(tr("Created “{name}”", name=dest.name))
            elif res.cancelled:
                self.notify(tr("Cancelled"))
            self._report(tr("The archive could not be made"), res.failed)

        self._start(tr("Making the archive"), work, done)

    # --- batch rename and undo
    _MODES = (("numbering", N_("Number them"), N_("A pattern such as Holiday-{n:03}; the extension is kept.")),
              ("replace", N_("Find and replace"), N_("Type find=>replace, for example IMG=>Holiday.")),
              ("lower", N_("lower case"), N_("Every name in lower case.")),
              ("upper", N_("UPPER CASE"), N_("Every name in upper case.")),
              ("title", N_("Capitalise Words"), N_("Each word starts with a capital letter.")))
    _BATCH_PROBLEMS = {"invalid": N_("This would give a name that is not allowed"), "duplicate": N_("Two items would get the same name"),
                       "taken": N_("A name is already used by another item"), "nothing": N_("No name would change")}

    def _batch_rename(self, paths: list[Path]) -> None:
        count = trn("{n} item", "{n} items", len(paths))

        def choose(i: int) -> None:
            mode, label, example = self._MODES[i]
            if mode in ("numbering", "replace"):
                self._batch_text(paths, mode, tr_var(label), tr_var(example))
            else:
                self._batch_apply(batch_rename.plan(paths, mode, ""))

        self.host.push(choice_layer(tr("Rename {count}", count=count), [tr("How should the new names be made?")],
                                    [tr_var(m[1]) for m in self._MODES] + [tr("Cancel")], choose, cancel_index=len(self._MODES)))

    def _batch_text(self, paths: list[Path], mode: str, title: str, prompt: str) -> None:
        layer: TextInputLayer

        def current(value: str):
            return batch_rename.plan(paths, mode, value)

        def show(value: str) -> None:
            p = current(value)
            layer.hint = (f"{p.pairs[0][0].name} → {p.pairs[0][1]}" + (f"  (+{len(p.pairs) - 1})" if len(p.pairs) > 1 else "")) if p.pairs and not p.problem else tr("Enter renames, Esc cancels")

        def validate(value: str) -> str:
            if not value.strip():
                return ""
            p = current(value)
            return tr_var(self._BATCH_PROBLEMS[p.problem]) if p.problem else ""

        def submit(value: str) -> str | None:
            p = current(value)
            if p.problem:
                return tr_var(self._BATCH_PROBLEMS[p.problem])
            return self._batch_apply(p)

        layer = TextInputLayer(title, prompt, "{name}_{n:02}" if mode == "numbering" else "", submit, validate, select="all",
                               on_change=show, hint=tr("Enter renames, Esc cancels"))
        self.host.push(layer)

    def _batch_apply(self, plan: batch_rename.Plan) -> str | None:
        if plan.problem:
            self.notify(tr_var(self._BATCH_PROBLEMS[plan.problem]))
            return None
        try:
            done = batch_rename.apply(plan)
        except OSError as exc:
            return exc.strerror or str(exc)
        self._reload_all()
        self._follow(done)
        self._remember(Step("rename", trn("{n} item", "{n} items", len(done)), tuple(done)))
        self.notify(trn("{n} item renamed", "{n} items renamed", len(done)))
        return None

    on_moved = staticmethod(lambda pairs: None)        # the application sets it: the vault rules follow too

    def _follow(self, pairs) -> None:
        pairs = [(str(a), str(b)) for a, b in pairs]
        if self.library is not None:
            self.library.moved(pairs)
        self.on_moved(pairs)

    def _remember(self, step: Step) -> None:
        self.journal.depth = self.store.get("files.undo_depth")
        self.journal.record(step)

    _UNDO_PROBLEMS = {"gone": N_("the item is no longer there"), "taken": N_("the old name is used again"),
                      "partial": N_("some items could not be put back")}

    def _undo(self) -> None:
        if self._busy_notice():
            return
        step, problem = self.journal.undo(self.trash)
        if step is None:
            self.notify(tr("Nothing to undo"))
            return
        self._reload_all()
        if step.kind in ("rename", "move") and not problem:
            self._follow([(now, old) for old, now in step.pairs])
        what = {"rename": tr("Rename undone"), "move": tr("Move undone"), "trash": tr("Restored from the trash")}.get(step.kind, tr("Undone"))
        if problem in self._UNDO_PROBLEMS:
            self.notify(tr("{what}: {reason}", what=what, reason=tr_var(self._UNDO_PROBLEMS[problem])))
        elif problem:
            self.notify(tr("Could not undo: {reason}", reason=problem))
        else:
            self.notify(f"{what}: {step.label}")

    def _reload_all(self) -> None:
        for b in self._get_all():
            b.reload()

    # --- trash and delete
    def _describe(self, targets: list[str]) -> str:
        return f"“{Path(targets[0]).name}”" if len(targets) == 1 else tr("{n} items", n=len(targets))

    def _trash(self) -> None:
        targets = self.browser.targets()
        if not targets or self._busy_notice():
            return
        mode = self.store.get("files.confirm_trash")
        if mode == "always" or (mode == "several" and len(targets) > 1):
            self.host.push(choice_layer(tr("Move to the trash?"), [self._describe(targets), tr("You can restore it from the trash.")],
                                        [tr("Move to the trash"), tr("Cancel")], lambda i: self._do_trash(targets) if i == 0 else None,
                                        cancel_index=1, default=0))
        else:
            self._do_trash(targets)

    def transfer_to(self, kind: str, sources: list[str], dest: str, then=lambda result: None) -> None:
        """Copy or move paths into a folder (conflicts, progress, verification as usual); `then(result)` runs at the end."""
        self._transfer(kind, [Path(s) for s in sources], Path(dest), from_clipboard=False, then=then)

    def run_job(self, title: str, work, on_done) -> None:
        """Run `work(ctx) -> OpResult` in the background with the usual progress and cancel; `on_done(result)` after."""
        if self._busy_notice():
            return
        self._start(title, work, on_done)

    def trash_paths(self, paths: list[str], then=lambda: None) -> None:
        """Move paths to the trash (undoable) without asking: the caller already asked."""
        if self._busy_notice():
            return
        self._do_trash(paths, then)

    def _do_trash(self, targets: list[str], then=lambda: None) -> None:
        entries = []

        def work(ctx: JobContext) -> OpResult:
            res = OpResult()
            ctx.progress(fileops.Progress(total_files=len(targets), phase="copying"))
            for i, p in enumerate(targets):
                if ctx.cancel.is_set():
                    res.cancelled = True
                    break
                try:
                    entries.append(self.trash.trash(Path(p)))
                    res.done.append((Path(p), Path(p)))
                except OSError as exc:
                    res.failed.append((Path(p), exc.strerror or str(exc)))
                ctx.progress(fileops.Progress(total_files=len(targets), done_files=i + 1, current=Path(p).name, phase="copying"))
            return res

        def done(res: OpResult) -> None:
            self._reload_all()
            if entries:
                self._remember(Step("trash", trn("{n} item", "{n} items", len(entries)), entries=tuple(entries)))
            then()
            self.notify(trn("{n} item moved to the trash", "{n} items moved to the trash", len(res.done)) if not res.cancelled
                        else tr("Cancelled: {n} done", n=len(res.done)))
            self._report(tr("Some items were not done"), res.failed)

        self._start(tr("Moving to the trash"), work, done)

    def _delete(self) -> None:
        targets = self.browser.targets()
        if not targets or self._busy_notice():
            return
        paths = [Path(t) for t in targets]
        self.host.push(choice_layer(tr("Delete for good?"), [self._describe(targets), tr("This cannot be undone.")],
                                    [tr("Cancel"), tr("Delete for good")], lambda i: self._do_delete(paths) if i == 1 else None,
                                    cancel_index=0, default=0))

    def _do_delete(self, paths: list[Path]) -> None:
        def work(ctx: JobContext) -> OpResult:
            return fileops.delete_permanently(paths, ctx.cancel)

        def done(res: OpResult) -> None:
            self._reload_all()
            if self.library is not None:
                self.library.forget(str(s) for s, _ in res.done)
            self.notify(trn("{n} item deleted", "{n} items deleted", len(res.done)))
            self._report(tr("Some items were not done"), res.failed)

        self._start(tr("Deleting"), work, done)

    # --- copy path, properties
    def _copy_path(self) -> None:
        targets = self.browser.targets()
        if not targets:
            return
        text = "\n".join(targets)
        self.text_clipboard[0] = text
        if shutil.which("wl-copy"):
            try:
                subprocess.run(["wl-copy"], input=text.encode(), timeout=2, check=False)
            except (OSError, subprocess.SubprocessError) as exc:
                log.debug("_copy_path: ignored %s", exc)
        self.notify(tr("{n} paths copied", n=len(targets)) if len(targets) > 1 else tr("Path copied"))

    def _properties(self) -> None:
        targets = [Path(t) for t in self.browser.targets()]
        if not targets:
            return
        box: dict = {"size": None}

        def measure() -> None:
            box["size"] = fileops.measure(targets)

        thread = threading.Thread(target=measure, daemon=True, name="measure")
        thread.start()

        def rows() -> list[MenuRow]:
            out: list[MenuRow] = []
            size = box["size"]
            size_text = tr("measuring…") if size is None else format_size(size[0]) + "  ·  " + trn("{n} file", "{n} files", size[1])
            if len(targets) == 1:
                p = targets[0]
                try:
                    st = p.lstat()
                except OSError:
                    return [MenuRow(tr("Gone"), tr("This item no longer exists"))]
                kind = tr("Folder") if stat.S_ISDIR(st.st_mode) else tr("Link") if stat.S_ISLNK(st.st_mode) else tr("File")
                out += [MenuRow(tr("Name"), p.name), MenuRow(tr("Location"), str(p.parent)), MenuRow(tr("Type"), kind)]
                if stat.S_ISLNK(st.st_mode):
                    out.append(MenuRow(tr("Points to"), os.readlink(p)))
                out += [MenuRow(tr("Size"), size_text), MenuRow(tr("Modified"), format_date(st.st_mtime)),
                        MenuRow(tr("Permissions"), f"{stat.filemode(st.st_mode)}  ({st.st_mode & 0o777:03o})"),
                        MenuRow(tr("Owner"), _owner(st.st_uid))]
            else:
                out += [MenuRow(tr("Selection"), tr("{n} items", n=len(targets))), MenuRow(tr("Size"), size_text),
                        MenuRow(tr("Location"), str(targets[0].parent) if len({t.parent for t in targets}) == 1 else tr("several folders"))]
            try:
                du = shutil.disk_usage(targets[0].parent)
                out.append(MenuRow(tr("Free space"), tr("{free} of {total}", free=format_size(du.free), total=format_size(du.total))))
            except OSError as exc:
                log.debug("rows: ignored %s", exc)
            return out

        layer = ActionListLayer(tr("Properties"), "menu", rows, lambda a, c: CLOSE if a in ("nav.cancel", "ui.confirm") else None)
        layer.live = True
        self.host.push(layer)

    # --- jobs
    def _busy_notice(self) -> bool:
        if self._active:
            self.notify(tr("Another operation is still running"))
        return self._active is not None

    def _start(self, title: str, work, on_done) -> None:
        job = Job(title, work).start()
        self._active = _Active(job, title, on_done)
        if self.store.get("files.progress") == "always":
            self._show_progress()

    def _show_progress(self) -> None:
        a = self._active
        if a and a.layer is None:
            a.layer = JobLayer(a.job, a.title)
            self.host.push(a.layer)

    def tick(self) -> None:
        """Once per frame: show progress when due, relay a name clash, finish the job."""
        a = self._active
        if a is None:
            return
        job = a.job
        if job.done:
            for layer in (a.conflict, a.layer):
                if layer is not None:
                    self.host.remove(layer)
            self._active = None
            res = job.result or OpResult()
            if job.error:
                self.notify(tr("The operation failed: {error}", error=job.error))
            a.on_done(res)
            return
        if a.layer is None and self.store.get("files.progress") == "when_slow" and job.elapsed >= SLOW_AFTER:
            self._show_progress()
        if job.conflict is not None and a.conflict is None:
            conflict = job.conflict

            def answer(ans: Answer) -> None:
                job.answer(ans)
                a.conflict = None

            a.conflict = conflict_layer(conflict, answer, kind="copy")
            self.host.push(a.conflict)


# reasons produced by fileops (English strings used as keys); anything else is a system message, shown as it is
_REASONS = {"already exists": N_("already exists"), "already in this folder": N_("already in this folder"),
            "no longer exists": N_("no longer exists"), "not a regular file": N_("not a regular file"),
            "a folder cannot be put inside itself": N_("a folder cannot be put inside itself"),
            "the destination is not a folder": N_("the destination is not a folder")}


def _owner(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)
