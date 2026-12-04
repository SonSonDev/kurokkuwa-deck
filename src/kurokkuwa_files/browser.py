"""State and behaviour of the folder browser. Pure: no Pygame import, the UI only draws it and feeds it actions."""
from __future__ import annotations

import os
import threading
from dataclasses import dataclass, replace

from kurokkuwa_media.filekinds import kind_of
from .listing import Entry, Listing, ListingError, SortKey, SortSpec, list_dir, sort_entries
from .search import matcher
from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_ui.metrics import Viewport, scroll_to

_REASONS = {"not_found": N_("this folder no longer exists"), "not_a_directory": N_("this is not a folder"),
            "permission_denied": N_("permission denied"), "io_error": N_("the folder cannot be read")}


# Actions this state implements; the application tells the user about the others ("not available yet").
HANDLED_ACTIONS = frozenset({
    "nav.up", "nav.down", "nav.left", "nav.right", "nav.page_up", "nav.page_down", "nav.first", "nav.last",
    "nav.cancel", "nav.scroll_up", "nav.scroll_down", "browser.open", "browser.parent", "browser.back", "browser.forward", "browser.refresh",
    "browser.hidden", "browser.view", "select.toggle", "select.extend_up", "select.extend_down", "select.all",
    "select.none", "select.invert"})


@dataclass
class Results:
    """A list of entries from many folders (a search, "every picture") shown instead of one folder's listing."""
    title: str
    source: object                  # has snapshot() -> list[Entry], running, cancel()
    entries: tuple = ()


@dataclass
class ArchiveSite:
    """The browser is looking inside an archive (read-only): `inner` is the folder shown, "" for the top."""
    archive: object            # archives.Archive
    file: str                  # the archive file on disk
    inner: str = ""


class _PendingGo:
    """A folder being listed on a worker thread while the interface stays responsive."""

    def __init__(self, path: str, record: bool, focus: str | None, show_hidden: bool, sort: SortSpec):
        self.path, self.record, self.focus = path, record, focus
        self.result: Listing | ListingError | None = None
        self._thread = threading.Thread(target=self._run, args=(show_hidden, sort), daemon=True)
        self._thread.start()

    def _run(self, show_hidden: bool, sort: SortSpec) -> None:
        self.result = list_dir(self.path, show_hidden=show_hidden, sort=sort)

    def wait(self, seconds: float) -> bool:
        self._thread.join(seconds)
        return self.result is not None


GO_WAIT = 0.15  # seconds a folder change waits for the listing before it carries on in the background


@dataclass(frozen=True)
class OpenFile:
    """Effect: the user asked to open a file; the application decides how."""
    entry: Entry


class BrowserState:
    def __init__(self, path: str, *, view: str = "list", show_hidden: bool = False, sort: SortSpec = SortSpec()):
        self.path = os.path.abspath(path)
        self.view = view
        self.show_hidden = show_hidden
        self.sort = sort
        self.cursor = 0
        self.top = 0  # first visible row (list) or grid row, kept by `follow`
        self.selected: set[str] = set()  # paths of the selected entries of the current folder
        self.notice = ""  # one-line message for the status bar; the application shows then clears it
        self._back: list[str] = []
        self._forward: list[str] = []
        self._memory: dict[str, str] = {}  # folder -> name under the cursor when it was left
        self._anchor: int | None = None  # start of a Shift+arrow selection
        self._base: set[str] = set()
        self.site: ArchiveSite | None = None  # when set, the list shows a folder inside this archive
        self.results: Results | None = None  # when set, the list shows these instead of the folder
        self.filter = ""                     # hides the entries whose name does not match (this folder or the results)
        self.filter_case, self.filter_accents = False, True
        self._cache: tuple[Entry, ...] | None = None
        self._pending: _PendingGo | None = None  # a folder change still being listed (see `_go`, `poll`)
        self.listing: Listing | ListingError = list_dir(self.path, show_hidden=show_hidden, sort=sort)
        self._place_cursor(None)

    # --- reading
    @property
    def entries(self) -> tuple[Entry, ...]:
        if self._cache is None:
            if self.site is not None:
                base = tuple(sort_entries(self._site_entries(), self.sort))
            elif self.results is not None:
                base = self.results.entries
            else:
                base = self.listing.entries if isinstance(self.listing, Listing) else ()
            if self.filter:
                test = matcher(self.filter, self.filter_case, self.filter_accents)
                base = tuple(e for e in base if test(e.name))
            self._cache = base
        return self._cache

    def _invalidate(self) -> None:
        self._cache = None

    # --- inside an archive
    def _site_entries(self) -> list[Entry]:
        site = self.site
        out = []
        for m in site.archive.listdir(site.inner) or []:
            name = m.name.rsplit("/", 1)[-1]
            out.append(Entry(name, f"{site.file}!/{m.name}", m.is_dir, False, 0 if m.is_dir else m.size, m.mtime,
                             "dir" if m.is_dir else kind_of(name)))
        return out

    def enter_archive(self, archive, file: str) -> None:
        self.cancel_results()
        self.results, self.filter = None, ""
        if self.current:
            self._memory[self.path] = self.current.name
        self.site = ArchiveSite(archive, file)
        self._show_site_top()

    def _show_site_top(self, focus: str | None = None) -> None:
        self._invalidate()
        self.selected.clear()
        self._anchor = None
        self.cursor = self.top = 0
        if focus:
            self._place_cursor(focus)

    def leave_archive(self) -> None:
        site, self.site = self.site, None
        if site is not None:
            close = getattr(site.archive, "close", None)
            if close:
                close()
        self._invalidate()
        self.filter = ""
        self.reload()
        if site is not None:
            self.focus_name(os.path.basename(site.file))

    def crumbs_inside(self) -> tuple[str, ...]:
        return (os.path.basename(self.site.file), *[p for p in self.site.inner.split("/") if p]) if self.site else ()

    def _site_go(self, inner: str, focus: str | None = None) -> None:
        self.site.inner = inner
        self.filter = ""
        self._show_site_top(focus)

    @property
    def error(self) -> str | None:
        if self.results is None and isinstance(self.listing, ListingError):
            return tr_var(_REASONS.get(self.listing.reason, self.listing.reason))
        return None

    @property
    def current(self) -> Entry | None:
        return self.entries[self.cursor] if self.entries else None

    # --- loading
    def _place_cursor(self, name: str | None) -> None:
        names = [e.name for e in self.entries]
        self.cursor = names.index(name) if name in names else min(self.cursor, max(0, len(names) - 1))

    def reload(self) -> None:
        keep = self.current.name if self.current else None
        if self.site is not None:
            self._invalidate()
            self._place_cursor(keep)
            return
        if self.results is not None:
            self.refresh_results()
            return
        self.listing = list_dir(self.path, show_hidden=self.show_hidden, sort=self.sort)
        self._invalidate()
        paths = {e.path for e in self.entries}
        self.selected &= paths
        self._anchor = None
        self._place_cursor(keep)

    def _go(self, path: str, *, record: bool = True, focus: str | None = None) -> bool:
        path = os.path.abspath(path)
        if path == self.path:
            self._pending = None
            return False
        pending = _PendingGo(path, record, focus, self.show_hidden, self.sort)
        if not pending.wait(GO_WAIT):  # a big folder: keep the interface alive, `poll` finishes the move
            self._pending = pending
            self.notice = tr("Opening {name}…", name=os.path.basename(path) or path)
            return True
        self._pending = None
        return self._finish_go(pending)

    @property
    def loading(self) -> bool:
        return self._pending is not None

    def poll(self) -> bool:
        """Finish a folder change that was listed in the background; True when the screen changed."""
        pending = self._pending
        if pending is None or pending.result is None:
            return False
        self._pending = None
        self._finish_go(pending)
        return True

    def _finish_go(self, pending: _PendingGo) -> bool:
        path, record, focus, result = pending.path, pending.record, pending.focus, pending.result
        if isinstance(result, ListingError):  # stay where we are
            self.notice = tr("Cannot open {name}: {reason}", name=os.path.basename(path) or path,
                             reason=tr_var(_REASONS.get(result.reason, result.reason)))
            return False
        if self.current and self.results is None and self.site is None:
            self._memory[self.path] = self.current.name
        self.cancel_results()
        if self.site is not None:
            close = getattr(self.site.archive, "close", None)
            if close:
                close()
            self.site = None
        self.results, self.filter = None, ""
        if record:
            self._back.append(self.path)
            self._forward.clear()
        self.path, self.listing = path, result
        self._invalidate()
        self.selected.clear()
        self._anchor = None
        self.top = 0
        self._place_cursor(focus or self._memory.get(path))
        if focus is None and path not in self._memory:
            self.cursor = 0
        return True

    # --- actions
    def handle(self, action: str, vp: Viewport = Viewport()) -> OpenFile | None:
        """Apply an action id; returns an effect for the application, if any."""
        if not action.startswith("select.extend"):
            self._anchor = None
        grid = self.view == "grid"
        cols = max(1, vp.columns) if grid else 1
        page = max(1, vp.rows) * cols
        if action == "nav.up":
            self._move(-cols)
        elif action == "nav.down":
            self._move(cols)
        elif action == "nav.left":
            self._move(-1) if grid else self.go_parent()
        elif action == "nav.right":
            self._move(1) if grid else self._open_dir_only()
        elif action == "nav.page_up":
            self._move(-page)
        elif action == "nav.page_down":
            self._move(page)
        elif action == "nav.first":
            self.cursor = 0
        elif action == "nav.last":
            self.cursor = max(0, len(self.entries) - 1)
        elif action in ("nav.scroll_up", "nav.scroll_down"):
            self.scroll(-1 if action.endswith("up") else 1, vp)
        elif action == "nav.cancel":
            if self.selected:
                self.selected.clear()
            elif self.filter:
                self.set_filter("")
            else:
                self.go_parent()
        elif action == "browser.open":
            return self.open_current()
        elif action == "browser.parent":
            self.go_parent()
        elif action == "browser.back":
            self.history(-1)
        elif action == "browser.forward":
            self.history(1)
        elif action == "browser.refresh":
            self.reload()
            self.notice = tr("Refreshed")
        elif action == "browser.hidden":
            self.show_hidden = not self.show_hidden
            self.reload()
        elif action == "browser.view":
            self.view = "grid" if self.view == "list" else "list"
        elif action == "select.toggle":
            self._toggle_current()
        elif action in ("select.extend_up", "select.extend_down"):
            self._extend(-cols if action.endswith("up") else cols)
        elif action == "select.all":
            self.selected = {e.path for e in self.entries}
        elif action == "select.none":
            self.selected.clear()
        elif action == "select.invert":
            self.selected = {e.path for e in self.entries} - self.selected
        return None

    def scroll(self, rows: int, vp: Viewport) -> None:
        """Scroll the view by `rows`; the cursor moves only when it would leave the view (like a mouse wheel)."""
        cols = max(1, vp.columns) if self.view == "grid" else 1
        total_rows = -(-len(self.entries) // cols)
        self.top = min(max(self.top + rows, 0), max(0, total_rows - vp.rows))
        row = min(max(self.cursor // cols, self.top), self.top + max(1, vp.rows) - 1)
        self.cursor = min(max(0, len(self.entries) - 1), row * cols + self.cursor % cols)

    def _move(self, delta: int) -> None:
        self.cursor = min(max(self.cursor + delta, 0), max(0, len(self.entries) - 1))

    def open_current(self) -> OpenFile | None:
        cur = self.current
        if cur is None:
            return None
        if cur.is_dir:
            if self.site is not None:
                self._site_go(cur.path.split("!/", 1)[1])
            else:
                self._go(cur.path)
            return None
        return OpenFile(cur)

    def _open_dir_only(self) -> None:
        if self.current and self.current.is_dir:
            if self.site is not None:
                self._site_go(self.current.path.split("!/", 1)[1])
            else:
                self._go(self.current.path)

    def go_parent(self) -> None:
        if self.site is not None:
            if self.site.inner:
                inner = self.site.inner
                self._site_go(inner.rpartition("/")[0], focus=inner.rsplit("/", 1)[-1])
            else:
                self.leave_archive()
            return
        if self.results is not None:
            self.leave_results()
            return
        parent = os.path.dirname(self.path)
        if parent != self.path:
            self._go(parent, focus=os.path.basename(self.path))

    def history(self, step: int) -> None:
        src, dst = (self._back, self._forward) if step < 0 else (self._forward, self._back)
        if not src:
            return
        target = src.pop()
        dst.append(self.path)
        if not self._go(target, record=False):  # unreachable now: put the stack back as it was
            dst.pop()
            src.append(target)

    # --- what the file operations act on
    def targets(self) -> list[str]:
        """Paths of the selection, or of the item under the cursor when nothing is selected (in listing order)."""
        if self.selected:
            return [e.path for e in self.entries if e.path in self.selected]
        return [self.current.path] if self.current else []

    def focus_name(self, name: str) -> bool:
        for i, e in enumerate(self.entries):
            if e.name == name:
                self.cursor = i
                return True
        return False

    def select_paths(self, paths) -> None:
        wanted = set(paths)
        self.selected = {e.path for e in self.entries if e.path in wanted}

    # --- selection
    def _toggle_current(self) -> None:
        cur = self.current
        if cur is None:
            return
        self.selected ^= {cur.path}
        self._move(1)

    def _extend(self, delta: int) -> None:
        if not self.entries:
            return
        if self._anchor is None:
            self._anchor, self._base = self.cursor, set(self.selected)
        self._move(delta)
        lo, hi = sorted((self._anchor, self.cursor))
        self.selected = self._base | {e.path for e in self.entries[lo:hi + 1]}

    # --- results and filter
    def show_results(self, title: str, source) -> None:
        """Replace the folder's listing by the growing results of `source` (a ScanSource)."""
        self.cancel_results()
        self.results = Results(title, source)
        self.filter = ""
        self.cursor = self.top = 0
        self.selected.clear()
        self._anchor = None
        self._invalidate()
        self.refresh_results()

    def refresh_results(self) -> bool:
        """Take the source's newest entries (sorted like a folder). True if the list changed."""
        if self.results is None:
            return False
        fresh = tuple(sort_entries(self.results.source.snapshot(), self.sort))
        if fresh == self.results.entries:
            return False
        keep = self.current.path if self.current else None
        self.results.entries = fresh
        self._invalidate()
        if keep:
            paths = [e.path for e in self.entries]
            self.cursor = paths.index(keep) if keep in paths else min(self.cursor, max(0, len(paths) - 1))
        self.selected &= {e.path for e in self.entries}
        return True

    def cancel_results(self) -> None:
        if self.results is not None:
            self.results.source.cancel()

    def leave_results(self) -> None:
        self.cancel_results()
        self.results, self.filter = None, ""
        self._invalidate()
        self.reload()

    def set_filter(self, text: str, case: bool = False, accents: bool = True) -> None:
        """Show only the entries whose name matches (see `search.matcher`); the cursor stays on the same item if it still shows."""
        keep = self.current.path if self.current else None
        self.filter, self.filter_case, self.filter_accents = text, case, accents
        self._invalidate()
        paths = [e.path for e in self.entries]
        self.cursor = paths.index(keep) if keep in paths else 0
        self.top = 0
        self.selected &= set(paths)

    # --- sorting
    def set_sort(self, *, key: SortKey | None = None, reverse: bool | None = None, dirs_first: bool | None = None) -> None:
        self.sort = replace(self.sort, key=key or self.sort.key,
                            reverse=self.sort.reverse if reverse is None else reverse,
                            dirs_first=self.sort.dirs_first if dirs_first is None else dirs_first)
        if self.results is not None:
            self.results.entries = ()
        self.reload()

    # --- view support
    def follow(self, vp: Viewport) -> None:
        """Scroll so that the cursor is visible (called by the view, which knows the viewport)."""
        row = self.cursor // max(1, vp.columns) if self.view == "grid" else self.cursor
        total = -(-len(self.entries) // max(1, vp.columns)) if self.view == "grid" else len(self.entries)
        self.top = scroll_to(self.top, row, vp.rows, total)
