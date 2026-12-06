# CLAUDE.md — Kurokkuwa Deck (Python, Pygame)

## Context
- Developer: experienced web front-end (Vue, TypeScript). Talk to them in **French**. Code, identifiers, comments, docs and commit messages in **English**.
- Target: the ClockworkPi uConsole (Raspberry Pi CM4, Debian 12, Python 3.11), run from the launcher (labwc, Wayland). Personal tool, solo.
- The repository holds the shared toolkit and every app of the family (explorer, launcher, more to come). The explorer is the companion of the Android app `sonsondev/zettai-explorer` (same product ideas, same docs method). Its features are the reference; this project adapts them to a 5-inch screen with no touch.

## Device rules (always apply; details in `~/docs/ETAT-INTERFACES.md`)
- Screen 1280x720 landscape (110x62 mm, ~295 ppi), but **never hard-code it**: the layout follows the real window size (size classes, landscape and portrait, external HDMI).
- Everything reachable by keyboard and by the gamepad (A = Enter, B = Esc, Select = home (long: close the app), Start = validate a multiple choice (Ctrl+Enter), help and settings are for Y (the owner sets them), L = A and R = B; X and Y free; D-pad = arrows; the actions menu is the keyboard's Tab, an exception the owner chose). The mouse/trackball is optional.
- **No mouse pointer**: a window that is never clicked on calls `kurokkuwa_ui.display.hide_pointer()` when it opens (every Kurokkuwa app does; a future screen that really points at things, such as a map or a drawing tool, would show it again for that screen only).
- **Every action is remappable.** No key is read directly in a screen: screens receive *actions* from the `Keymap`. New action = registered in `actions.py` with its default keys, a label and a context.
- Shortcuts are not displayed everywhere: one discreet hint opens the contextual help listing all shortcuts of the current context. An action is always also reachable from the actions menu (Tab / X).
- **Looks are swappable**: screens never draw. They build view models (`kurokkuwa_ui/views.py`) and the current *skin* draws them (`docs/SKINS.md`). Every new component gets a hook on `Skin` (with a default) and is covered by the contract tests; every new skin is just a class that the contract tests check automatically.

## Stack
- Python 3.11, Pygame 2.1 (Debian `python3-pygame`), Pillow (Debian `python3-pil`), standard library otherwise.
- Tests: `unittest` (standard library; pytest is not installed). Bundled fonts (SIL OFL, `src/kurokkuwa_ui/fonts/`): IBM Plex Mono and Sans, Space Grotesk, Space Mono. **Library policy**: anything not listed needs approval; check the latest stable version, maintenance and licence first; log it in `docs/DECISIONS.md`.

## Documentation (kept in sync in the same change, without being asked)
- `docs/ROADMAP.md` milestones and order (update its status at the end of each milestone) · `docs/BRIEF.md` goal · `docs/SPEC.md` behaviour and status · `docs/ARCHITECTURE.md` structure · `docs/DECISIONS.md` every technical or product choice, newest first.
- End each task by saying which docs were updated. If doc and code disagree, say so.

## Architecture rules
- Three packages under `src/`, dependencies only downward (enforced by `tests/test_architecture.py`): `kurokkuwa_core` (pure: actions, keymap, appearance, formatting; no Pygame) ← `kurokkuwa_ui` (Pygame toolkit: metrics, fonts, skins, layers, item and home views) ← the apps: `kurokkuwa_files` and `kurokkuwa_launcher` (more will sit beside them). Split files around ~400 lines. Pure logic (keymap, listing, browser state, file operations) has **no Pygame import** and is unit-tested.
- Apps only talk to the toolkit through view models and layers; no `pygame.draw` or font loading in an app.
- UI: one state object per screen (pure), a thin adapter that turns it into view models, drawing done by the skin.
- The file system is the truth for files. `FileOperations` is the only code that mutates files; errors are modelled (result types), never swallowed.
- File mutations: copy → verify → delete source across volumes; delete goes to the trash (freedesktop spec) first; never overwrite silently.
- Never block the UI loop with file I/O: thumbnails, listings of big folders and copies run in worker threads.
- No global mutable state; no `except: pass`: a survived error goes through `kurokkuwa_core.log` (`log = get(__name__)`; apps call `setup("name")` in `main()`), see `docs/ARCHITECTURE.md`.

## Options over guesses (see `docs/SETTINGS.md`)
- When a UX choice is uncertain (I cannot try it on the device) or several options are viable, implement the options as **settings** instead of guessing: a sensible default, every option named, each setting declared once in the registry (`kurokkuwa_core/settings_schema.py`: group, short label, one-sentence help, basic or advanced). The settings screen is generated from it, so organisation and readability are enforced by tests. No setting that is not wired to behaviour. Say in the answer which choices are settings and where to change them.

## Translation (see `docs/I18N.md`)
- Every user-visible string goes through `tr()`/`trn()`/`N_()` with a **literal** English text and `{placeholders}` (no f-strings, no concatenation); data (file names, paths, app names) is never translated. After adding or changing a string run `python3 tools/i18n.py update`; the tests fail when catalogs and code drift apart.

## Quality gates
- `PYTHONPATH=src python3 -m unittest discover -s tests` green before saying a task is done (say what was run); `python3 tools/runtests.py` runs the same tests in parallel, about twice as fast, and takes module names as filters while iterating. New logic ships with tests; bug fixes start with a failing test.
- Tests use temporary directories, **never real user folders**.
- Anything visual is checked headless: `python3 tools/shots.py OUTDIR [skin…]` renders every skin and variant at 1280x720, 720x1280, 800x480 and 1920x1080 (list, selection, help, menus, shortcut editor, grid); look at the images, then add a contract test for what went wrong.

## Working agreement
- Ask when it is the developer's call (product behaviour, scope, new dependency); otherwise decide and say so. Give a recommendation, not a survey.
- Small reviewable steps; one logical change per commit, imperative English message. Commit when the step is done and checked; never add a remote or push without being asked; no attribution lines in commits.
- Prefer deleting code to commenting it out. Comments explain *why*.
