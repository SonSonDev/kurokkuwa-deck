# Product specification

Reference: the Android app's `docs/SPEC.md` (sonsondev/zettai-explorer). Statuses: `done`, `next`, `planned`.

## Languages
English is complete; French is prepared (catalogs exist, untranslated) and will be selectable from Settings later. See `docs/I18N.md`.

## Principles (all screens)
- Keyboard and gamepad first, no touch. The gamepad reaches the app as keys (`gamepad-keys` service: A Enter, B Esc, X Tab, Y layer: Y+A Ctrl+C, Y+X Ctrl+V, D-pad arrows); L/R are the trackball buttons. Remapping the physical buttons stays in the launcher's « Manette… » screen; this app remaps **keys to actions**.
- Adaptive layout from the real window size: size classes (compact / medium / large) and orientation; one unit of scale derived from the real pixel density, plus a user size setting. Never 1280x720 hard-coded.
- **Swappable looks (skins)**: Silkscreen (default), Phosphor and Swiss, each with colour variants; chosen at run time, shared by all Zettai apps, extensible with a Python class or a JSON file. See `docs/SKINS.md`.
- Every screen handles loading, empty, error and content states.
- Shortcuts are not displayed everywhere: one discreet hint (`?`) opens the help listing every shortcut of the current context. Every action is also in the actions menu (Tab / X).

## K — Keymap and remapping (`done`)
- **Actions**: every user action has a stable id (`file.copy`), an English label, a context and default chords (`actions.py`). Screens receive actions, never keys.
- **Contexts**: `global` → `list` → `browser`, `menu`, `dialog`, `help`, `keymap`; `viewer` → `global`. A key is looked up in the active context then its parents; a child may shadow a parent key.
- **Chords**: modifiers `ctrl`, `alt`, `shift`, `super` + one key (`ctrl+shift+c`, `f5`, `shift+/`). Several chords per action. An override replaces the defaults of that action; empty = unbound.
- **Conflicts**: the same chord on two actions of the same context is refused unless the user chooses to take it from the other action; shadowing a parent context's key is allowed and shown as a warning.
- **Reserved chords** (used by the launcher's labwc: Ctrl+O, Alt+F4, Ctrl+Alt+Q, Ctrl+Alt+F1..F6) cannot be bound.
- **Storage**: `~/.config/zettai-explorer-pi/keymap.json` (`{"version": 1, "bindings": {action_id: [chords]}}`, only the overrides). Atomic write; a damaged file is reported and left untouched; actions unknown to this version are kept on save. The file can be edited by hand.
- **Remap screen** (`done`, Ctrl+K or the actions menu): every action grouped by context with its keys (customised ones in the accent colour). Enter then press the new key replaces the keys, `A` adds one, Delete removes, `R` restores the default, Ctrl+Shift+R restores all; a key already used in the same context is asked first (Enter takes it, Esc cancels). Esc cancels a capture, so Esc itself can only be bound by editing the JSON. The file is written after every change. *Not done yet*: search by name, import/export.
- **Recovery**: `zettai --default-keys` ignores the saved keymap for that run and never overwrites it, in case a remap made the app unusable.
- **Help overlay** (`done`, `?` or F1): the shortcuts of the current context (own actions first, then inherited), always in sync with the keymap; the footer shows the key currently bound to it.

## L — Launcher (`zettai_launcher`, `done`, replaces the single-file launcher)
- Same job as before: the home screen of the labwc session; apps start in their own process group, stay in the background (limit 2/3/4/6/8, default 4; the least recent is closed), are followed through `wlrctl`; Ctrl+O (compositor) returns home; launcher-kill and launcher-home keep working (`launcher-running.json`, `launcher-main.pid`, USR1).
- Built on the toolkit: shared skin and size (same files as every Zettai app), remappable keys (`~/.config/zettai-launcher/keymap.json`), contextual help (`?`), Appearance menu (Ctrl+T), skin-specific home layouts (matrix / menu / clock panel + big type).
- Keys (gamepad defaults in brackets): arrows move, Enter [A] opens or resumes, Tab [X] / S settings menu, R / Ctrl+C [Y] recent apps (Enter resume, Tab close, last row closes all), H hides, M moves the icon, G gamepad setup, Alt+←/→ [L/R] previous / next colours, 1–9 and 0 open the first ten apps directly (the label of the key is shown on the app).
- Hidden apps: « Hidden » entry (before « Quit ») lists apps hidden by default (`hide =` in `launcher.conf`), hidden by the user or whose command is missing (hidden automatically); Enter opens one, Tab restores it. An app that exits without ever showing a window triggers a notice: H hides it.
- Gamepad: profiles per context (launcher / all apps / one app) as before, edited in a list (each button alone and with the layer button), presets or key capture (a modifier alone counts when released without another key). The mapping follows the window in front; emulators (`raw =`) free the buttons.
- Files unchanged: `~/.config/launcher.conf`, `launcher-state.json` (appearance keys ignored but kept), `launcher-pad.json`.
- Safety: `~/.local/bin/launcher` falls back to `launcher-legacy` (the previous launcher) if the new one crashes within 5 s; `LAUNCHER_LEGACY=1` forces the old one.
- Not carried over: icon shapes and sizes (the skin decides; UI size is Ctrl+= / Ctrl+-), a fixed number of columns, the French labels (UI strings are English for now; i18n planned).

## Phase 1 — core
- **F1 Folder explorer** (`done` except the items below): list and grid views, natural sort by name/size/date/kind with a sort menu, folders first, hidden files, history, parent, cursor remembered per folder, empty and unreadable folder states, scrolling and paging. In list view Left/Right go to the parent / into the folder (D-pad), in grid view they move. Choices (view, hidden, sort) are saved in `~/.config/zettai-explorer-pi/settings.json`; the header shows the clock and battery. *Not done yet*: go to path, type shortcuts (Images, Videos, …), storage switcher (SD, USB).
- **Look** (`done`): Appearance menu (Ctrl+T) lists every skin and variant, Ctrl+Shift+T cycles the variants, interface size Ctrl+= / Ctrl+- (60 to 200 %); stored in `~/.config/zettai/appearance.json`. One unit scale from the real pixel density (read from `wlr-randr`, or `ZETTAI_PPI`) and Android-style size classes (compact < 600 units, medium < 840, expanded): compact rows show name and details on two lines, wider windows show columns.
- **F2 Selection and operations** (selection `done`: toggle with Space, Shift+arrows for a range, all, none, invert, count in the header; operations `planned`): copy, cut, paste, rename (several at once), new folder/file, properties, copy path. Copies and moves run in a worker thread with progress, never overwrite silently, verify before deleting a source.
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
