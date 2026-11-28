"""Actions of the launcher, on top of the common ones. Gamepad defaults: A Enter, X Tab, Y Ctrl+C, L/R Alt+←/→."""
from zettai_core.actions import Action, Context, action as _a
from zettai_core.common_actions import COMMON_ACTIONS, COMMON_CONTEXTS

CONTEXTS: dict[str, Context] = {
    **COMMON_CONTEXTS,
    "home": Context("list", "Home"),
    "recents": Context("list", "Recent apps"),
    "hidden": Context("list", "Hidden apps"),
    "pad": Context("list", "Gamepad"),
}

# Tab (button X) means "actions menu" on the home screen but "close" / "restore" in the lists below it: the two
# list contexts shadow app.menu on purpose (see tests).
INTENDED_SHADOWS = {("recents.close", "app.menu"), ("hidden.restore", "app.menu")}

LAUNCHER_ACTIONS: tuple[Action, ...] = (
    _a("home.launch", "Open the app", "home", "enter"),
    _a("home.recents", "Recent apps", "home", "r", "ctrl+c"),
    _a("home.hide", "Hide the app", "home", "h"),
    _a("home.move", "Move the icon", "home", "m"),
    _a("home.pad", "Gamepad setup", "home", "g"),
    _a("home.settings", "Settings", "home", "s"),
    _a("home.theme_prev", "Previous colours", "home", "alt+left"),
    _a("home.theme_next", "Next colours", "home", "alt+right"),
    *(_a(f"home.quick_{i}", f"Open app {i}", "home", str(i % 10)) for i in range(1, 11)),
    _a("recents.resume", "Resume", "recents", "enter"),
    _a("recents.close", "Close the app", "recents", "tab"),
    _a("recents.back", "Back", "recents", "r", "ctrl+c"),
    _a("hidden.open", "Open the app", "hidden", "enter"),
    _a("hidden.restore", "Restore to the grid", "hidden", "tab"),
    _a("pad.edit", "Change", "pad", "enter"),
    _a("pad.clear", "Clear", "pad", "delete", "backspace"),
)

ACTIONS: tuple[Action, ...] = COMMON_ACTIONS + LAUNCHER_ACTIONS
