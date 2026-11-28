# Settings

Every user-adjustable option is **declared once** in the registry and the settings screen (Ctrl+, or Actions → Settings…)
is generated from it. This is how uncertain UX choices are handled: when the right answer cannot be judged without the
device (a trackball's feel, a speed, a layout), the viable options are implemented as settings with a sensible default
instead of being guessed. Organisation and readability are enforced by tests.

## Where things are
| What | Where |
|---|---|
| The declarations (groups, settings, options, defaults) | `src/zettai_core/settings_defs.py` |
| The vocabulary and the validation of declarations | `src/zettai_core/settings_schema.py` |
| The values (one JSON file, only non-defaults) | `src/zettai_core/settings_store.py`, file `~/.config/zettai/settings.json` |
| The screen | `src/zettai_ui/settings_layer.py` |

Values shared by every Zettai app (like the trackball) live here. App-specific state (the explorer's view and sort, the
launcher's order) stays in the app's own files for now; moving the useful ones into the registry is a planned step.

## Declaring a setting
```python
REGISTRY.add(S("trackball.vertical", "choice", N_("Rolling up and down"),
               N_("What vertical rolling does in a list or grid."), "focus", (
                   C("focus", N_("Move the focus"), N_("Like the arrow keys: one step moves the selection one item.")),
                   C("scroll", N_("Scroll the view"), N_("Like a mouse wheel: the view scrolls, the selection follows.")),
                   ...)))
```
Kinds: `choice`, `toggle`, `number` (minimum, maximum, step, unit), `action` (a row that opens something: the app handles its id,
listed in `HANDLED_SETTING_ACTIONS`). Declaring validates at import time; a bad declaration fails at once.

## Conventions (checked by `tests/test_settings.py`)
- **Group**: a label and an intro sentence. A group lists its **basic** settings first, its `advanced=True` ones in an "Advanced" section after.
- **Label** ≤ 30 characters; **help** = ONE sentence ≤ 120 characters saying *what it does and when to change it*.
- **Options are named** (≤ 24 characters) and **each explains itself** in a hint (≤ 70). Prefer named levels (Low, Medium, High) to raw numbers.
- A raw **number** is advanced, has a unit and at most 40 steps.
- Every text goes through `N_()` (translation); every setting must be **wired** to behaviour (no dead options), and every
  `action` row must be handled.
- Choose the default you would pick blind, and make every other viable option reachable.

## The screen
Groups, then the settings of a group. The value is on the right (accent colour when it differs from the default). Under the
list two lines always explain the selected row: what it does, then what the current option means (or the range, and the
default when changed). Left/Right change a value, Enter cycles it or opens a sub-screen, R restores one setting,
Ctrl+Shift+R the whole group. All of it is remappable like any other action.

## Current groups
- **Explorer**: layout (automatic / single / list and preview / three columns / two lists), pane widths (balanced / wide list / wide preview), preview pictures (on/off); advanced: preview delay (ms), largest picture previewed (MB).
- **Files** (explorer): ask before the trash (always / only for several items / never), when a name is taken (ask / keep both / skip), show the progress (always / only when it takes time / never), check moves between disks (size / full comparison).
- **Trackball** (shared by all apps): see `SPEC.md`, section « Trackball ».
