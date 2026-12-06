"""What the explorer does while another app asks it to choose media (`--pick`, see `kurokkuwa_media.pick`).

The rules live here, away from the window: which actions stay available (moving around, looking, selecting; nothing that
changes files), what Enter and the confirm key choose, when Escape cancels, and the texts of the banner. The application asks
`Picker.intercept()` first for every action. Pure: no Pygame."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from kurokkuwa_core.i18n import N_, tr, tr_var
from kurokkuwa_core.log import get as get_logger
from kurokkuwa_media.pick import EXIT_CANCELLED, EXIT_CHOSEN, PickRequest, write_result

log = get_logger(__name__)

ALLOWED = frozenset({
    "nav.up", "nav.down", "nav.left", "nav.right", "nav.page_up", "nav.page_down", "nav.first", "nav.last", "nav.scroll_up",
    "nav.scroll_down", "nav.cancel", "browser.open", "browser.parent", "browser.back", "browser.forward", "browser.goto",
    "browser.search", "browser.refresh", "browser.hidden", "browser.sort", "browser.view", "browser.layout", "browser.places",
    "browser.filter", "browser.show_kind", "select.toggle", "select.extend_up", "select.extend_down", "select.all", "select.none",
    "select.invert", "app.help", "app.quit", "app.theme", "app.look", "app.scale_up", "app.scale_down", "pane.switch", "pick.confirm",
    "vault.toggle"})                                      # a held folder is only seen once the vault is open
_SELECTING = frozenset({"select.toggle", "select.extend_up", "select.extend_down", "select.all", "select.none", "select.invert"})

_ONE = {"": N_("a file"), "comic": N_("a comic"), "image": N_("a picture"), "audio": N_("a sound"), "video": N_("a video")}
_MANY = {"": N_("files"), "comic": N_("comics"), "image": N_("pictures"), "audio": N_("sounds"), "video": N_("videos")}


class Picker:
    def __init__(self, request: PickRequest, result: str | Path, start_dir: str):
        self.request, self.result, self.start_dir = request, Path(result), str(start_dir).rstrip("/") or "/"
        self.outcome: str | None = None            # "chosen" or "cancelled"
        self.exit_code = EXIT_CANCELLED            # closing the window without choosing is a cancellation
        self.paths: list[str] = []

    # --- texts
    def banner(self) -> str:
        r = self.request
        if r.dirs:
            what = tr("folders") if r.multiple else tr("a folder")
        else:
            labels = _MANY if r.multiple else _ONE
            what = tr_var(labels.get(r.kind, labels[""]))
        return tr("Choose {what}", what=what)

    def hint(self) -> str:
        r = self.request
        if r.dirs and r.multiple:
            return tr("Right opens · Enter ticks a folder · Start confirms · Esc goes back")
        if r.dirs:
            return tr("Right opens · Enter chooses · Left or Esc goes back")
        if r.multiple:
            return tr("Enter or Space selects · Start confirms · Esc goes back")
        return tr("Enter chooses · Esc goes back")

    def dimmed(self, entries) -> set[str]:
        """Paths shown dimmed: the files that cannot be chosen here."""
        return {e.path for e in entries if not e.is_dir and not self.request.accepts(e.kind, False)}

    # --- the rules
    def intercept(self, action: str, browser, toast: Callable[[str], None]) -> bool:
        """True when the action was dealt with here (the application then does nothing more with it)."""
        if self.outcome is not None:
            return True
        if action not in ALLOWED or (action in _SELECTING and not self.request.multiple):
            toast(tr("Not available while choosing"))
            return True
        if action == "pick.confirm":
            self._confirm(browser, toast)
            return True
        if action == "nav.cancel":
            if browser.selected or browser.filter or browser.results is not None:
                return False                                   # first clear what the user did
            if browser.path.rstrip("/") == self.start_dir or browser.path in ("/", ""):
                self.cancel()
                return True
            return False                                       # up one folder, as usual
        if action == "browser.open":
            return self._open(browser, toast)
        return False

    def _open(self, browser, toast) -> bool:
        entry = browser.current
        if self.request.dirs:                                  # folders: Right goes in, Enter chooses (Start is the home button)
            if entry is None:
                self.choose([browser.path])                    # an empty folder: this one
            elif not entry.is_dir:
                toast(tr("Not what is asked for"))
            elif self.request.multiple:
                browser.handle("select.toggle", None)
            else:
                self.choose([entry.path])
            return True
        if entry is None or entry.is_dir:
            return False                                       # enter the folder
        if not self.request.accepts(entry.kind, False):
            toast(tr("Not what is asked for"))
            return True
        if self.request.multiple:
            browser.handle("select.toggle", None)              # Enter selects, Start confirms
        else:
            self.choose([entry.path])
        return True

    def _confirm(self, browser, toast) -> None:
        r = self.request
        if r.dirs:
            entry = browser.current
            ticked = [e.path for e in browser.entries if e.path in browser.selected and e.is_dir] if r.multiple else []
            self.choose(ticked or ([entry.path] if entry is not None and entry.is_dir else [browser.path]))
            return
        picked = [e.path for e in browser.entries if e.path in browser.selected and r.accepts(e.kind, e.is_dir)]
        if not picked and browser.current is not None and r.accepts(browser.current.kind, browser.current.is_dir):
            picked = [browser.current.path]
        if picked:
            self.choose(picked if r.multiple else picked[:1])
        else:
            toast(tr("Nothing to choose here"))

    def choose(self, paths: list[str]) -> None:
        log.info("chosen: %s", paths)
        write_result(self.result, paths)
        self.paths, self.outcome, self.exit_code = list(paths), "chosen", EXIT_CHOSEN

    def cancel(self) -> None:
        self.outcome, self.exit_code = "cancelled", EXIT_CANCELLED
