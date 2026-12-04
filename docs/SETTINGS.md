# Settings

Every user-adjustable option is **declared once** in the registry and the settings screen (Ctrl+, or Actions → Settings…)
is generated from it. This is how uncertain UX choices are handled: when the right answer cannot be judged without the
device (a trackball's feel, a speed, a layout), the viable options are implemented as settings with a sensible default
instead of being guessed. Organisation and readability are enforced by tests.

## Where things are
| What | Where |
|---|---|
| The declarations (groups, settings, options, defaults) | `src/kurokkuwa_core/settings_defs.py` (the comic reader and comic editing: `settings_defs_comics.py`) |
| The vocabulary and the validation of declarations | `src/kurokkuwa_core/settings_schema.py` |
| The values (one JSON file, only non-defaults) | `src/kurokkuwa_core/settings_store.py`, file `~/.config/kurokkuwa/settings.json` |
| The screen | `src/kurokkuwa_ui/settings_layer.py` |

Values shared by every Kurokkuwa app (like the trackball) live here. App-specific state (the explorer's view and sort, the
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

## How the settings are organised
Three levels, named after what the owner is doing or configuring, never after the code that reads them:
**category → group → section**. The screen lists the groups under their category's heading; inside a group, sections have
headings too. There is no catch-all group (an earlier "Viewer" group mixed pictures, comics, text, sound and video; it is gone).

| Category | Groups today |
|---|---|
| General | Interface (sections: Everywhere, Turned view); Vault (shown with no code yet or while open) |
| Controls | Trackball |
| Files | Explorer, File operations, Organisation |
| Media | Pictures, Gallery, Comics, Comics library, Playback, Text, Video editor |
| Apps | Launcher, Silent Fill (and any app that declares its own groups) |

Run `python3 tools/settings_overview.py` for the exact current list (groups, sections, settings), so this table never has to
be the only place that knows.

### Where does a new setting go?
1. Ask *which thing would the owner say they are configuring?* and use the group of that thing (Comics, Playback…). If the
   thing is a medium or an app and has no group yet, create one in the matching category. Never use a catch-all.
2. A setting that two groups need is declared **once in each** (like `pictures.preload` and `comics.preload`), so that
   whoever tunes one finds it there; share a single setting only when the two must always stay equal.
3. Related settings sit together in one **section**, named for what they share (Display, Sorting, Opening, Preview…). Order
   inside a section: master switch first, then what is changed most often.
4. Settings that depend on each other share a section, and a help text never says "above" or "below": it names the setting.
5. Labels do not repeat the group's name ("Page layout" in Comics, not "Comic page layout").
6. Moving or renaming a setting is allowed, never silent: declare `REGISTRY.rename("old.key", "new.key")` and the store
   carries the stored value over (and writes the new key at once). A setting split in two is `rename(old, new_a, new_b)`.
7. Another repository's app declares its groups in the same registry, with a category (`Group(..., category="apps")`), and
   calls `REGISTRY.problems()` in its tests.

## Conventions (checked by `tests/test_settings.py`)
- **Group**: a label, an intro sentence and a category. A group lists its **basic** settings first, then its `advanced=True`
  ones in "Advanced" (or "Advanced · <section>") headings. Two groups never share a label.
- **Size**: more than 6 settings → divided into sections, and then **every** setting of the group has one; a section holds at
  least 2 settings and a division has at least 2 sections; more than 14 settings → split the group; at most 7 groups per category.
- **Label** ≤ 30 characters; **help** = ONE sentence ≤ 120 characters saying *what it does and when to change it*; **section** ≤ 24.
- **Options are named** (≤ 24 characters) and **each explains itself** in a hint (≤ 70). Prefer named levels (Low, Medium, High) to raw numbers.
- A raw **number** is advanced, has a unit and at most 40 steps.
- Every text goes through `N_()` (translation); every setting must be **wired** to behaviour (no dead options), and every
  `action` row must be handled.
- Every rename has its target declared and its old key gone (`REGISTRY.problems()` is empty).
- Choose the default you would pick blind, and make every other viable option reachable.

## The screen
First the groups under their category's heading, then the settings of a group under their section headings. The value is on
the right (accent colour when it differs from the default). Under the list two lines always explain the selected row: what it
does, then what the current option means (or the range, and the default when changed); on a group, what the group is for.
Left/Right change a value, Enter cycles it or opens a sub-screen, R restores one setting, Ctrl+Shift+R the whole group.
Moving onto the first setting of a section brings its heading into view. All of it is remappable like any other action.

## Current groups
See the table above and `tools/settings_overview.py`. Values shared by every Kurokkuwa app live in
`~/.config/kurokkuwa/settings.json`; the trackball is described in `SPEC.md`, section « Trackball ».
