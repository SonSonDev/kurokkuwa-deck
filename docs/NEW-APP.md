# Writing a new app on the toolbox

The reference is `examples/hello/` (about 110 lines, tested by `tests/test_example_app.py`). Copy the folder, rename the package,
and replace what the counter does. Run it with `PYTHONPATH=src:examples python3 -m hello`.

## What the toolbox gives, what the app writes
| The toolbox (`AppShell` and friends) | The app |
|---|---|
| window (`open_window`), skins and variants, interface size | its **actions** (`ACTIONS`, `CONTEXTS`: ids, labels, default keys) |
| key, wheel, text and resize events → actions (`handle_event`) | **what an action does** (`run_action`, after `run_shell_action`) |
| quit, help, actions menu, appearance, settings, shortcut editor (`run_shell_action`) | its **screen** (`draw`: view models painted by the skin) |
| modal layers (`LayerStack`, `MenuLayer`, dialogs), the notice line (`toast`) | what its menu button opens (`_toggle_actions_menu`) |
| slow work off the UI thread (`Worker`), atomic files (`write_atomic`), the log (`setup_log`) | its own data and rules, in pure modules without Pygame |

## Rules
- Import the toolbox only from `kurokkuwa_core.shared`, `kurokkuwa_ui.shared`, `kurokkuwa_media.shared`. A test in your repository should say so (see `kurokkuwa-eh/tests/test_architecture.py`). If you need something that is not shared, ask whether two apps need it: then it is added to the list on purpose (`tests/test_shared.py`).
- kurokkuwa-deck never imports your app: the dependency goes one way.
- The app does not draw: it builds view models and the skin paints them. No key is read in a screen: actions come from the keymap, so everything is remappable and works with the gamepad.
- Every text goes through `tr()`; slow calls go through a `Worker`; an error you survive is logged (`get_logger(__name__)`), never swallowed.
- Start the app with `setup_log("name")` then `open_window(caption, wm_class, size)`; the `wm_class` is the name the launcher follows the app by.

## Checklist
1. Copy `examples/hello`, rename, change `APP_NAME`.
2. Declare the actions and contexts; write `run_action` and `draw`.
3. Tests with temporary folders, a headless draw at the four window sizes (see the example's tests).
4. Add a `.desktop` entry so the launcher lists it.
