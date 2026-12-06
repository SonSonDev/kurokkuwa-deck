"""Which gamepad mapping applies on this home's console, as the window in front changes, and its publication.

Rules: the launcher itself has its profile; any other window gets its app's own profile, else its family's (a kurokkuwa app,
a terminal, anything else), whether the launcher started it or not (a browser opened by a link, a program run from a
terminal). Apps listed as `raw` in launcher.conf get the buttons themselves.
"""
from __future__ import annotations

from collections.abc import Collection, Mapping

from .desktop import AppEntry
from .pad import DEFAULT_PAD, PICKER_APP_ID, PICKER_CONTEXT, PadPublisher, PadStore, family_of
from .paths import Paths
from .running import Running
from .windows import Windows


class PadFollower:
    def __init__(self, paths: Paths, apps: Mapping[str, AppEntry], raw_apps: Collection[str], windows: Windows,
                 running: Running):
        self.paths, self.apps, self.raw_apps = paths, apps, raw_apps
        self.own = running.own_app_id
        self.windows, self.running = windows, running
        self.context: str | None = None
        self.family, self.raw = "default", False
        self.factory = False                       # the buttons screen is open: it works with the factory buttons
        self.store = PadStore(paths.pad, on_change=self.apply, family=self.family_of_app)
        self.publisher = PadPublisher(paths.pad_state, paths.vt)

    def family_of_app(self, name: str) -> str:
        app = self.apps.get(name)
        return family_of(app.wm_class, app.terminal) if app else "default"

    def apply(self) -> None:
        """Publish what the buttons do now on this console."""
        if not self.context:
            return
        profile = self.store.profile_for(self.context, self.family)
        if self.factory and self.context == "launcher":
            profile = DEFAULT_PAD["launcher"]      # whatever was just bound, the screen stays usable
        self.publisher.publish(self.context, profile, self.raw)

    def set_factory(self, on: bool) -> None:
        if on != self.factory:
            self.factory = on
            self.apply()

    def follow(self, context: str, family: str, raw: bool = False) -> None:
        if (context, family, raw) != (self.context, self.family, self.raw):
            self.context, self.family, self.raw = context, family, raw
            self.apply()

    def front(self, launcher_focused: bool) -> tuple[str, str, bool]:
        """(context, family, raw) of the window in front. The compositor has the last word: a window can take the focus
        without the launcher being told; when it names none, what the launcher knows of its own focus counts."""
        window = self.windows.front()
        if (window and window[0] == self.own) or (window is None and launcher_focused):
            return "launcher", "kurokkuwa", False
        entry = next((e for e in self.running.entries if e.visible and self.windows.is_active(self.running.match_args(e))), None)
        name = entry.name if entry else None
        app_id = entry.app if entry else (window or ("", ""))[0]
        if name is None and app_id:
            name = next((a.name for a in self.apps.values() if a.wm_class == app_id), None)
        if app_id == PICKER_APP_ID:
            return PICKER_CONTEXT, "kurokkuwa", False
        app = self.apps.get(name) if name else None
        family = family_of(app_id or (app.wm_class if app else ""), bool(app and app.terminal))
        return "app:" + name if name else family, family, bool(name and name in self.raw_apps)

    def poll(self, launcher_focused: bool) -> None:
        if self.store.reload_if_changed():                                  # saved by a home on another console
            self.apply()
        self.follow(*self.front(launcher_focused))
