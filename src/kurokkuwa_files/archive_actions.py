"""Archives in the explorer: opening one as a folder, opening a file from inside one, extracting. Same conventions as the other
controllers: `handle(action)` returns True when it took the action; long work runs as a job with progress and cancel."""
from __future__ import annotations

import hashlib
import os
import shutil
import time
from pathlib import Path

from kurokkuwa_core.i18n import N_, tr, tr_var, trn
from kurokkuwa_media import comic_convert

from . import archive_write, archives, fileops
from .archives import Archive, ArchiveError, Limits
from .browser import BrowserState
from .fileops import OpResult, Progress
from kurokkuwa_media.filekinds import kind_of
from .jobs import JobContext
from .listing import Entry
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

HANDLED = frozenset({"file.extract", "file.cbz"})
MAX_OPEN_BYTES = 128 * 1024 * 1024
_REASONS = {"encrypted": N_("This archive is password-protected; passwords are not guessed"),
            "corrupt": N_("This archive is damaged or not what its name says"),
            "unsupported": N_("This kind of archive is not supported"),
            "missing_tool": N_("The 7z program is not installed"),
            "too_many": N_("This archive holds too many items to be safe"),
            "too_big": N_("This archive would unpack to more than the limit (Settings → Files)"),
            "too_dense": N_("This archive is compressed far more than normal data, a sign of a decompression bomb"),
            "no_space": N_("There is not enough free space to unpack this archive"),
            "unsafe": N_("This archive tries to write outside its folder")}


def reason_text(exc: ArchiveError) -> str:
    return tr_var(_REASONS.get(exc.reason, N_("This archive cannot be read"))) + (f" ({exc.detail})" if exc.detail and exc.reason == "corrupt" else "")


class ArchiveController:
    def __init__(self, active, files, store, host, notify, cache_dir: Path, reload_all):
        self._active, self.files, self.store, self.host, self.notify = active, files, store, host, notify
        self.cache_dir, self.reload_all = Path(cache_dir), reload_all
        self.open_after = lambda entry, entries: None      # the application sets it: open a (temporary) file with its viewer

    @property
    def browser(self) -> BrowserState:
        return self._active()

    def limits(self) -> Limits:
        return Limits(max_total=int(self.store.get("explorer.archive_limit")) * 1024 ** 3)

    def handle(self, action: str) -> bool:
        if action not in HANDLED:
            return False
        self._extract() if action == "file.extract" else self._make_cbz()
        return True

    # --- opening an archive as a folder
    def open_archive(self, path: str) -> None:
        def work(ctx: JobContext) -> OpResult:
            ctx.progress(Progress(phase="scanning", current=os.path.basename(path)))
            res = OpResult()
            try:
                res.archive = Archive(path)                                  # type: ignore[attr-defined]
            except ArchiveError as exc:
                res.error = exc                                              # type: ignore[attr-defined]
                res.failed.append((Path(path), exc.reason))
            return res

        def done(res: OpResult) -> None:
            exc = getattr(res, "error", None)
            if exc is not None:
                self.notify(reason_text(exc))
                return
            arch = res.archive                                               # type: ignore[attr-defined]
            if arch.refused:
                self.notify(trn("{n} unsafe name was left out", "{n} unsafe names were left out", arch.refused))
            self.browser.enter_archive(arch, path)

        self.files.run_job(tr("Reading the archive"), work, done)

    # --- opening a file from inside one
    def open_member(self, entry: Entry) -> None:
        site = self.browser.site
        if site is None:
            return
        name = entry.path.split("!/", 1)[1]
        if entry.size > MAX_OPEN_BYTES:
            self.notify(tr("This file is too big to open from the archive; extract it instead"))
            return
        self._prune_temp()
        folder = self.cache_dir / "archive-open" / hashlib.sha1(f"{site.file}\0{name}".encode()).hexdigest()[:16]
        target = folder / entry.name

        def work(ctx: JobContext) -> OpResult:
            ctx.progress(Progress(phase="copying", current=entry.name, total_bytes=entry.size))
            res = OpResult()
            try:
                data = site.archive.read(name, MAX_OPEN_BYTES)
                folder.mkdir(parents=True, exist_ok=True)
                part = target.with_name("." + target.name + ".kurokkuwa-part")
                part.write_bytes(data)
                os.replace(part, target)
                res.done.append((Path(name), target))
            except ArchiveError as exc:
                res.error = exc                                              # type: ignore[attr-defined]
                res.failed.append((Path(name), exc.reason))
            except OSError as exc:
                res.failed.append((Path(name), exc.strerror or str(exc)))
            return res

        def done(res: OpResult) -> None:
            exc = getattr(res, "error", None)
            if exc is not None:
                self.notify(reason_text(exc))
            elif res.failed:
                self.notify(tr("Could not open: {reason}", reason=res.failed[0][1]))
            else:
                st = target.stat()
                self.open_after(Entry(entry.name, str(target), False, False, st.st_size, st.st_mtime, kind_of(entry.name)), [])

        self.files.run_job(tr("Opening “{name}”", name=entry.name), work, done)

    def _prune_temp(self, max_age: float = 24 * 3600) -> None:
        root = self.cache_dir / "archive-open"
        if not root.is_dir():
            return
        for d in root.iterdir():
            try:
                if time.time() - d.stat().st_mtime > max_age:
                    shutil.rmtree(d, ignore_errors=True)
            except OSError as exc:
                log.debug("_prune_temp: ignored %s", exc)

    # --- extracting
    def _extract(self) -> None:
        b = self.browser
        limits = self.limits()
        if b.site is not None:
            site = b.site
            names = [t.split("!/", 1)[1] for t in b.targets()]
            if not names:
                return
            jobs = [(Path(site.file), site.archive, names, site.inner)]
        else:
            files = [t for t in b.targets() if archives.archive_kind(os.path.basename(t)) and os.path.isfile(t)]
            if not files:
                self.notify(tr("Select an archive to extract"))
                return
            jobs = [(Path(f), None, None, "") for f in files]

        def work(ctx: JobContext) -> OpResult:
            total = OpResult()
            for i, (path, arch, names, strip) in enumerate(jobs):
                if ctx.cancel.is_set():
                    total.cancelled = True
                    break
                dest = archives.default_extract_dir(path)
                ctx.progress(Progress(phase="scanning", current=path.name, total_files=len(jobs), done_files=i))
                try:
                    own = arch is None
                    a = Archive(path) if own else arch
                    try:
                        res = a.extract(dest, names, limits=limits, cancel=ctx.cancel, progress=ctx.progress, strip=strip)
                    finally:
                        if own:
                            a.close()
                except ArchiveError as exc:
                    total.error = exc                                        # type: ignore[attr-defined]
                    total.failed.append((path, exc.reason))
                    continue
                total.done.append((path, dest))
                total.skipped.extend(res.skipped)
                total.failed.extend(res.failed)
                total.cancelled = total.cancelled or res.cancelled
            return total

        def done(res: OpResult) -> None:
            self.reload_all()
            if res.cancelled:
                self.notify(tr("Cancelled"))
            elif getattr(res, "error", None) is not None and not res.done:
                self.notify(reason_text(res.error))                          # type: ignore[attr-defined]
            elif res.done:
                dest = res.done[0][1]
                self.notify(tr("Extracted to “{name}”", name=dest.name) + (("  ·  " + trn("{n} item skipped", "{n} items skipped", len(res.skipped))) if res.skipped else ""))
                if self.browser.site is None and Path(self.browser.path) == dest.parent:
                    self.browser.focus_name(dest.name)
            self.files._report(tr("Some items were not extracted"), [(p, r) for p, r in res.failed if p is not None and r != "unsafe"] +
                               [(p, tr("not safe to extract")) for p, r in res.failed if r == "unsafe"])

        self.files.run_job(tr("Extracting"), work, done)

    # --- a CBZ: from pictures, or from an archive
    def _make_cbz(self) -> None:
        """Pictures (or folders of them) become a comic book beside them; a single .zip, .rar, .7z, .cbr or .cb7 is converted the
        same way as in Comics (the original stays)."""
        targets = [Path(t) for t in self.browser.targets()]
        if not targets or self.browser.site is not None:
            self.notify(tr("Select pictures, a folder of pictures or an archive"))
            return
        if len(targets) == 1 and targets[0].is_file() and comic_convert.can_convert(targets[0]):
            source = targets[0]

            def work(ctx: JobContext) -> OpResult:
                res, made = OpResult(), comic_convert.convert_to_cbz(source)
                if made.ok:
                    res.done.append((source, made.target))
                else:
                    res.failed.append((source, comic_convert.reason_text(made.reason)))
                return res
        else:
            dest = fileops.unique_name(Path(self.browser.path), archive_write.default_cbz_name(targets))

            def work(ctx: JobContext) -> OpResult:
                return archive_write.make_cbz(targets, dest, progress=ctx.progress, cancel=ctx.cancel)

        def done(res: OpResult) -> None:
            self.reload_all()
            if res.done:
                name = res.done[0][1].name
                self.browser.focus_name(name)
                self.notify(tr("Created “{name}”", name=name))
            elif res.cancelled:
                self.notify(tr("Cancelled"))
            self.files._report(tr("The comic could not be made"), [(p, r if r != "no pictures" else tr("no pictures")) for p, r in res.failed])

        self.files.run_job(tr("Making the comic"), work, done)
