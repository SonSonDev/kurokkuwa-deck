# Code audit — 2026-11-30

Scope: `kurokkuwa-deck` (core, ui, media, explorer, launcher, silentfill), `kurokkuwa-eh`, `uconsole-blackbox`, the scripts of `pi-config`.
Method: static measures with `ast` (sizes, complexity, exception handling, duplication), a read of the app shells, and the test suites.
Nothing was changed by the audit. `silent-fill` (TypeScript) could not be checked: there is no Node on the Pi.

## Numbers
| Package | Files | Lines | Files > 400 | Functions > 60 lines | Broad `except Exception` | `except …: pass/continue` |
|---|---|---|---|---|---|---|
| kurokkuwa_core | 19 | 2062 | 0 | 1 | 0 | 2 |
| kurokkuwa_ui | 27 | 3365 | 1 | 1 | 1 | 8 |
| kurokkuwa_media | 26 | 4437 | 1 | 1 | 16 | 18 |
| kurokkuwa_explorer | 38 | 7448 | 5 | 4 | 10 | 21 |
| kurokkuwa_launcher | 13 | 1614 | 1 | 0 | 0 | 8 |
| kurokkuwa_silentfill | 14 | 1538 | 1 | 0 | 1 | 2 |
| kurokkuwa_eh | 53 | 5547 | 1 | 1 | 8 | 14 |
| blackbox + view | 32 | 2306 | 0 | 0 | 1 | 8 |

Tests, all green on 2026-11-30: kurokkuwa-deck 1234 (70 modules, 138 s with `tools/runtests.py`), kurokkuwa-eh 366, blackbox 41, pi-config 31.
Modules with no test naming them: `archive_actions`, `browser_screen`, `explorer_view`, `launcher/screens`, `silentfill/prompts`, `ui/actionmenu`, `ui/charts`, `ui/homeview`, `core/common_actions`, `core/jsonstore`.

## Findings, by value

### 1. The application shell is copied five times (high)
`explorer`, `launcher`, `silentfill`, `eh` and `blackbox_view` each have their own `app.py` with the same skeleton. Measured similarity of the same-named methods:
`_apply_appearance` 100 %, `_save_appearance` 98 %, `_save_keymap` 98 %, `_look_menu` 96 %, `context` 94 %, `_set_look` 91 %, `on_chord` 86 %, `_reap_layers` 76 %, `open_window` 66 %.
About 1100 lines are involved. Four more apps are planned (Comics, Gallery, Player, Videos): without a shared shell each would copy it again.
Proposal: an `AppShell` in `kurokkuwa_ui` (appearance, look menu, keymap saving, layer stack, toast, chord → action routing, window opening, the common `app.*` actions). Apps keep only their own actions and screens. Extract by moving one method family per commit, behaviour identical, tests green after each.

### 2. The layer contract is implicit (high)
Layers are duck-typed: 18 `getattr(layer, "closed" | "after_close" | "own_menu" | …)` sites, `wants_raw_keys`, `raw_chord`, `live` read the same way.
Proposal: a `Layer` base (or Protocol) with documented defaults, and a `LayerStack` (push, pop, reap closed layers, dispatch an action, call `after_close`) used by the shell. Removes the `getattr` and the three copies of the reaping code.

### 3. `run_action` is a chain of `if/elif` (medium)
Cyclomatic complexity: explorer 37, eh 24 and 31, silentfill 24, launcher 23, blackbox view 21. Every new action edits a long function.
Proposal: a table `action id → method` per app (the `app.*` ones live in the shell), plus a test that every registered action has a handler or is explicitly layer-owned. Fits with finding 1.

### 4. Oversized files and classes (medium)
Over the 400-line rule: `eh/ui/app.py` 997 lines and 78 methods, `explorer/app.py` 709 / 57, `silentfill/app.py` 656 / 48, `ui/skin.py` 579 (45 methods), `launcher/app.py` 576, `explorer/operations.py` 560, `browser.py` 456, `archives.py` 455, `fileops.py` 427, `media/image_viewer.py` 407.
Findings 1 to 3 shrink the four `app.py` files by themselves; do them first, then split what remains. `eh/ui/app.py` is the most urgent.
Longest functions: `find_duplicates` (75 lines, cc 34), `gallery_layer.draw` (72, cc 32), `trackball.feed` (68, cc 30), `parse_detail_page` (63, cc 40), `BrowserState.handle` (59, cc 34), `explain_end` (52, cc 33).

### 5. No logging anywhere (high for the reliability work)
No module imports `logging`; 2 `print(..., file=sys.stderr)` are all there is. 81 handlers swallow an error (`except OSError: pass`, `continue`) and 37 are broad `except Exception`. Several are right (best effort on a cache, a probe that must not stop the app) but none leaves a trace, which is why the launcher exits could not be diagnosed after the fact.
Proposal: one `kurokkuwa_core.log` (stdlib `logging` to `~/.cache/kurokkuwa/<app>.log`, rotated, level in a setting), a `best_effort(...)` helper that logs at debug, and a sweep of the swallowing handlers: log or narrow each one. CLAUDE.md already says « no `except: pass` ».

### 6. Duplicated infrastructure (medium)
- `Worker` exists in `kurokkuwa_silentfill/worker.py` and `kurokkuwa_eh/ui/worker.py` (46 and 49 lines, about 70 % the same), plus `ThumbWorker` and the scanner threads. One `kurokkuwa_core.worker`.
- Atomic file writes: `kurokkuwa_core.jsonstore.write_json` exists, yet `eh` re-implements `mkstemp + fdopen + replace` six times (`covercache`, `searches`, `progress`, `downloads`, `pagecache`, `favtags`, `cookies`) as do `reading.py` and `pick.py`. One `write_atomic(path, data, mode)`.
- A few plain `write_text` on state (`launcher/app.py` pad mode and pid, `pad.py`, trash info) that a crash could truncate; low risk, same helper.

### 7. Dead and stray code (low, quick)
- 30 unused imports (e.g. `N_`, `tr_var`, `LoginFailed`, `eh_settings` in `eh/ui/app.py`; `PartName` twice, `Path`, `os`, `TILES`, `SPANS`, `field` in blackbox).
- `launcher-legacy` (1179 lines of Bash/Python in `pi-config/bin`) is only the crash fallback of `launcher`; remove once the new launcher is validated on the device.
- `statusbar.bak` and `statusbar.bak2` in `~/.local/bin`, `statusbar.bak` in `pi-config/bin`.
- No linter is installed (`ruff`, `pyflakes`, `shellcheck` all missing).
Proposal: a `tools/check_quality.py` run by the test suite (unused imports, files and functions above a ratchet threshold, `except …: pass` count that may only go down), no new dependency.

### 8. Test gaps (medium)
The ten modules above have no test naming them; `jsonstore` (the atomic writer everything relies on) is the one that matters. The launcher shell scripts, `launcher-session`, `launcher-ui` and the `gamepad-keys` service (runs as root, 203 lines) have little or no automatic test. The skin contract tests dominate the run time (`test_preview_pane` 50 s, `test_video_editor` 50 s).

### 9. Kept as is
- Layering (core ← ui ← media ← apps) is enforced by `tests/test_architecture.py` and holds; pure modules have no Pygame import.
- Atomic JSON, migrations of the SQLite library and index, extraction protections of archives, worker threads for I/O: sound.
- `eh` takes the toolkit from `kurokkuwa-deck` through `PYTHONPATH` (`run.sh`): acceptable until `kurokkuwa_core` and `kurokkuwa_ui` get their own repository, which findings 1 and 2 make more worthwhile (a stable public surface to version).

### 10. Toolbox or app? (measured 2026-11-30)
Rule in `ARCHITECTURE.md` (« Position »): one consumer means it lives in that app. Modules of `kurokkuwa_core`, `kurokkuwa_ui`, `kurokkuwa_media` imported from outside their own package by exactly one app:
- blackbox-view only: `kurokkuwa_core/chartmath.py`, and `kurokkuwa_ui/charts.py` (imported by nobody else; the roadmap plans launcher widgets on it) → move to `blackbox-view`, or keep if the launcher widgets are really coming.
- launcher only: `kurokkuwa_ui/homeview.py`, `kurokkuwa_ui/icons.py` → candidates for `kurokkuwa_launcher` (the skins' home hooks stay in the toolbox: skins draw).
- explorer only: `kurokkuwa_core/textbuffer.py` (the small-file editor) → candidate, unless Silent Fill or a notes app is to edit text.
- explorer only but kept on purpose: the `kurokkuwa_media` modules (`comics`, `image_viewer`, `gallery_layer`, `thumbs`, `folders`, `pick`, `progress`, `player_layer`…) since Comics, Gallery, Player and Videos will share them.
Nothing in deck is specific to `kurokkuwa-eh` or blackbox (`flags` serves list rows in any skin). No code moved yet.

## Suggested order
1. Quick wins — **done 2026-11-30**: 32 unused imports removed (kurokkuwa-deck, kurokkuwa-eh, blackbox), stray `.bak` files deleted, `tests/test_jsonstore.py`, `tests/test_quality.py` (ratchet: no unused import, no new file over 400 lines, swallowed handlers at most 59, broad `except` at most 28; lower the numbers as they are fixed), `App.shutdown()` so tests stop every thread (a flaky « Directory not empty » in the gallery tests).
2. `kurokkuwa_core.log` and the sweep of the swallowing handlers — **done 2026-11-30**: 57 handlers in kurokkuwa-deck and 14 in kurokkuwa-eh now log what they survive, the five apps call `setup()`, the ratchet is at 2 silent handlers (`queue.Full` flow control). The 28 broad `except Exception` of kurokkuwa-deck were sorted on 2026-11-30: 8 clean up and re-raise (fine), 2 narrowed (`flush` of the progress store, `_reap` of the player), the others sit on a boundary (a worker thread, a file decoder, a driver) and now each says why (`# noqa: BLE001 - reason`) and logs; `tests/test_quality.py` accepts no other. `kurokkuwa-eh` had only 2 left to sort (done the same day, with the same rule in its architecture test).
3. `kurokkuwa_core.worker` and `write_atomic` — **done 2026-11-30**: one `Worker` (silentfill and eh use it, two copies deleted), one `write_atomic` (jsonstore, `save_text`, pick result; eh has one local copy replacing seven). The launcher's plain `write_text` of pad mode and pid and the trash info file remain.
4. `LayerStack` — **done 2026-11-30** in the five apps (launcher, Silent Fill, explorer, eh, blackbox-view; the four copies of `_reap_layers` and the 18 `getattr` sites are gone) — then `AppShell` (**steps 1 to 3 done 2026-11-30**: look, interface size, notice line, saved shortcuts, event routing, the common `app.*` actions, window opening; the main loops stay in each app on purpose: they differ too much), one app at a time (launcher first: smallest), tests green after each. This is also the toolbox's front door (see « Position » in `ARCHITECTURE.md`): then declare the shared surface (**done 2026-11-30**: `shared.py` in `kurokkuwa_core`, `kurokkuwa_ui`, `kurokkuwa_media`, a frozen-list test, and architecture tests in eh and blackbox-view), then a tested minimal example app (**done 2026-11-30**: `examples/hello`, `docs/NEW-APP.md`), ~~make deck installable~~ (**decided against 2026-11-30**: every launch script already reads one variable, `KUROKKUWA_SRC`, with the same default; an install would add machine state outside git to recreate on each restore; instead `kurokkuwa-eh/run.sh` now says clearly when the toolkit is missing, as `blackbox-view` already did), and add a tested minimal example app.
5. Action tables instead of `if/elif`, then split `eh/ui/app.py` and the explorer's.
6. Only then the new apps (Comics C1…): they start from the shell.
