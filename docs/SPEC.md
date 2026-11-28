# Product specification

Reference: the Android app's `docs/SPEC.md` (sonsondev/zettai-explorer). Statuses: `done`, `next`, `planned`.

## Principles (all screens)
- Keyboard and gamepad first, no touch. The gamepad reaches the app as keys (`gamepad-keys` service: A Enter, B Esc, X Tab, Y layer: Y+A Ctrl+C, Y+X Ctrl+V, D-pad arrows); L/R are the trackball buttons. Remapping the physical buttons stays in the launcher's « Manette… » screen; this app remaps **keys to actions**.
- Adaptive layout from the real window size: size classes (compact / medium / large) and orientation; one unit of scale derived from the real pixel density, plus a user size setting. Never 1280x720 hard-coded.
- Fully themable: colours, shapes, density and type sizes are tokens (several themes, light and dark).
- Every screen handles loading, empty, error and content states.
- Shortcuts are not displayed everywhere: one discreet hint (`?`) opens the help listing every shortcut of the current context. Every action is also in the actions menu (Tab / X).

## K — Keymap and remapping (`done` for the engine, `next` for the screens)
- **Actions**: every user action has a stable id (`file.copy`), an English label, a context and default chords (`actions.py`). Screens receive actions, never keys.
- **Contexts**: `global` → `list` → `browser`, `menu`, `dialog`, `help`, `keymap`; `viewer` → `global`. A key is looked up in the active context then its parents; a child may shadow a parent key.
- **Chords**: modifiers `ctrl`, `alt`, `shift`, `super` + one key (`ctrl+shift+c`, `f5`, `shift+/`). Several chords per action. An override replaces the defaults of that action; empty = unbound.
- **Conflicts**: the same chord on two actions of the same context is refused unless the user chooses to take it from the other action; shadowing a parent context's key is allowed and shown as a warning.
- **Reserved chords** (used by the launcher's labwc: Ctrl+O, Alt+F4, Ctrl+Alt+Q, Ctrl+Alt+F1..F6) cannot be bound.
- **Storage**: `~/.config/zettai-explorer-pi/keymap.json` (`{"version": 1, "bindings": {action_id: [chords]}}`, only the overrides). Atomic write; a damaged file is reported and left untouched; actions unknown to this version are kept on save. The file can be edited by hand.
- **Remap screen** (`planned`, `next`): all actions grouped by context with their keys; Enter then press the new chord (conflict asked first), Delete removes, R restores the default, Ctrl+Shift+R restores all; search by name; import/export of the file.
- **Help overlay** (`planned`, `next`): `?` or F1, the shortcuts of the current context (own actions first, then inherited), always in sync with the keymap.

## Phase 1 — core
- **F1 Folder explorer** (engine `done`: listing, natural sort by name/size/date/kind, folders first, hidden files, errors as values; screen `next`): list and grid, sort menu, history, go to path, type shortcuts (Images, Videos, Audio, PDF, …), storage switcher (SD, USB).
- **F2 Selection and operations** (`planned`): select / range / all / invert; copy, cut, paste, rename (several at once), new folder/file, properties, copy path. Copies and moves run in a worker thread with progress, never overwrite silently, verify before deleting a source.
- **F3 Trash** (`planned`): delete asks first and moves to the freedesktop trash (`~/.local/share/Trash`); a Trash screen restores or empties.
- **F4 Image viewer** (`planned`): fit/zoom/pan, next/previous in the folder, rotate, details; GIF. Videos and PDFs open with VLC and Evince at first; PDF pages and video frames in-app later.
- **F6a Search** (`planned`): by name, then `#tag` once tags exist.
- **Open with** (`planned`): default application by type, or choose one.

## Later phases
- **Phase 2 — organisation**: favourites, tags, sort rules, excluded folders, duplicates, export/import of the data (JSON).
- **Phase 3 — gallery**: photos and videos by date, folder or collection; thumbnail cache on disk.
- **Phase 4 — archives**: browse, extract, zip (`zip`, `7z`, `tar.*`).
- **Phase 5 — editing**: image (crop, rotate, resize, light/colour, filters, hide a zone, remove location), video trim.
- Text viewer/editor, Markdown viewer, storage clean-up, picture batch: ported from the Android spec when needed.
