# Decisions (newest first)

## 2026-12-06 — A key of the model's own in the type-ahead list
- `TypeAheadLayer` asks an optional `model.chord(chord, index, text)` before its own keys (True = taken, rows read again). EH uses it for Ctrl+D in the search screen: star or unstar the tag under the cursor; in the Favourites view that removes it from the list. Back: remove the hook and the model method.

## 2026-12-06 — Reading preferences of the turned view
- Choice (approved by the owner): three settings, `general.turn_layout`, `general.turn_fit`, `general.turn_direction`, each defaulting to *As upright*; registered in `settings_defs_comics.py` (the interface file is at its size limit). Turned layouts are one page or the vertical strip; `L` cycles between them and `D` flips the direction for this reading, never remembered. Before, the turned view forced one page.
- Back: remove the three settings, restore the forced `single` in `_toggle_turn`.

## 2026-12-06 — The ball in the readers: one roll, one page; strips follow the ball
- Problem (measured with a simulated roll at 125 Hz): in page by page reading every step turned a page (120 counts = 3 pages, 600 = 22); a strip jumped 20 % of the window per step; the horizontal strip ignored the ball (horizontal rolling is off by default).
- Choice (the owner approved each point): a layer with `ball_motion(dx, dy, t)` takes the movements itself (`TrackballInput.sink`, set by `AppShell`), through `TrackballEngine.motion` (dead zone, boost, direction, lock and typing guard still apply). `PageGesture` (pure) turns one page per roll, then waits for the ball to rest; strips scroll `counts × share of the window` with a 0.1 s easing; a zoomed page follows the ball and only what cannot move it (the edge) feeds the page gesture. New settings `trackball.scroll_speed` and `trackball.page_distance` (section Reading); the rest period is fixed at 250 ms (the group is at its limit of 14 settings). The picture viewer shares the code (`kurokkuwa_media/ball_reading.py`). Lists and grids keep steps.
- Back: remove `sink`, `ball_motion` and the two settings; the steps path is untouched.

## 2026-12-06 — The same gesture, the same key, in every app; Start validates, Select leaves
- Choice (the owner answered each question): Space ticks an item everywhere (Comics: `S` no longer selects; `Shift+Enter` reads at once, Enter opens the sheet); `S` sorts everywhere (Comics: was `O`); a new action `ui.validate` (Ctrl+Enter, Pause) finishes a multiple choice from any row (`MenuLayer.validate`, `TypeAheadModel.validate`, Comics `tags.show`, the EH lists); on the pad, kurokkuwa apps: Select leaves for the home (long: closes the app), Start sends Ctrl+Enter, the help and settings buttons are left to the owner (Y). `tests/test_key_conventions.py` fails when a gesture's actions carry other keys. Pad profiles version 7; a saved version 6 file follows the new roles where the button still had its old default (`pad_migrate.move_roles`), what the owner set stays; `padcheck` follows.
- Back: restore the old keys in `comics/actions.py`, `DEFAULT_PAD["kurokkuwa"]` and `MOVED`; the `.v6.bak` file of the pad keeps the old profiles.

## 2026-12-06 — The key that opens a line to type in does not type itself
- Problem: SDL sends the key (`KEYDOWN`), then its character (`TEXTINPUT`). A key that opens a text layer (EH: `B` favourites, `/` search) had the layer already on top when the character arrived, so the field started with `b` or `/`.
- Choice, in `AppShell` for every app: when a key press makes a text layer appear (none was taking text before), the character of that key is dropped once (`_own_text`); every other character, including the same letter typed later, goes through. Keys that are chords (Ctrl+F) have no character and are not affected.
- Back: remove `_own_text` in `shell.py`.

## 2026-12-06 — Look for new comics on return, and merge look-alike tags (T6)
- Choice: `Shell.on_focus_gained` (a no-op hook, called on `WINDOWFOCUSGAINED`) lets an app look at what changed while another program was in front; Comics rescans then, unless a scan is running or `comics_library.rescan_on_focus` is off. `tagging.look_alikes` groups the tags that differ only by case, underscore or dash and keeps the most used (the dashed spelling on a tie); `Alt+D` in the Tags view lists what would be merged, asks (Cancel is the default) and merges through the usual rename, which copies the library first.
- Why: a comic made by another app was visible only after F5; the library held `artist:mizuryu-kei` and `artist:mizuryu_kei` side by side.
- Back: remove the hook call and the action; the setting can go.

## 2026-12-06 — Counts that narrow, and « all » or « any » of the chosen tags (T3b)
- Choice: with a choice made, every other row shows `count → remaining` (the comics that carry it, and how many of the found ones would remain), faded when it would find none (`MenuRow.dim`, drawn by the default look). One pass over the comics gives every count; the rows are made once per state (`TagBrowser.rows` caches by data version, choice, mode and chip). The setting `comics_library.tag_match` (default « all ») decides whether a comic must carry every chosen tag or any of them; tags left out always apply. In « any » the counts do not narrow (a tag widens), so only the plain count is shown.
- Why: combinations that find nothing were discovered only by opening them; the mode was a guess, so it is a setting (options over guesses).
- Back: drop `_narrowing` and the `dim` flag; the setting can stay.

## 2026-12-06 — The Tags view chooses several tags and shows what they find without leaving it (T3a)
- Choice: the two levels (namespaces, then tags) become one list under the strip of chips. A row is chosen with `A` (plus), left out with `X` (minus); « All of {namespace} » (`artist:*`) and « No {namespace} » (`-artist:*`) are chosen like tags. The first row « Show N comics » opens the comics found *inside the Tags view* (`browser.results`), the crumbs name the choice, and Esc returns to the choice, kept (it lives with the app, not on disk). The pure parts are `tagselect.TagSelection` (what is wanted, excluded, how they combine; `holds` is also what the catalogue's filter uses) and `tagbrowser.TagBrowser`. The Library view and its `G` filter are no longer touched by the Tags view: opening a tag used to switch to Library with a filter.
- Why: one search needed three views and lost its place on Esc; several tags needed typing in `G`. Rename, merge, delete and colour still act on the row under the cursor: a tag row (its own namespace), « All of » (the namespace). Left and Right turn the strip instead of doing nothing.
- Back: restore `tagbrowser.py` and the Tags branches of `screen.py`, `state.py`, `shelf_actions.py` from the previous commit.

## 2026-12-06 — `TypeAheadLayer`: a line to type, chips and the rows that fit (T2)
- Choice: a toolkit layer made of a text field, an optional strip of chips and a list that follows the typing. It only handles keys (Up/Down move, Left/Right change the chip, Tab completes, Enter picks, Esc closes) and drawing; a *model* (`TypeAheadModel`) says what the rows are, what the chips mean and what Enter does (`pick` returns None to close, "" to stay open, a text to show an error). Comics uses it for « New tag… » (`newtag.py`); the same layer serves other lists with a search line.
- Why: adding a tag among hundreds needed two screens (a namespace, then a value) and no suggestions; typing, chips and suggestions are one thing. Left and Right are the chips and not the text cursor: the typed words are short, and a gamepad has nothing else for the chips.
- Back: `_new_tag` in `tagpicker.py` can open a `TextInputLayer` again; the layer can stay unused.

## 2026-12-06 — A strip of chips and three kinds of mark for the lists of the toolkit (T1)
- Choice: `ChipsView(labels, active, slots)` and the hook `Skin.paint_chips` draw a strip of chips (the active one filled, in the colour of its namespace when `slots` says so; a window that keeps the active chip in view when they do not all fit). Any layer built on `_Scroller` (`ActionListLayer`, `MenuLayer`) shows one above its rows through `strip()`. A menu row now has a `mark`: `tick` (the first look, no box: every existing list keeps it), `box` (a box with a tick: a state that changes the data, such as adding tags) and `sign` (a box with `+`, or `-` when `excluded`: a criterion of a search). The default look moved to `skins/_menurows.py` (`skin.py` has no room left); no skin overrides it today.
- Why: the same list serves adding tags and searching by tags; the marks tell the two apart at a glance, and without relying on colour alone. `ActionListLayer` and `ChipsView` join the shared surface of `kurokkuwa_ui` so other apps may use them.
- Back: stop passing `strip` and `mark`; the defaults draw the former look.

## 2026-12-06 — Tag changes are protected: copies of `library.db` and one step of undo (T0)
- Choice: before a change that touches many tags (several comics or several tags at once, a rename, a merge, a delete) `Library.snapshot` copies the file to `library-backups/` beside it (SQLite's own backup, three kept, at most one every ten minutes). A copy that fails is logged and never stops the change. `Ctrl+Z` (« Undo the last tag change ») takes back the last tag given to or taken off comics, exactly (a tag a comic already had is not removed by the undo); one step only. A rename, a merge or a delete forgets that step, because the names it remembers may be gone: those rely on the copy and, for a delete, on its confirmation.
- Why: the tags in `library.db` are the owner's own data and the tag lists are about to change; a mistake must be cheap. Undo of a merge or a delete would have to go through the vault gate and the colours too; not worth the risk for now.
- Where: `kurokkuwa_comics/tagwrites.py` (mixin of `Catalogue`, split out to keep `catalogue.py` under 400 lines).
- Back: remove the `_protect()` calls and `undo_tags`; the copies can be deleted by hand.

## 2026-12-06 — The tag checklist of Comics: namespace filter, tags of the file, one-line new tags
- Choice: (1) Left and Right narrow the checklist to one namespace (every tag, each namespace, no namespace), so a long run of artists never hides the rest. (2) The tags written in the archive's `ComicInfo.xml` (`Tags`, comma separated, spelled by `normalize_tag`) come first, marked « in the file », after a row that takes them all (those in view); the order does not change while ticking. (3) Inside a namespace the most used tag comes first. (4) A new tag is one typed line (prefilled with the namespace in view, Tab completes) instead of a namespace list then a value; `artist:` with no value is refused.
- Why: the old list was a flat alphabetical wall and a new tag took two steps; any archive made by another tool already carries its tags, which were retyped by hand. Reading the file is generic (`comics.file_tags`), Comics knows nothing about who wrote it. At most 40 archives are opened per dialog.
- Not done: merging the existing duplicates (`mizuryu-kei` / `mizuryu_kei`) — `Merge into another tag…` does it on request.
- Back: restore `tagpicker.py` from the previous commit (the two-step namespace list); `file_tags` can stay.

## 2026-12-06 — `Library` and `normalize_tag` join the shared surface of `kurokkuwa_media`
- Choice: any app of the family may add tags to files in the shared library file (the one the explorer and Comics read), through the same class and the same tag spelling.
- Why: a tag written elsewhere must look exactly like one typed in Comics (`namespace:value`, dashes for spaces, 40 characters), so the rule lives in one place.
- Back: remove the two names from `kurokkuwa_media/shared.py` and `tests/test_shared.py`.

## 2026-12-06 — `PickRequest` and `PickWaitLayer` become part of the shared surface of `kurokkuwa_media`
- Choice: any app of the family may ask the explorer to choose a folder or a file and wait for the answer without freezing its window.
- Why: generic by nature, and Comics already uses it; the shared list is how other apps are allowed to import it.
- Back: remove the two names from `kurokkuwa_media/shared.py` and `tests/test_shared.py`.

## 2026-12-06 — File icons: one writing per skin; selection mark as a badge on the icon
- Choice: each skin draws its own icon language (see `docs/ICONS.md`); once something is selected, every row shows a badge on the corner of its icon (ring / disc with a tick); with nothing selected there is no mark and no empty column (`Columns.marking`, done).
- Why: the three skins share nothing, so one recoloured drawing would be foreign in two of them; a badge keeps names still and the icon visible, where a mark column makes every row jump on the first tick.
- Rejected: a mark column that slides in (option A); an icon replaced by a tick disc.
- Revert: not started in code except the mark column (`git revert 30f7bdd`).

## 2026-12-06 — Choosing a folder for another app: Enter chooses, Right goes in
- Choice: in the picker's folder mode, Enter chooses the folder under the cursor (the current folder when it is empty), Right goes in, Left or Esc goes back; with several folders, Enter ticks and `Pause` / `Ctrl+Enter` confirms.
- Why: the gamepad's Start sends `Ctrl+Alt+H` (the home, taken by the compositor) in every Kurokkuwa window, so « Start chooses » closed the picker from the user's point of view. A pad profile for pickers was left aside: it touches the profile versions and the editor.
- Also: in a picker window (class `kurokkuwa-picker`) the launcher publishes the Kurokkuwa profile with Start = `Ctrl+Enter` (`pick.confirm`) instead of the home; no new family, no file migration, the editor is untouched. Several files or folders are therefore confirmed with Start.
- Revert: `git revert` of the commit.

## 2026-12-05 — Vault in the explorer: one filter in the browser, open work is veiled
- Choice: the gate moved to `kurokkuwa_media.vault_gate` (Comics and Files share it); the browser filters every list it draws; when the vault closes over an editor or a job, the window waits behind the prompt instead of closing it.
- Why: one place to filter; a lock must never lose unsaved work nor leave a question of a job unanswered.
- Revert: `git revert` of the commit.
- Owner, 2026-12-06: a held folder deleted for good loses its rule (`Vault.forget`, hooked to the permanent delete and `Trash.purge`, not to `Library.forget`, which `prune_missing` calls for paths that may be on an unplugged drive).
- Owner, 2026-12-06: no refusal when a folder holding held things is copied, moved, deleted or archived: it is done silently, hidden things included.

## 2026-12-04 — Vault, the comics
- Owner: « on peut passer a la suite ».
- `VaultGate` is one more gate of the catalogue; rules on tags and collections are by name so that they survive a library export and import.
- « Put in the vault » is one action offering what makes sense under the focus, shown only while open (an invisible vault must not answer). A folder is put in from one of its comics: Comics shows no folder tree.
- Back out: `git revert`.

## 2026-12-04 — Vault, whole applications before the comics
- Owner: « ok » to going on, with whole applications recommended first.
- The prompt of a locked app is not a layer: the shell draws it alone and routes every key to it, so no screen needs to know the vault.
- Esc never quits a running app from the prompt (one press too many must not lose work or stop transfers); the quit key does.
- Rules are window classes beside the code hash; changed only while open. Back out: `git revert`.

## 2026-12-04 — Vault, first step: the code and the state
- Owner: asked to think about a vault; the proposal (`VAULT.md`) accepted with « ok ». V1 hides nothing yet.
- One action, `vault.toggle` (ctrl+alt+v), instead of separate « open » and « lock »: one gamepad combination is enough, and locking is immediate.
- The code is a sequence of raw chords, hashed with `hashlib.scrypt` (standard library, no new dependency). The state lives in the runtime folder with a `CLOCK_BOOTTIME` expiry; any sleep locks; file locks keep a late write from reopening a locked vault.
- A shared folder other than the usual one (tests, trials) keeps its state inside itself.
- Invisible by default (a setting). Apps call `leave_vault()` when their loop ends. Back out: `git revert`.

## 2026-12-04 — A read-only grid of pages in the toolbox
- Owner: wanted the grid of all the pages in EH. `kurokkuwa_media.shared.PageBrowserLayer` (new public name): any `PageSource` of small pictures, a number on each (new skin hook `paint_gallery_number`), the page read marked, no selection or removal (the help leaves those out: `unavailable_actions`).
- Two loader workers, closing never waits for a load in progress (`PageLoader.stop(wait=False)`); `pages.retry` (F5, Ctrl+R) reloads failed thumbnails, in both grids.
- The Comics grid keeps its look (no numbers): not asked. Back out: `git revert` here and in kurokkuwa-eh.

## 2026-12-04 — Smooth page turns of the turned view, set apart
- Owner: asked to be able to turn the motion off in the turned view; proposal accepted.
- `general.turn_smooth` (on by default, beside the turned view's side: the Comics group is at its 14 settings and Media at its 7 groups) rules the turned view; `comics.smooth_turn` the upright one. Independent, shared speed. No extra action. Back out: `git revert`.

## 2026-12-04 — A viewer has its own actions menu
- Owner: the proposal (« ok »). Over a viewer, Tab listed the actions of the screen below.
- A layer that has `menu_sections()` gets the shell's menu built from them (`AppShell._layer_menu`): no wiring in the apps. The entries are in `viewer_menu.py`; the strip drawing moved to `comic_strip_view.py` to keep files small.
- Not changed: the text viewer, the players and the editors. Back out: `git revert`.

## 2026-12-04 — Turned reading view
- Owner: one page only, a choosable side, arrows adapted, a shortcut that can go on a gamepad button (none by default), nothing remembered, menus turned too, in every app with the reader.
- Done in `AppShell` (`render`: compose on a swapped canvas, rotate once) and `ui/turn.py` (chords and ball motion converted on the way in, so the ball settings apply to what is seen); a layer asks for it with `turn`. The screen itself is never rotated, so other programs are unaffected.
- The side is a general setting: it is how the device is held, and the Media category is full.
- Cost: one 90 degree rotation per redrawn frame, about 10 to 15 ms measured off screen. Back out: `git revert`.
- Not done then: the reader's own actions menu (done since, see above).

## 2026-12-04 — Search in Files: words, accents, scope, settings
- Owner: the proposal (« ok »).
- Every word must be found, in any order; accents of Latin and Greek letters ignored by default (marks that make another letter, as in Japanese, are kept); brackets are ordinary characters unless the word has `*` or `?` (names often carry them).
- The scope is a row of the input dialog (`TextInputLayer(options=…)`), changed with Up/Down; its first value is a setting.
- The scan goes level by level, so that the nearest results are the ones kept at the cap.
- The filter follows the same accent and capital settings. Back out: `git revert`.

## 2026-12-04 — Buttons per console program, typed commands, key sequences
- Owner: the accepted proposal (`GAMEPAD-MAPPING.md`), « ok » to the second step.
- `kurokkuwa_launcher.agent` runs as the user: reads tmux, publishes `vt<N>.agent.json`, types through `tmux send-keys` after a last check. `gamepad-keys` types no text: it writes a request.
- Program views are sparse over the console's buttons (`/etc/gamepad-keys.conf`); bindings gain `KEY_A,KEY_B` (sequence) and `TYPE:text`.
- Limits: text consoles with tmux only (not yet the terminals of a home); the view in the tmux bar and an on-demand « what do my buttons do » are not done.
- Back out: disable the user service; `git revert`.

## 2026-12-04 — The explorer is called « Files »
- Owner: « je veux renommer kurokkuwa explorer en Files ».
- Display name `Files`, command `files`, package `kurokkuwa_files`, window class `kurokkuwa-files`, desktop entry and user folder renamed alike. The settings group « Explorer » is now « Browsing » (its category is already « Files »); setting keys (`explorer.*`) are unchanged, so nothing saved is lost.
- Older entries of this file use the new name.
- Back out: `git revert`.

## 2026-12-04 — The family is renamed « kurokkuwa » (clockwork, said the Japanese way)
- Owner: the former name, « zettai », belongs to the Android file manager and no longer had much to do with the apps here.
- Repositories `kurokkuwa-deck` and `kurokkuwa-eh`, packages `kurokkuwa_*`, window classes, commands (`kurokkuwa`), environment variables, user folders (`~/.config`, `~/.local/share`, `~/.cache`) moved, not copied.
- The Android app keeps its name; the GitHub remote is unchanged; older entries of this file now use the new name.
- Back out: `git revert` in each repository, rename the folders back; copy of the former state in `~/backups/rename-kurokkuwa-2026-12-04/`.

## 2026-12-04 — Gamepad mapping, first step: short and long presses, new defaults, a view per app
- Owner: the answers recorded in `GAMEPAD-MAPPING.md` (sections 0 and 8 to 12), then « vasy ».
- Profiles are `{base, long}`; the layer button is gone from the launcher. Defaults: `x`/`y` free, `start` home / close (Alt+F4, taken by the compositor), `select` help / settings, long `b` = Ctrl+C in terminals.
- An app's view keeps only its changes (`""` = nothing); file version 5, converted once, the old file kept beside it.
- The home still resolves and publishes the profile (instead of the service reading the user's file, as the proposal said): a root service keeps reading only the small state files it already checks.
- The buttons screen works with the factory buttons. The transition code for the previous service is removed.
- Not done: views per program, typed commands and key sequences, the console agent, a « what do my buttons do » help outside the home, the screen-off setting, the explorer's viewers taking the other apps' buttons.
- Back out: `git revert`; copy `~/.config/launcher-pad.json.v4.bak` back.

## 2026-12-01 — Comics: the menu on the left holds the focus, « Continue reading » is a view
- Owner: the rail on the right was uncomfortable and reached by accident (left from the first column fell into it); « on le place à gauche et on s'en sert comme menu, on choisit avant d'accéder à la grille » ; entered with A or right, left **only by B or Escape**; « Continue reading » as a choice of that menu, removed from the library grid; « oublie le toujours »: keep the existing display logic (the menu is shown from 640 units wide only).
- Choice: two zones, `rail` (the menu) and `grid`. Up/down in the menu change the view live, so the grid beside it is the preview. A or right enters; B/Escape (`ShelfState.leave_grid`) is the only way out; left stops at the first cover and does nothing in the Tags and Collections lists (it no longer goes up a level: Escape does). The app starts on the menu (`App.focus_menu`, called by `run()`), on « Continue reading » when something is in progress. The row above the library, its zone and its bands are gone; « Continue reading » (`Catalogue.continuing`, no filter applies) resumes at once, the sheet is skipped there. The menu is as wide as its longest label in the interface language (at most a third of the window) and drawn in the smaller « cell » type; the chosen view keeps an accent bar when the grid has the focus. An empty view still shows the menu and says what to do.
- Back out: `git revert`.


## 2026-12-01 — A CBZ can be made from the explorer
- Choice: action `file.cbz` (Ctrl+Shift+B, Archives section) in the explorer's archive controller: `archive_write.make_cbz` writes the pictures of the selection (a folder's pictures, loose pictures; nothing else) in reading order as a stored zip, name from the folder (or the folder of the loose pictures), never over an existing name, cancellable with progress like the zip; a single convertible archive goes through `kurokkuwa_media.comic_convert` (the same code as the Comics sheet) and keeps its original. An empty selection of pictures is an error, never an empty file.
- Back out: `git revert`.

## 2026-12-01 — Plain archives read and converted (owner: « les deux »)
- Choice: `Scanner(archives=True)` also finds `.zip`, `.rar`, `.7z` (setting `comics_library.archives`, off by default, changing it rescans); the catalogue lists such a file only when its page count (read in the background) is above zero, so an archive of documents never appears. Reading needs nothing new: `CbzSource` goes by content, not by extension. `comic_convert.convert_to_cbz` (pure, run in a worker thread by the app): copy for a real zip, page-by-page extraction through `CbzSource` for RAR/7z written without recompression, member names made harmless, verified (`testzip` and page count) before `os.replace`, never over an existing name; the original stays or goes to `comic-backups` (the trash belongs to the explorer, which an app may not import). `Catalogue.carry` moves tags, favourite, collections, tag order and reading place to the new path; if the original is kept and the archives setting is on, the original still shows as its own untagged comic.
- Settings of the group are now in two sections (Shelf, Removing pages): it holds more than six.
- Back out: `git revert`; nothing already written changes (new CBZ files stay where they are).

## 2026-12-01 — Clean titles, file names, order under a tag, and files that move
- Owner: titles still showed a `]` and kept `{}`; asked to see the whole file name, to order comics within a tag, and what happens when a file moves.
- Titles: `strip_groups` removes balanced `[] () {}` groups from the inside out, then any bracket left alone; a name made only of brackets keeps its content. A version stamp in the index (`describe-comics`) makes the scanner write the titles again once when the rules change, keeping the page counts.
- Order under a tag: `tag_order(tag_id, path, position)` (library migration 4, followed by `moved`/`forget`, dropped with the tag). It applies when the shelf is filtered by exactly one plain tag with no status filter (`ShelfState.reorder_scope`); comics never placed follow the placed ones in the usual order; hidden comics keep their place behind the shown ones.
- Moves: the explorer already carried tags and lists (`library.moved`) but not the reading place. The scanner now pairs a vanished path with a new one of the same size and modification time when each is alone in that pair (a `mv` keeps both; a copy, an edit or a twin does not qualify), copies the place, and reports `moves` for the app to apply `library.moved`. A file moved by a program that changes the modification time is seen as a new comic (its data stays under the old path until `Library.prune_missing`).
- Back out: `git revert`; the extra table and the stamp are ignored by older versions.

## 2026-12-01 — The Actions menu lists only what has an effect now
- Owner: « je trouve ça étrange que quand on appuie sur le bouton menu, il y a toutes les actions qui s'affichent même celles qui n'ont pas d'effet immédiatement ».
- Choice: `availability.available(state, action)` (pure) says which shelf actions mean something in the current view and focus (Reorder only inside a whole collection, tag management only in the Tags view on a suitable row, filters and cover size not on a list, tagging and marking only with a comic under the focus or a selection…). The Actions menu is built from those; a section with nothing left disappears. The shortcuts help still lists every action, and a key for an action that does not apply says what to do (« Open the Tags or Collections view first »). `tests/test_availability.py` fails when a new shelf action has no rule, so none is forgotten.
- Back out: build the menu from all the shelf actions again (one line in `app.py`).

## 2026-12-01 — Collections with a manual order (L4)
- Choice: tables `collections` and `collection_items(position)` in the explorer's `library.db` (the owner's data: a rescan never touches them; `Library.moved`/`forget` follow the files; the JSON export carries them), pure helpers in `kurokkuwa_media.collections`. In Comics: a Collections view (list, then the grid of one collection in its own order), add with `A`, reorder with a carry mode (R, arrows, A drops, B cancels: only the order in memory changes until the drop, one write), `manage.rename` / `manage.delete` (F2 / Delete) now serve tags and collections according to the view (inside a collection Delete takes comics out, which needs no confirmation as it is undone by adding them back).
- Reordering is refused under a filter (a partial list cannot define the order of the whole), and the order of comics the gate hides is kept behind the shown ones, so a later vault loses no place.
- Back out: `git revert`; the tables stay in `library.db` and are ignored by older versions that accept the file.

## 2026-11-30 — The Tags view, namespace colours and tag management (L3, step 3)
- Choice: a two-level list in the rail (`tagbrowser.py`, pure), drawn by `screen.draw_tag_list`; the counts come from the comics the gate lets through, not from every file the explorer tagged. A namespace colour is a palette slot painted by the skin (`Skin.tag_colour`, 8 slots; a monochrome skin such as Phosphor varies brightness); `tests/test_skins_contract.py` checks each slot is readable (contrast ≥ 3) and that the eight differ, in every skin and variant. The colour is chosen by cycling (`C`) rather than from a picker: one button, the result visible at once on the row.
- Renaming, merging and deleting act on the shared `library.db`, so they reach every file carrying the tag, in the explorer too. Delete asks first (Cancel by default); the names say what is touched.
- A row « No {namespace} » ends the second level: the comics that carry no tag of that namespace (total of the library minus those that do), found with a negated selector (`-serie:*`, `-sci-fi`); `-:*` is « no plain tag ». It stands for comics, so rename, merge and delete refuse it (deleting from that row must never take the namespace away).
- Found by looking at the picture, not by the tests: with no comic on the shelf the « No comics yet » message hid the Tags view. A test now checks the list is drawn.
- Back out: `git revert`; tags and colours stay in `library.db` (the colours table is ignored by older versions).

## 2026-11-30 — Comics: no guessed series, and tags edited with a checklist
- Owner: « on va retirer ça et j'utiliserai le tag `serie:berserk` » and « je n'aime pas du tout la manière dont on ajoute ou retire les tags ».
- Choice: removed the series guessed from file names/folders (Series view, series page, `SeriesEntry`, the series sort, the planned overrides). `Entry` has no series or number; a cover shows its title and its progress or page count. The scanner still fills `series` and `number` in the shared index (other apps and the index are untouched); Comics ignores them. Tags are added and removed with a **checklist** (`tagpicker.py`): A toggles a tag for all the comics aimed at, « some of them » for a mixed selection, a last row makes a new tag (namespace from a list, then the value typed with completion). Offered alternatives the owner did not pick: namespace/value as two lists, an improved text field.
- Back out: `git revert` (the guessed series come back); tags already made stay in `library.db`.

## 2026-11-30 — Tags, favourites and selection in Comics (L3, step 2)
- Choice: `Catalogue` takes the explorer's `library.db` (one vocabulary of tags and favourites everywhere) and hands out entries carrying `tags` and `favourite`; **everything stays behind the gate** (a hidden comic cannot be tagged, favourited, listed or counted, and the tag list is counted over the comics of the library only, not over every file the explorer tagged). A tag filter combines tags with AND (`artist:*` = any artist) and applies in every view and inside a series page. Actions apply to the selection (`S` toggles and moves on, `Ctrl+A` all, Esc clears), else to the comic under the focus; a series stands for all its issues. Favourite on a group makes all of it a favourite, or removes all if all were.
- Marks drawn with lines instead of glyphs (the star, the tick): the skins' fonts do not all have ✓ or ★ (the monospace one showed an empty box). The gallery tile still types them (to fix on its own).
- Back out: `git revert`; tags stay in `library.db` and keep working in the explorer.

## 2026-11-30 — Two-level tags and namespace colours (L3, step 1: the pure core)
- Choice: a tag stays one string in `library.db`; the part before the first colon is its namespace (lower case), so `artist:mimo` and `parody:granblue` work with no change of the tables or of the export format, and old tags stay valid as plain tags. `kurokkuwa_media.tagging` reads them as two levels (list, completion, filter by `artist:*`, merge a tag, rename a whole namespace). The colour of a namespace is a **palette slot** (8), stored in `namespace_colours` (library migration 2); without a choice a namespace gets a fixed slot (`artist`, `group`, `parody`, `character`, `genre`, `language`) or one from a stable hash of its name.
- Back out: `git revert`; the extra table is ignored by older versions that refuse the newer file (`LibraryTooNew`): export the library first if the explorer must go back (`library.export`).

## 2026-11-30 — Comics app L1: shelf, catalogue with a gate, media hooks in their own file
- Choice: the app `kurokkuwa_comics` (run with `python3 -m kurokkuwa_comics`; no launcher entry yet, that is L2). A shelf of covers with a « Continue reading » row, filters (all, unread, reading, finished), cover size as a setting (`comics_library.cover_size`, + and - on the shelf), the reader and the page grid opened from it, scan then page counts in the background.
- **Every screen reads comics through `Catalogue`, and every comic goes through a `Gate`** (`OpenGate` today): the vault will be one more gate, so totals, rows, search and covers hide the same things. One function opens a comic (`App.open_comic`), which asks the gate first. A test checks that a hiding gate removes a comic from the shelf, the filters, the continue row, the total, and from marking and opening.
- Skin hooks: the gallery's and the new shelf's (`paint_shelf_tile`, `shelf_cell`) now live in `kurokkuwa_ui/skin_media.py` (a mixin of `Skin`) because `skin.py` was at its size limit; behaviour unchanged. Unread comics carry no mark (most of a new library is unread: a mark on each is noise); a bar shows progress, a tick the finished ones.
- Sheet (L2): Enter on a comic opens its sheet (a modal layer, cover read by a worker at 384 px), Space reads at once, the continue row resumes at once; `comics_library.sheet` turns the sheet off. « Show in the explorer » starts the explorer with `--select` (a second window). The Comics screen uses the slim viewer bar (`paint_viewer_bar`) as the gallery does, not the skin's tall header, so the covers get the room.
- Views (L2): Library (flat, the `comics_library.sort` order, with the continue row), Series (one tile per series, a lone comic stays itself; Enter opens the series page, Esc returns), Recent (what was opened, latest first). The rail of views shows from 640 units wide (the uConsole in landscape is about 690), on the right like the gallery's; `V` cycles the views anywhere. A filter applies inside every view and inside a series page.
- Covers come from the first page through `CoverCache(ThumbCache)`: same worker, same on-disk cache.
- Cover sizes (units of width): small 58, **medium 84 (default)**, large 120 — raised the same day after the first try on the device (they were 44 / 62 / 88); at 1280x720 medium shows 8 covers per row, large about 6.
- Back out: delete `kurokkuwa_comics`, `covers.py`, `skin_media.py` (moving the gallery hooks back into `skin.py`) and the settings group `comics_library`.

## 2026-11-30 — The favourites and tags library moves to `kurokkuwa_media`
- Why: the Comics library (and later Gallery) tags comics with the explorer's tags; an app may not import another app, and a tag must mean the same thing everywhere.
- Choice: `git mv kurokkuwa_files/library.py kurokkuwa_media/library.py`, API and file (`library.db`) unchanged; the explorer imports it from there; the test moved with it (`tests/test_media_library.py`) and the module is on the pure list of the architecture test.
- Back out: `git revert` of the commit; nothing else changed.

## 2026-11-30 — Removing pages from a comic: rewrite the zip, back up first, CBZ only
- Choice: `kurokkuwa_media.comic_edit.remove_pages` copies the original to a backup folder, writes the other members (not recompressed) to a temporary file, verifies it, then renames it over the book. Pages are named by member name, never by position. `.cbr` / `.cb7` stay read-only. Proposal and remaining steps: `COMICS-PAGE-REMOVAL.md` (R1 to R4 done: the pure module, the settings, the purge of old copies, and the page grid in the explorer's comic reader on `P`; the purge call and the shelf entry come with the Comics app). Defaults taken for the four open points: backup on, central folder, no conversion for now, reader first.
- Back out: delete the module; nothing else depends on it yet. A removed page is restored from the backup copy.

## 2026-11-30 — No installation of the toolbox: one variable, `KUROKKUWA_SRC`
- Question: should deck be installed (`pip install -e`, or a `.pth` file) so that eh and blackbox-view find it without `PYTHONPATH`?
- Choice: no. Every launcher script (`kurokkuwa`, `launcher`, `silentfill`, `gallery`, `cbz`, `eh`, `blackbox-view`) already resolves the toolbox through `KUROKKUWA_SRC` (default `~/repos/kurokkuwa-deck/src`), which also lets a test run use another checkout. An install would add state outside git that `restore.sh` must recreate, and a second way to find the same thing. The real weak point was the error when the toolbox is missing: eh now prints a clear message like blackbox-view.
- Back out: nothing to undo.

## 2026-11-30 — One Worker and one atomic writer
- Problem (audit): `Worker` existed twice (Silent Fill, EH) and the « temporary file, then rename » dance was written nine times, each slightly different (permissions, cleanup after a failure, fsync).
- Choice: `kurokkuwa_core.worker.Worker(name)` and `kurokkuwa_core.atomic.write_atomic(path, data, private=, fsync=)`. The temporary file never survives a failure (the old `write_json` left `.tmp` behind), permissions of the replaced file are kept, secrets are `0o600`. EH's pure layers may not import the toolkit, so they share one local copy (`kurokkuwa_eh/store/atomic.py`) until the toolkit has its own repository.
- Back out: revert the commit; behaviour is unchanged for callers.

## 2026-11-30 — Quality ratchet instead of a linter
- Problem: no linter is installed on the Pi and the audit (`AUDIT.md`) found debt that nothing stops from growing.
- Choice: `tests/test_quality.py` (standard library only): no unused import (`# noqa` for a deliberate one), no new file over
  400 lines and the 9 existing ones may not grow, the number of swallowed and broad `except` handlers may not rise. Each
  limit must be lowered when the code improves, so gains are kept. `App.shutdown()` is the single stop sequence, also used by
  the test fixture (a thread still writing made a gallery test fail on cleanup).
- Back out: delete `tests/test_quality.py`.

## 2026-11-30 — The launcher asks before quitting
- Problem: unexpected session ends (twice with exit code 0) while trying browsers; Ctrl+Q, Alt+F4 or the Quit entry ended the
  whole session at once, and the cause could not be told apart from a crash.
- Choice: every voluntary way out asks first (`LauncherApp.ask_quit`, a `choice_layer`, focus on « Stay »). A second request
  while the question is open quits at once, so a compositor that insists (shutdown, display lost) is never blocked. It is a
  setting, `launcher.confirm_quit`, on by default.
- Back out: set it off in Settings → Launcher, or revert the commit.

## 2026-11-30 — Parallel test runner
- Problem: the whole suite (1234 tests) takes ~290 s on the CM4 through `unittest discover`, so it was run rarely and a
  run was once killed; most of the time is the skin contract tests (every skin x variant x size).
- Choice: `tools/runtests.py` starts one `unittest` process per test module, as many at once as cores, biggest files first
  (70 modules in ~140 s on 4 cores); `-v` lists the slowest modules, arguments filter modules by name. The tests are
  unchanged and `unittest discover` stays the reference. Processes, not threads: a thread-pool version hung on the Pi.
- Also fixed: a gallery test read the real `~/Pictures` (broke the "temporary folders only" rule).
- Back out: delete `tools/runtests.py`.

## 2026-11-29 — Settings reorganised: categories, groups, sections, and no catch-all
- Problem (owner): everything about viewing lived in one "Viewer" group (22 settings mixing pictures, comics, text, sound and
  video), the group list was a flat row of eleven names, and related settings were far apart (a comic strip step in "basic",
  its numbers in "advanced", its help saying "the base chosen above").
- Choice: three levels named after what the owner configures, never after the code: **category** (General, Controls, Files,
  Media, Apps) → **group** → **section**. The group list shows category headings; a group of more than 6 settings is divided
  into named sections (Display, Sorting, Opening, Preview…), basic first then "Advanced · <section>" in the same order, and
  headings are slimmer than settings so they cost little room. Moving onto the first setting of a section shows its heading.
  The rules are code, not taste: `REGISTRY.problems()` is checked by the tests (see `SETTINGS.md`, "How the settings are organised").
- New groups: Pictures, Comics, Playback (sound and video), Text, Video editor (was "Video"), File operations (was "Files"),
  Interface (was "General"). A setting both pictures and comics used (`viewer.preload`) is now one in each, so whoever tunes
  one finds it there. The archive size limit moved next to "Open archives"; "Use the built-in viewers" moved to Explorer › Opening.
- Labels lost their group's name ("Comic page layout" is "Page layout" in Comics), "Page size" is "Page fit" (the explorer
  already uses "Page size" for the paper size of a PDF), the explorer's "Layout" is "Panes" and "Folder view" is "Show files as".
  Category "Controls" (not "Input") because it will hold the gamepad and the shortcuts, not only the trackball.
- Nothing the owner chose is lost: `REGISTRY.rename(old, new…)` carries a stored value to its new key (one value to two keys for
  the split setting) and rewrites the file at once. Action ids (`viewer.next`, `viewer.pan_left`…) are keyboard actions, not
  settings, and keep their names, so no keymap file is touched.
- French: 44 strings added to the catalogs and translated in the same change (the labels that were cut off with a wide value were
  shortened). `tools/settings_overview.py` prints the organisation, `--check` its problems.
- Old keys (entries below still use them): `viewer.builtin` → `explorer.builtin_viewers`; `viewer.zoom|enlarge|smooth|ball` →
  `pictures.*`; `viewer.preload` → `pictures.preload` + `comics.preload`; `viewer.comic_zoom|layout|step_base|cover|direction|
  resume|step|screen` → `comics.zoom|layout|step_base|cover|direction|resume|step|screen`; `viewer.wrap` → `text.wrap`;
  `viewer.player` → `playback.enabled`; `viewer.seek_step|autoplay_next|video_size|video_fps|audio_buffer` → `playback.*`;
  `viewer.player_bars` → `playback.bars`; `video.trim|encoder` → `videoedit.trim|encoder`; `files.archive_limit` → `explorer.archive_limit`.
- Found on the way: one test built an explorer on the owner's real shared folder (so it read, and with this migration rewrote,
  the real `settings.json`). Fixed, and `tests/test_isolation.py` now fails any test that builds an app or a launcher `Paths`
  without its own shared folder. The owner's real file migrated correctly (the comic layout, direction and strip steps kept).
- Not done (on the roadmap): the screen is still one list at a time; a two-pane layout (groups | settings) would remove the
  Enter/Esc round trip and use the width. Plural forms of units ("1 pages") are as before.
- Revert: `git revert` the commit; stored values migrate forward only, so after a revert reset the few settings by hand.

## 2026-11-29 — Four dedicated media apps (proposed, not started)
- Choice (owner): Comics, Gallery, Player and Videos become apps of their own, each with an interface and a layout suited to
  its medium and none opening the explorer. Build order **Comics, Gallery, Player, Videos**; apps and explorer talk as **two
  processes** (the explorer gets a pick mode and a "show in explorer" mode, and lists the apps in "Open with"); media come from
  **chosen folders with a light shared index** (SQLite).
- Why a new package: the media code lives in `kurokkuwa_files`, and apps never import other apps, so it moves to a shared
  `kurokkuwa_media` (core ← ui ← media ← apps) first, with no visible change.
- This **supersedes** two earlier decisions below for the dedicated apps: "a built-in player as a viewer layer, not a separate
  app" and "a comic is read by the existing picture viewer, no new app". The explorer keeps its quick viewers for previewing.
- Status: only the proposal is written (`docs/MEDIA-APPS.md`: architecture, library, protocol, milestones A to G, open points
  to review). No code has been moved. The review decides names, shared database, Enter behaviour in the explorer, first-scan
  policy, background playback, subtitles and scope.
- Revert: delete `docs/MEDIA-APPS.md` and this entry.

## 2026-11-29 — Comic layouts: two pages, vertical and horizontal strips
- Choice: four layouts (`viewer.comic_layout`: single, double, scroll, strip), the reading direction applying to all of them, each changeable while reading (`L`, `D`, `C` in the new `comic` context, child of `viewer`) and saved as a setting so the next book opens the same way.
- Two pages: `SpreadSource` glues the pair into one picture in the loader, so zoom, pan, preloading and the bars are the viewer's own. Pairing is by position (cover alone, or not), never by looking at the pictures; wide double-page images are not detected (`C` shifts the pairing by hand).
- Strips: `comic_strip.Strip` (pure, tested) keeps the reading place as (page, fraction) because pages not yet decoded have only a guessed length (median of the known ones); the place does not jump when real sizes arrive. At most 8 pages stay decoded, each at most 2048 px on its long side. The layer draws the visible pages itself, only the visible part of each, scaled.
- Scroll steps are settings (`viewer.comic_step_base` window, first page shown or middle page, `comic_step` 20 %, `comic_screen` 90 %; the numbers are in the advanced section, as the settings tests require). With a page as base, 100 % moves exactly one page, so panels line up whatever the page size; "first page shown" (the page at the start of the window, the left one in a horizontal strip) makes every arrow press move by that page's width.
- Layout changes keep the page (the first page of a pair, the page at the start of a strip).
- Not done: detection of wide pages, a strip with gaps/margins setting, smooth (animated) scrolling.
- Revert: `git revert` the commit; `viewer.comic_layout` back to "single".

## 2026-11-29 — Comic books (CBZ, CBR, CB7) in the page viewer
- Choice: a comic is a `PageSource` (`comics.CbzSource`) read by the existing picture viewer, so zoom, pan, preloading and the bars come for free; no new app. *(Superseded 2026-11-29 for the dedicated Comics app: see "Four dedicated media apps"; the viewer itself is reused.)* Pages are read from the archive into memory and decoded, never extracted to disk. CBZ is read with `zipfile`; CBR and CB7 go through the `7z` program (already used for 7z archives) because Python has no RAR reader.
- Pages open fitted to the width and flow like a PDF (down the page, then the next one): the 5-inch landscape screen shows a portrait page too small otherwise. Page size, reading direction (manga) and resuming are settings (`viewer.comic_zoom`, `viewer.comic_direction`, `viewer.comic_resume`) because I cannot try them on the device.
- Where each book was left is kept in `~/.config/kurokkuwa/reading-progress.json` (400 books, written at most every 10 s and on closing; a finished or changed book restarts at page 1).
- Safety: a page over 80 MB (declared or really read) is refused, at most 5000 pages, encrypted archives are reported as empty; `ComicInfo.xml` is read with patterns, not an XML parser, so hostile entities are never expanded.
- Found on the way: `settings_schema` limits a choice hint to 70 characters.
- The preview pane shows the first page (`preview._comic`, same limits and the same previews-off switch as pictures).
- Not done: cover thumbnails in the gallery wall, two-page spreads, passwords, other readers (`unrar`).
- Revert: `git revert` the commit; the progress file can be deleted.

## 2026-11-28 — Silent Fill uploads: own thread, the server's chunks, resume by asking the server
- Choice: a file is sent with the server's protocol (create, then full-size chunks with `Upload-Offset`, the last one shorter; the server refuses other sizes). The request body is read piece by piece, so progress and cancel work inside a 20 MiB chunk. A failed chunk (cut connection, 400/409) is retried up to 6 times with a growing wait, each time from the offset the server reports (`GET /uploads/<id>`), as the web app does. Cancel or final failure deletes the partial upload on the server.
- The upload runs on its own worker thread so the list, previews and deletes stay usable during a 2 GiB transfer; only one upload at a time (a queue can come later). Progress is two integers written by that thread and read by the UI (no lock).
- The file is chosen by typing its path with Tab completion: the screen has no touch and the explorer's picker is another app; a "send from the explorer" hand-off is a possible later feature. Items get the server's default lifetime (`GET /settings`), like the web app's composer.
- Found on the way: a text file's preview is JSON (`{text, truncated}`), not plain text; the client now reads it that way.
- Revert: `git revert` the commit.

## 2026-11-28 — French is complete and kept complete; the language is a shared setting
- Choice: the whole catalog was translated in one pass with a short glossary (favoris, étiquettes, corbeille, volet, aperçu, raccourci, balle…), neutral register, placeholders preserved (checked by `tools/i18n.py check`). A test now fails when any string is untranslated, so a new feature carries its French from the start; the failure message names the command to list what is missing.
- The language is a setting in the shared settings file (General group), applied live through the store's change notifications, so one choice serves all apps; "auto" falls back to the appearance file's older field, then the system's language.
- Not done: translation review by a native reader; plural forms beyond one/other (French needs no more); localised dates and sizes are already handled by the formatting helpers.
- Revert: Settings → Interface → Language → English, or remove the French test.

## 2026-11-28 — Japanese, Chinese and Korean text: a system font for the wide characters
- Problem: the bundled fonts (Plex, Space Grotesk, Space Mono) have no kanji, kana or hangul, so such text showed as empty boxes (seen in Silent Fill items).
- Choice: the toolkit draws every *wide* character (Unicode East Asian Width W/F) with a CJK system font, the rest with the skin's font, side by side on one surface. It lives in `kurokkuwa_ui/fonts.py` (`runs`, `text_width`, `render_text`) and `Painter` uses it for drawing, measuring and shortening, so every app and skin gets it with no change. Text that is not wide takes the old path unchanged. Each character takes the first installed font that has its glyph (Noto Sans CJK, Nanum Gothic, Droid Sans Fallback, in that order), because no single one covers all: Droid has kana and Chinese but no hangul, so Korean needs Noto CJK or Nanum (`fonts-noto-cjk` or `fonts-nanum`). Not bundled: a CJK font weighs tens of MB.
- Limits: the CJK font has one weight (bold text uses the regular glyphs) and Chinese-leaning shapes for shared kanji; with no CJK font installed the boxes come back. Code that measures with `font.size` itself must use `text_width` (the text viewer does).
- Revert: `git revert` the commit.

## 2026-11-28 — No xclip under Wayland: it started an Xwayland that froze the device
- Incident: the Silent Fill client called `xclip` to copy. In the labwc session that made the compositor start Xwayland on demand; it never answered, spun at ~50 % of the CPU as an orphan (its labwc helper process was already dead), and `xclip` calls piled up behind it. Killing it with SIGKILL freed the device (SIGTERM was ignored).
- Choice: in a Wayland session the clipboard goes through `wl-copy` / `wl-paste` only; `xclip` is used only when there is no Wayland display. Any clipboard tool is stopped after 2 s and the reason shown. Other Kurokkuwa apps must follow the same rule: never start an X client from the Wayland session just for a convenience.
- Revert: none needed (a guard). If `wl-clipboard` is missing the app says so instead of falling back to X.

## 2026-11-28 — Editing: operations on the original, always a copy
- Choice: the picture is never modified in place; the editor keeps a list of operations (with fractional coordinates) and undo/redo is a pointer in that list, so any tool can be undone and the live view (small copy) and the saved file (full size) cannot disagree. Consecutive adjustments of one slider are one undo step. Saving writes a new file with a name that says what was done, atomically. "Hide a zone" replaces the pixels (it is not an overlay), so the hidden content cannot be recovered from the copy. The location is removed from the EXIF block but the rest (camera, date) is kept, as that is what "remove the location" means.
- Video goes through ffmpeg as a job: the command is built from a plain `VideoPlan` (tested without running anything), run under a temporary name and renamed, with the percentage read from ffmpeg's progress output. Trimming alone copies the streams (instant, keyframe-accurate); the exact way re-encodes. The encoder is a setting because the CM4's hardware encoder may or may not suit someone.
- Why a list of tools instead of a free-form canvas: everything stays reachable with a D-pad, a trackball and a few keys, as the rest of the apps.
- Revert: nothing is changed in place, so there is nothing to undo on the files; `git revert` the M9 commits to remove the editors.

## 2026-11-28 — Silent Fill client: native, in this repository, standard-library HTTP
- Choice: the owner's online drive (Silent Fill, a Node service) is reached from the uConsole by a native app, `kurokkuwa_silentfill`, in this repository, because the web app is poor on a 5-inch screen with no touch. It uses the server's public `/api/v1` (cookie session), so the server needed no change. Only the origin is configured: the secret path of the web app is not needed by the API.
- The client sends its own `User-Agent` (`kurokkuwa-silentfill/0.1`): Cloudflare in front of the server refuses the default Python one with a 403 (error 1010), which the app first showed as "Wrong passphrase". Only a 401 means a wrong passphrase now.
- Network calls run in one worker thread and come back through `Worker.poll()` on the UI thread (no locks in screens). No new dependency: `urllib` + `http.cookiejar`.
- Safety: the passphrase is asked at every sign-in and never stored (only the address and the session token, file mode 0600); a saved link opens in the browser only if it is http(s); downloads go to `~/Downloads`, names are sanitised and never overwrite (`name (2)`), a failed download leaves no partial file; deleting asks first (setting).
- Options as settings (group *Silent Fill*): layout, refresh period, confirmation before deleting, picture previews. First version is read, copy, download, delete and add text; uploads, sharing, tag editing and live sync (SSE) come later.
- Revert: `git revert` the commit, delete `~/.config/kurokkuwa-silentfill/`.

## 2026-11-28 — Archives: a read-only folder, extraction treated as hostile input
- Choice: the browser gets an optional "site" (archive, inner folder); its entries come from the archive's listing, and the real path stays the folder holding the archive, so everything that depends on the real path keeps working. File operations that would write are refused with a message instead of being half-supported. The archive is read in a job (a large tar.gz takes time) and members open through a temporary copy that is cleaned after a day.
- Extraction assumes the archive is hostile: unsafe names dropped, no writing through links, no links or devices created, limits checked before and while writing, space checked first, a `.part` folder renamed at the end. These are tested with crafted archives (traversal, absolute names, symlinks, devices, a bomb, a header that lies about sizes, encryption).
- Passwords are never guessed or asked: the archive is reported as protected (asking for one is a possible later feature).
- Revert: Settings → Explorer → Open archives → "Use another program", or `git revert` the M8 commits.

## 2026-11-28 — The picture wall: a layer over a live scan, thumbnails cached by content identity
- Choice: the wall is a layer (like the viewer) fed by the same live scanner as the search, so pictures appear while it works. Sections and rows are computed by a pure model (`Layout`) that also answers "what is above this tile" across section headers. Thumbnails are stored as small JPEG files named by a hash of path, modification time, size and size bucket: an edited picture gets a new one, nothing needs invalidating, and the folder is trimmed oldest first. The worker asks for the screen first, then three rows ahead and two behind. JPEGs are decoded at reduced size (Pillow `draft`), the main saving on the CM4.
- The cache keeps the aspect ratio and the tile crops at draw time, so switching between square and whole pictures costs no new thumbnails.
- Not done on purpose: an always-on index. A scan per opening is simple and always right; it can be added if the wait proves annoying.
- Revert: `git revert` the M7 commits; the cache folder can be deleted at any time.

## 2026-11-28 — Favourites and tags: SQLite with migrations, keyed by path
- Choice: one SQLite file (standard library), keyed by absolute path, with numbered migrations run each in a transaction and a refusal (not an upgrade) for a file written by a newer version. The explorer updates the keys when it renames or moves, so the data follows files it touches; files changed by other programs lose their tags, which "forget missing items" tidies. Trashing keeps the data (so a restore brings the tags back); a permanent delete forgets it.
- Why not extended attributes: they do not survive FAT/exFAT cards, which are the usual home of photos on this device. Why not a file id: not stable across volumes either.
- SQLite is used from the interface thread only; worker threads get a snapshot (`excluder()`), never the connection.
- Duplicates never delete: the scan only reports; the keep-one wizard sends the others to the trash, so Ctrl+Z recovers them.
- Revert: `git revert` the M6 commits; the database file can simply be deleted (the export first, if wanted).

## 2026-11-28 — One page viewer for pictures and PDF, text kept apart
- Choice: pictures and PDF pages are both "pages" of a `PageSource`; one layer, one loader (a worker that decodes the wanted page, then its neighbours, into a small cache) and one zoom/pan model (`ViewState`, pure) serve both. Only the visible part of the picture is scaled, which keeps panning a large photo cheap on the CM4. PDF rendering is delegated to `pdftoppm` rather than a library. Text has its own reader and editor because wrapping, scrolling by row and typing have nothing in common with pan and zoom.
- The built-in viewers can be turned off (Settings → Explorer → Opening) to hand files to the system's applications: the viewers are a convenience, not a lock-in.
- Arrow keys do double duty by design (move the picture when it is larger than the screen, flip pages when not); a setting turns the flipping off.
- Revert: Settings → Explorer → Opening → "Use the built-in viewers" off, or `git revert` the M5 commits.

## 2026-11-28 — Undo only what cannot lose data
- Choice: the journal holds renames, moves and trashings, each able to check that the world has not changed (item gone, old name reused) and to say so instead of guessing. Copies are not undone, because that would mean deleting. Batch rename goes through temporary names so a shift (1→2, 2→3) cannot collide, and rolls everything back if one step fails.
- Why a list for the trash instead of a pane layout: the toolkit's list layer already gives navigation, trackball and shortcut help; a preview pane for the trash can follow when it proves wanted.
- Revert: `git revert` the M4 commits.

## 2026-11-28 — Searches and type views are one thing: a results list
- Choice: a search and "every picture" are the same mechanism, a `ScanSource` worker feeding a `Results` list that replaces the folder's listing in a pane. Everything that works on a list (selection, copy, preview, sorting, filter) works on it without special cases; Esc or going up leaves it. Drives come from the mount table and are ejected through `udisksctl`, falling back to `umount`; applications come from `gio mime`. Every outside command is injected so tests start nothing.
- Why not an index database now: a scan is fast enough on a card for a first version; an index belongs with tags (M6).
- Revert: `git revert` the M3 commits.

## 2026-11-28 — Wide layouts: panes as a first-class idea, options instead of one answer
- Choice: the explorer's screen is a row of panes planned from the window's width in units (`panes.py`); every list or grid is drawn inside any rectangle (`itemview.draw_pane_items`) and chooses its columns from *its own* width, so the same code serves a full-width list, a narrow pane and the parent column. Geometry is computed once (`compute_panes`) and used by both the drawing and the paging logic. The preview is a separate pane kind drawn through a skin hook with a default built on the palette, fed by a worker thread (one worker, newest request wins, cache, a delay setting).
- Four layouts are offered because I could not judge them without the device: single list, list + preview, three columns (the one I find best suited to a D-pad and a trackball) and two lists (for moving things around). `Automatic` is the default; Ctrl+Shift+L cycles through them so they can be tried in seconds. Pane proportions are a setting.
- Why not fixed breakpoints in each skin: the skins stay free of layout decisions; they only draw a row at the width they are given (the contract tests check every column combination).
- Not done: the settings and shortcut screens as two panes; previews of PDF, audio and video (M5); the folder-size option.
- Revert: set Layout to "Single list" (the previous behaviour), or `git revert` the commit.

## 2026-11-28 — File operations: safe by construction, options as settings
- Choice: every write goes to a temporary name (`.name.kurokkuwa-part`) and is renamed into place only when complete and verified (size, or a full checksum by setting); a move across volumes is copy, verify, then delete the source per file; a rename on the same volume is used when possible; nothing is overwritten without an answer (Replace for files, Merge for folders, Keep both, Skip, Cancel), with "do this for all"; one item failing never stops the others; Cancel stops between two chunks and removes the partial file. Delete asks first and goes to the freedesktop trash (restore under a free name if the place is taken); delete for good is always asked with Cancel preselected. One operation at a time (a second one is refused with a message).
- The behaviours that are matters of taste are settings (group *Files*): asking before the trash, the default answer to a clash, when the progress window shows, how moves are verified. The progress window appears after about a second by default so quick work stays quiet.
- Why a worker thread and a polled `Job`: the interface never blocks; the worker publishes a clash and waits, the UI answers from its own thread; cancelling also ends any wait.
- Not done: undo, renaming several items, the trash screen (roadmap M4); measuring folder sizes on demand as a setting (M2).
- Revert: `git revert` the commits; the actions then answer "not available yet".

## 2026-11-28 — Uncertain UX choices become settings; the trackball
- Choice 1 (method): when a UX choice is uncertain or several options are viable, implement the options as settings with a sensible default and say where to change them. Settings are declared once in a registry (group, short label, one-sentence help, named options each with a hint, basic vs advanced) and the screen is generated from it; tests enforce the conventions (`docs/SETTINGS.md`). Asked by the developer, who trusts the UX choices but wants to be able to choose.
- Choice 2 (trackball): the ball is read from its evdev device inside the apps (no grab), turned into steps by a pure engine and routed through the keymap as chords (`ball+down`…, `wheel+up`…), instead of using SDL mouse events (the pointer saturates at the screen edges and needs a lock I cannot test here) or changing the root `gamepad-keys` service (grabbing the device and re-emitting the pointer is invasive and untestable without the real ball). Defaults: on, always active, vertical moves the focus, horizontal off (it would navigate folders by accident), medium sensitivity, mild speed boost, a pause after typing. Everything else is a setting.
- Not chosen yet, left as a possible next step: system-wide per-profile trackball modes in `gamepad-keys` (scroll / arrows / media keys for third-party programs, with the layer button as modifier). The stock firmware already scrolls with Fn + ball (per the community forum, not verified on this unit).
- Research used: position vs rate control for scrolling (Zhai; Hinckley), seek-bar coarse/fine scrubbing patterns; no trackball-specific study found, hence the options and the live test screen.
- Revert: disable "Use the trackball" in Settings; to remove the code, `git revert` the commit (the nav actions keep working with keys).

## 2026-11-28 — The repository is renamed kurokkuwa-deck
- Choice: `kurokkuwa-files` becomes `kurokkuwa-deck` (the uConsole is a "cyberdeck"); it holds the toolkit and all the apps. The explorer keeps its own app name `kurokkuwa-files` (command `kurokkuwa`, config folder `~/.config/kurokkuwa-files`, migrated automatically from `~/.config/kurokkuwa-files`), the Python packages keep their names.
- Why: the repository stopped being one app when the launcher moved onto the toolkit; more apps are planned.
- Transition: `~/repos/kurokkuwa-files` stays as a symbolic link to the new folder so older scripts and other sessions keep working; remove it once nothing refers to it.
- Revert: rename the folder back and restore the previous paths in `~/.local/bin/{kurokkuwa,launcher,blackbox-view}`.

## 2026-11-28 — Translation prepared: English text as the key, JSON catalogs per package
- Choice: `tr("English text", name=value)` / `trn` / `N_`, catalogs `src/<package>/locales/<lang>.json` (`""` = fall back to English), language from `appearance.json` (`language`, automatic by default). A tool extracts the strings from the code (AST) and keeps the catalogs in sync; tests fail on drift, on lost placeholders and on bare literals or f-strings given to things that display them. French catalogs are generated but empty and not selectable yet (not a priority, asked by the developer).
- Why: no key naming to maintain, readable code, English works with no file, new strings cannot be forgotten, adding French later is filling four JSON files and adding a selector. Alternative considered: explicit keys (`menu.sort`), rejected as heavier for a solo project with the English text already acting as documentation.
- Details: units, decimal mark and day/month names are catalog entries (`formatting.py`) because `strftime` follows the system locale; menus are identified by `key=`, never by their translated title.
- Revert: `git revert` the commit; `tr()` calls return their argument, so removing the catalogs alone changes nothing visible.

## 2026-11-28 — The launcher moves onto the toolkit (kurokkuwa_launcher)
- Choice: the single-file launcher (1,070 lines) is rewritten as a package: pure modules (desktop entries, state, home grid, background apps, gamepad profiles and their editor) tested with fakes for `wlrctl` and processes, plus a thin app on `kurokkuwa_ui` (skins, layers, home views) and `kurokkuwa_core` (keymap, appearance). New skin hooks for the home screen, so each look lays the grid out its own way. The old script stays as `launcher-legacy`; `launcher` is a shim that falls back to it if the new one crashes at start.
- Why: one look for all apps, remappable keys, tested logic, and a launcher that is no longer a monolith. The fallback is there because the launcher is the only way to start apps on a console-only device and could not be tried on the real screen from the development session (checked: headless unit tests, a headless labwc session where the window appeared with the right app_id and the pid file and USR1 worked).
- Behaviour kept from the legacy launcher, including a limitation: an app is matched to a window by app_id, so two simultaneous starts can swap windows (tests keep launches one at a time). Dropped: icon shape/size and column count settings (the skin owns them), French labels.
- Improvement: capturing a key for a gamepad button now accepts Ctrl+C (the legacy capture stopped at the Ctrl press); a modifier alone is taken when released alone.
- Revert: `LAUNCHER_LEGACY=1`, or restore `~/.local/bin/launcher` from `launcher-legacy` (same file as before the change).

## 2026-11-28 — Skins: swappable and extensible looks, three packages
- Choice: screens build view models and the current *skin* (a class with palette variants, fonts, unit sizes and `paint_*` hooks) draws them; the repository is split into `kurokkuwa_core` (pure), `kurokkuwa_ui` (Pygame toolkit, skins, layers) and `kurokkuwa_files` (the app), dependencies only downward and tested. Appearance (skin, variant, scale) lives in one file shared by all apps. Built-in skins: Silkscreen (default), Phosphor, Swiss, chosen from the three design directions A, C and D of the design study; new looks by a Python class or a JSON file (palette variants of an existing skin).
- Why: the developer wants to switch between several interface styles and add new ones later, with flexibility, modularity and solid, well-organised, tested code, for every future app (launcher included). A contract test suite runs on every registered skin and variant (contrast, visible focus and selection, no overflow, glyph coverage, rendering at five sizes), so a new skin is verified without writing tests; it already caught real bugs (weak focus, labels cut to nothing).
- Fonts bundled (SIL OFL, `src/kurokkuwa_ui/fonts/`, licences included): IBM Plex Mono and Sans, Space Grotesk, Space Mono, static TTFs (variable fonts cannot pick a weight in SDL_ttf); the system fonts are the fallback.
- Not done: the glow of the Phosphor text (Pygame has no cheap text blur), letter-spacing in uppercase labels. Revert: `git revert` the skins commit(s); the previous look was a single theme table.
- Lessons: `pygame.font.Font.metrics` cannot tell whether a glyph exists (it returns the missing-glyph box's metrics): `fonts.has_glyphs` compares renderings.

## 2026-11-28 — Pygame, custom-drawn UI
- Choice: Pygame 2.1 (already installed, already used by the launcher) with an own small widget layer, instead of GTK3, Qt5 or a TUI.
- Why: the developer wants fully themable and fully adaptive components on a 5-inch screen, navigable by keys. GTK3 has no breakpoints, its widgets impose minimum sizes that overflow small screens, and GTK4/libhandy are not installed; PyQt5 here lacks QtQuick/QtMultimedia; a TUI cannot show thumbnails. Pygame costs widgets written by hand (lists, text input, dialogs), accepted.
- Revert: the pure modules (`keymap`, `listing`, `ops`) do not depend on Pygame and can serve another front end.

## 2026-11-28 — Everything remappable, actions instead of keys
- Choice: screens only receive action ids; a `Keymap` maps chords to actions per context, with user overrides in JSON (`~/.config/kurokkuwa-files/keymap.json`), conflict detection and reserved system chords.
- Why: requested by the developer ("remap everything"); keyboard shortcuts are welcome besides the gamepad; the help overlay and the remap screen are generated from the registry, so they never drift.
- Detail: the physical gamepad buttons are remapped by the launcher's profiles (`launcher-pad.json`), not here; they reach this app as keys.

## 2026-11-28 — Shortcuts on demand, not displayed everywhere
- Choice: no permanent shortcut hints; one discreet hint opens the contextual help (`?`, F1).
- Why: small screen; supported by Nielsen Norman Group guidance on accelerators and by research on on-demand overlays (ExposeHK, KeyMap); no study found that settles permanent vs on-demand display, so to be re-evaluated in use.

## 2026-11-28 — Standard library tests, no new dependency
- Choice: `unittest` (pytest is not installed); runtime dependencies are Debian packages (`python3-pygame`, `python3-pil`).
- Why: library policy (ask before adding anything); nothing to install or maintain.

## 2026-11-28 — Scale unit and size classes
- Choice: one unit = 1/160 inch (Android's dp), derived from the real density (`wlr-randr` physical size, 295 ppi on the uConsole, override `KUROKKUWA_PPI`), times the user's size setting. Size classes by width in units: compact < 600, medium < 840, expanded.
- Why: the layout must adapt to portrait, 800x480, external HDMI and a user-chosen size without any hard-coded pixel; Android's thresholds are well-tried. Default density (row 44 units, text 15 units) shows 6 rows on the uConsole; the Gruvbox theme is denser (38 units).

## 2026-11-28 — Menu items run after their menu closes
- Bug found by the first app-level test: an item run while its menu was still the top layer sent its action back to the menu instead of the browser. The menu now hands its item to the app, which runs it after removing the layer.

## 2026-11-29 — Sounds and videos play inside the explorer
- Choice: a built-in player as a viewer layer (`player_layer.py`), not a separate app. *(Superseded 2026-11-29 for the dedicated Player and Videos apps: see "Four dedicated media apps".)* Enter on a sound or video opens it over the folder's audio and video files (the playlist); Space plays or pauses, Left/Right seek, Up/Down change the volume, N/P change file, I shows details, Esc closes. Setting `viewer.player` off hands files back to the system's application.
- How: `player_engine.py` (pure) runs two ffmpeg processes from the same start time, one writing raw RGB frames already scaled to the display size, one writing 16-bit stereo PCM; a reader thread each, bounded buffers. `player_audio.py` queues the sound on one `pygame.mixer` channel. The clock is the sound actually started (exact to 0.1 s); a file without sound uses the wall clock. A seek restarts both processes (stale data is dropped by a generation number); keys only move a target, applied after 0.25 s without a key, so a held key or the ball stays smooth.
- Why: decoding ourselves keeps one interface (keys, ball, skins, French) and no extra window or program; ffmpeg and pygame are already dependencies; separate processes keep a damaged file from hanging the interface.
- Limits (untested on the device: the developer's machine has no way to listen): sound/picture sync was checked by tests with a fake clock and a real ffmpeg, not by ear; software decoding of large videos on the CM4 may stutter, hence the settings *Video picture size* (480 to 1280 px wide) and *Video frame rate* (15, 24, 30); no hardware decoding yet; no resume position, no subtitles, no audio track choice.
- Revert: Settings → Playback → "Play audio and video here" off, or `git revert` the commit.
- Crackle fix (2026-11-29): `pygame.mixer` device buffer 4096 samples by default (was 1024, 23 ms), setting `viewer.audio_buffer`; ffmpeg children run at nice 10; video scaling uses `fast_bilinear`. Reason: software decoding keeps all four CM4 cores busy and a late audio thread underruns the device buffer. Cost: ~70 ms more latency on pause/volume. Untested by ear.
- Background music (2026-11-29): `B` in the player detaches the audio-only PlayerLayer; `App.background` ticks it (autoplay next), shows it in the footer and routes the global `media.*` actions (browser context). Explicit key, not Esc, so Esc keeps its meaning. Sounds only; opening another player replaces it; quitting stops it.
- Shared mixer (2026-11-29): each `MixerSink` takes its own mixer channel and the mixer is closed only by the last sink; the pump thread ends quietly on `pygame.error`. Reason: a player opened over the background music closed the mixer under itself.
- Shortcuts (2026-11-29): player and image viewer bottom bars show only `? shortcuts`; player bars follow setting `viewer.player_bars` (auto/always/never), `f` overrides.
- Window class (2026-11-29): `Running.start` strips `SDL_VIDEO_WAYLAND_WMCLASS`/`SDL_VIDEO_X11_WMCLASS` from the child environment; the launcher sets them for itself in `open_window()` and children inherited `launcher-ui`, so Ctrl+O did not minimise them and the window matching skipped them.
- Action menu (2026-11-29): two levels (sections from `action_groups.py`, then the actions), `MenuLayer(back=…)` for submenus; a test fails if an action has no section.
- Battery (2026-11-29): the launcher footer (bottom right, in place of the app count) and the other status bars show the charge from the `batt` command (`batt --json`, estimated from the voltage, cached 5 s, refreshed in a thread), with ` +` while charging; fallback to the system gauge when `batt` is missing. Reason: the uConsole's power chip gauge over-reads by about 70 points (device cut out at 76 %). Revert: restore `kurokkuwa_core/status.py` to read `capacity` only.
- Resume playback (2026-11-29): a sound or video of 2 minutes or more starts again 3 s before where it was left (setting `playback.resume`, on by default; `playback_progress.py`, `~/.config/kurokkuwa/playback-progress.json`, last 50 files, matched by path and length). A place under 10 s or past 95 % is forgotten. Saved on close, on a track change and every 10 s while playing (the device may lose power). Same rule as the Android app. Later it moves into the shared `progress` table (MEDIA-APPS.md section 4). Revert: `git revert` the commit; delete the JSON file.
- Gallery cursor while pictures arrive (2026-11-29): a cursor on the first picture stays on the first when newer ones are delivered in front of it (the folder scan comes in waves); a moved cursor or a grouping change keeps the same picture. Found by a flaky test (`test_gallery_app`, 8 failures in 15 runs before, 0 in 15 after); test fixtures now use fixed dates. Revert: `git revert`.
- Loading indicator (2026-11-29): the gallery shows what is still loading, as text in the top bar ("searching…", then "loading 10 / 40") and a thin line under it (`Skin.paint_load_line`: filled to the fraction, a sweeping dash while the total is unknown). `ThumbWorker.progress()` gives (ready, wanted); `GalleryLayer.loading` is the state, also usable by tests to wait for the end. Next: the same line for the explorer's thumbnails and the media apps. Revert: `git revert`.
- Media index (2026-11-29, steps B1a/B1b): `kurokkuwa_media.index.MediaIndex` (SQLite, WAL, numbered migrations, refuses a newer file) at `~/.local/share/kurokkuwa/media.db` (`$KUROKKUWA_DATA_ROOT` for trials); the places of comics (page, count) and of sounds/videos (second, length) are one `progress` table written through `ProgressStore` (memory first, at most one write every 10 s, flushed on close). The old `reading-progress.json` and `playback-progress.json` are imported once (flag in the `meta` table) and left untouched. `App.data_dir` is `<shared_dir>/data` when a test gives a `shared_dir`. The `PROGRESS_KEEP` cap of the JSON files is gone (a row is a few bytes; only files left midway are kept). Revert: `git revert` the commits; the JSON files are still there.
- Redraw after loading (2026-11-29): the loop redraws only while a layer says `live` before drawing, so a picture, a thumbnail or a preview that arrived right after a frame showing "Loading…" stayed blank until a key press. The image viewer, the gallery wall and the explorer preview now ask for one more frame when the last frame drawn was incomplete (`_drew_blank`, `_drew_incomplete`, `_drew_loading_preview`); tests simulate the race. Revert: `git revert`.
- Window classes (2026-11-29): the launcher follows each app by its window class; the Gallery and Comics entries, which start the explorer, shared `kurokkuwa-files`, so an explorer kept in the background was taken for the Gallery and brought to the front. They now have their own (`kurokkuwa-gallery`, `kurokkuwa-comics`; a picker `kurokkuwa-picker`) through `--wm-class` / `--title` and the `--gallery` / `--pick` defaults. Revert: `git revert`.
- Folders to scan (2026-11-29): each medium has a list of chosen folders (the `roots` of the media index, `kurokkuwa_media.folders.LibraryFolders`), edited on a checklist (`folders_layer`: Enter checks or unchecks, the last row adds a folder through the explorer in pick mode, `PickWaitLayer`). A default (`~/Pictures`, `~/Comics`, `~/Music`, `~/Videos`) is added once; an emptied list stays empty; an unplugged card stays chosen and is shown "not found". The Gallery entry (`kurokkuwa-files --gallery`) shows the wall over those folders and the menu button (Y, Tab) opens the list; in the explorer Ctrl+G still shows the current folder and Tab keeps its old job (`own_menu`). The same layer will serve Comics, Player and Videos with their own kind. Revert: `git revert`.
- Gamepad profile migration (2026-11-29): `~/.config/launcher-pad.json` saved before L, R, Select and Start had roles replaced the whole default profile, so Start did nothing. The file now carries a `version`; a file without one (or older) gets the default binding of the buttons it never had, once, and is saved; what the user set stays, and a button unbound after that stays unbound. Revert: `git revert`; the old file is only rewritten with the extra buttons.
- Parallel page loading, retry and go to page (2026-11-29): `PageLoader` takes `workers` (a source that waits on a network asks for two or more; a page being loaded is never started twice; a source that raises gives an error page instead of ending the worker) and `forget(i)`; the viewers get `viewer.retry` (key T) and `ComicViewerLayer.go_to_page`. Needed by EH's reader, which becomes the comic reader over a network page source. Revert: `git revert`.
- Flags (2026-11-29): `kurokkuwa_ui.flags` draws 23 small national flags itself (the bundled fonts have no flag characters), cached, plus a neutral label for what has no flag; `RowView.flag` (a country code, a label code, or `-` to keep the room) shows one at the end of a list row. `itemview.paint_row` lets the skin lay its row out in what is left and carries the row's background and hairline under the flag by reading them back from the row, so every skin (JSON ones included) works without knowing about flags. Revert: `git revert`.
- Flags in the skins' manner (2026-11-29): flags were too big and too loud. `FlagStyle` (per skin: size as a share of the row, saturation, tint toward the skin's ink, corner radius, fade into the background on rows not under the cursor, edge in the line colour) makes them discreet and part of the design: monochrome-tinted and square in Phosphor (so amber and cyan flags follow the variant), softened and slightly rounded in Swiss and Silkscreen; under the cursor a flag shows in its own colours. The label for languages with no flag is a muted plate in the same manner. Skins declared in JSON inherit the default style. Revert: `git revert`.
- Flag column (2026-11-29): a list with flags gives its column heads and its rows the same, narrower width (`itemview.flag_strip`), so the size and date columns stay under their titles; the flags sit in a strip of their own at the right end. A first version narrowed only the rows and misaligned the columns. Revert: `git revert`.
- 2026-11-29 — Menus and the preview pane, shared. (1) The Actions menu is `kurokkuwa_ui.actionmenu`: a short list of sections, then the actions of the chosen section (Esc goes back), then the app's own entries; an app declares its groups (`place_in_groups`, an action no group lists lands in "More", a test keeps that empty). The explorer and EH use it: a flat menu of every action is a dumping ground. (2) The preview pane (`Skin.paint_preview`) can wrap the title (`title_lines`), the subtitle (`subtitle_lines`) and the text lines (`text_lines`), and with `fill` the picture takes the room between the title and facts packed at the bottom (the picture keeps two fifths of the height, text gives way first); `text_all` + `text_hint` show the text whole or replace it by a short hint. `Painter.wrap` breaks text at spaces and cuts text without spaces (Japanese). `Painter.image(..., fill=True)` fits a picture to the rectangle (the default still fits a square of the smaller side, which kept a portrait cover small). Defaults are unchanged for the explorer. (3) Fix: the scaled-picture cache keyed on `id(img)` without keeping the picture, so a reused id could show another picture; the entry now holds the picture. Revert: `git revert`.
- 2026-11-29 — Smooth reading. (1) Page turns (one and two pages) slide along one line and the strips glide, so nothing jumps; `comics.smooth_turn`, `comics.smooth_scroll`, `comics.smooth_speed` (quick 0.18 s, normal 0.3 s, slow 0.5 s), all on by default. (2) The viewer knows where the reading place *is* at once (page, progress, `go_to_page`) and what is *shown* trails it by a `Glide` (`glide.py`): a critically damped spring in closed form, independent of the frame rate. A key pressed while it moves adds its distance and keeps the speed, so keys repeating 22 times a second carry the motion on without a jump (tests: the picture is the same just before and just after each press, and its speed changes gradually); a push the other way brakes. A far jump (`go_to_page`, a turn more than 3 pages ahead of what is shown) is not animated. (3) A page turn is a camera on a line of pages: page j is (j - camera) windows away, the leaving page slides away as it was (`_left` keeps its zoom and pan), a turn waits for a page that is not loaded (the old one stays; after 0.6 s the loading screen) and goes on from where it stopped. (4) What dropped frames was scaling, not drawing: a whole page takes about a tenth of a second here and Pygame's `smoothscale` keeps the GIL, so it is done by `Prescaler` (Pillow releases the GIL) on a thread: the page beyond the ones in view, and the neighbours of the page read, are scaled while nothing is asked of the window's thread; until a picture is ready, a quick scaling of only what shows is used while moving, and the loop keeps drawing (`live`) to swap the smooth one in (never forever: a failed or stopped request is not awaited). `Surface.convert()` (13 ms a page) is no longer called on those paths: a blit of what shows costs under 2 ms more. Strip pages are one pixel longer than their length so two pages never leave a dark line. (5) The loops draw at 60 frames a second only while a layer is `animating` (`kurokkuwa_ui.framerate`), 30 otherwise; the glide's time step is capped at 50 ms so a slow frame slows the motion instead of making it leap. Measured on the uConsole with 1600x2400 pages, paced at 60 fps: worst frame about 10 ms (budget 16.7), against 110 to 180 ms before. Revert: the three settings off gives the old behaviour exactly; `git revert` for the code.
- 2026-11-29 — Comics open full screen: the title and help bars are hidden when a comic opens (`comics.fullscreen`, on by default, section Pages), F brings them back and hides them again (the existing `viewer.fullscreen`, "Hide the bars"); changing the layout keeps them as the reader left them. The EH reader inherits it. The picture viewer for single images keeps its bars (the setting is Comics only). Revert: turn the setting off.
- Battery (2026-12-04): `batt` now reports usable charge (0 % = the clean shutdown), measured after a loose battery module was fixed; the chip gauge is still not used because it does not reach zero. Replaces the 70-point over-read noted on 2026-11-29.

## 2026-12-04 — Gamepad mapping per console and per window
- Owner: two homes on two consoles broke each other's buttons, and the launcher's keys acted in programs that had asked for none (a right click in Firefox did something else too).
- Cause: one global mapping file, writable by anyone, applied whatever console was on screen; L and R keys added to the clicks of every app.
- Choice: each home publishes its own console's state (`PadPublisher`, `$XDG_RUNTIME_DIR/kurokkuwa-pad/vt<N>.json`); `gamepad-keys` follows the active console. Windows fall into families (`pad.family_of`): kurokkuwa, terminal, other; only the launcher and kurokkuwa apps get L, R, Select, Start. The compositor says which window is in front. Pid and registry files are per console.
- Transition: `write_map` / `legacy_pid` feed the previous service until the new one is installed; remove them afterwards.
- Back out: `git revert` here and in pi-config, restore `launcher-pad.json.v3.bak`, reinstall the service.
- 2026-12-04 — A long B is Ctrl+Esc in kurokkuwa apps by default (profile version 6; owner's choice over an unassigned action). Cost: a short B acts on release and no longer repeats there. A version 5 file only gains that press, where B is still Esc and has no long press (`pad_migrate.add_defaults`). Back out: `git revert`, restore `launcher-pad.json.v5.bak`.
- 2026-12-04 — A bar of sections is part of every skin (`kurokkuwa_ui/skin_tabs.py`: `tabs_h`, `paint_tabs`), first used by EH; it shares the width equally when the names do not fit. Back out: `git revert`.
- 2026-12-04 — The menu button opens the app's own Actions menu only on its main screen. A screen above it offers what it declares (`menu_sections`, only what is possible now) and nothing otherwise: before, such screens showed the whole app's menu, whose entries did nothing there. `own_menu` is gone (the picture wall now lists "folders" in its menu). A guard test refuses a new screen that declares nothing without being listed. The launcher's menu is now called "Actions". Back out: `git revert`.
- 2026-12-04 — The main screens' Actions menus list only what can be done now: the explorer (`kurokkuwa_files/availability.py`), Silent Fill (now in sections, `menu.py`), the launcher (no recent apps when nothing runs, no moving or hiding its own tiles, no "reset the order" with nothing to reset); Comics already did. The owner's choice: hidden, not greyed. Shortcuts keep working and say why. Back out: `git revert`.
- 2026-12-04 — Menus and settings look different: every `MenuLayer` is a drawer at one side over a barely veiled screen (`general.menu_side`, right by default), the settings take the whole window; dialogs stay centred (`kurokkuwa_ui/skin_panels.py`). The two columns of the settings page are left for the reorganisation of the settings. Back out: `git revert`.
- 2026-12-04 — Actions menu or settings: the menu acts on what is on screen, the settings hold what persists. Every Actions menu ends with the single entry "Settings…"; look, interface size and shortcuts are rows of Interface, and the launcher's gamepad and order reset, the Comics folders (still in the menu while the shelf is empty), Silent Fill's server and sign out, and the Files export, import, tidy and left-out folders moved there; duplicates went to a "Tools" section. The settings page has two columns (one in a narrow window), the running app's groups first (`settings_groups`), and shows an action row only where `settings_actions()` can run it. Shortcuts are unchanged. Back out: `git revert`.
