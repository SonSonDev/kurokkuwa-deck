# Product specification

Reference: the Android app's `docs/SPEC.md` (sonsondev/zettai-explorer). Statuses: `done`, `next`, `planned`.

## Trackball and wheel (`done` in the explorer and the launcher; media and image viewers will use it when they exist)
The uConsole has no mouse; its trackball is read directly from its input device (`TrackballReader`, found by capabilities,
never grabbed: the pointer, the clicks and the gamepad service are untouched) and turned into **steps** by a pure engine
(`zettai_core/trackball.py`). A step is a chord (`ball+down`, `ball+scrollup`, `ball+pagedown`, `ball+left`…) resolved through the
keymap like any key, so it is remappable, depends on the context (in a list it moves the focus; a future media viewer binds
`ball+left/right` to seeking) and can be bound in the shortcut editor. The mouse wheel, and the firmware's **Fn + ball** scroll
mode (not verified on this unit), arrive as `wheel+up/down` and scroll the view in the apps (`nav.scroll_up/down`: the view moves,
the selection only when it would leave the view); `Ctrl+wheel` is free for zoom.
Settings (Settings → Trackball; defaults in bold):
- **Use the trackball**: **on** / off.
- **Active**: **always** / while Shift, Ctrl or Alt is held (avoids accidental moves).
- **Rolling up and down**: **move the focus** / scroll the view / turn pages / nothing.
- **Rolling left and right**: **nothing** (safe: Left/Right mean parent/open in lists) / move the focus (useful in grids).
- **Sensitivity**: very low / low / **medium** / high / very high (counts per step: 90, 60, 40, 26, 16).
- **Speed boost**: none / **mild** / strong (a fast flick moves further; slow rolling stays precise).
- **Reverse the direction**: on / **off**. **Follow one direction at a time**: **on** / off (a slightly diagonal roll stays straight).
- Advanced: dead zone (**6** counts), pause after typing (**300** ms: a thumb brushing the ball while typing does nothing), end of a roll (**250** ms).
- **Test the trackball…**: a live screen (device, counts, speed, state, steps produced) to tune the settings by feel on the device.
Not done: the 5 levels were chosen blind (counts per roll are unknown until tried: use the test screen); system-wide
behaviour in other programs (scroll mode, media keys per profile) would be a change to the `gamepad-keys` service, see `DECISIONS.md`.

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
- **Reserved chords** (used by the launcher's labwc: Ctrl+Alt+H, Alt+F4, Ctrl+Alt+Q, Ctrl+Alt+F1..F6) cannot be bound.
- **Storage**: `~/.config/zettai-explorer/keymap.json` (`{"version": 1, "bindings": {action_id: [chords]}}`, only the overrides). Atomic write; a damaged file is reported and left untouched; actions unknown to this version are kept on save. The file can be edited by hand.
- **Remap screen** (`done`, Ctrl+K or the actions menu): every action grouped by context with its keys (customised ones in the accent colour). Enter then press the new key replaces the keys, `A` adds one, Delete removes, `R` restores the default, Ctrl+Shift+R restores all; a key already used in the same context is asked first (Enter takes it, Esc cancels). Esc cancels a capture, so Esc itself can only be bound by editing the JSON. The file is written after every change. *Not done yet*: search by name, import/export.
- **Recovery**: `zettai --default-keys` ignores the saved keymap for that run and never overwrites it, in case a remap made the app unusable.
- **Help overlay** (`done`, `?` or F1): the shortcuts of the current context (own actions first, then inherited), always in sync with the keymap; the footer shows the key currently bound to it.

## Layouts and preview (`done`)
The explorer uses the width: **Single list**, **List and preview**, **Three columns** (parent | list | preview: Left goes up, Right goes in, the next level is always visible) or **Two lists** (two folders side by side; Ctrl+Tab switches, Shift+F5 / Shift+F6 copy or move to the other one). `Automatic` picks one by the window's width (one pane when narrow, list and preview on the uConsole in landscape, three columns on a very wide screen); a forced layout that does not fit falls back to a narrower one. Ctrl+Shift+L cycles through them. Each pane chooses its columns by its own width (two-line rows when narrow, size and date, then type). The preview shows a text excerpt, a picture thumbnail with its dimensions, the content of a folder, or the facts about a file; it waits a moment after the selection stops moving (setting) and is computed off the UI thread.

## Moving around (`done`)
**Go to** (Ctrl+L): type a path, `~` and relative paths work, Tab completes. **Places** (Ctrl+P): home, usual folders, trash, the computer, and mounted drives with their free space; `E` ejects a drive. **Search** (Ctrl+F or `/`): a name or a pattern (`*.jpg`) below the current folder; results appear while it scans and Esc returns. **Filter** (Ctrl+Shift+F): hides what does not match, live. **Every file of a type** (Ctrl+Shift+K). **Open** (Enter) uses the default application, **Open with** (Shift+Enter) lists the applications registered for the type.

## Trash, batch work and undo (`done`)
**Trash** (Ctrl+Shift+Delete, or the Trash place): the items with their origin, size and date; Enter restores, Delete deletes for good, Shift+Delete empties, each after a question (emptying can be set not to ask). It can delete items older than 30 or 90 days when it opens. **Rename several** (F2 on a selection): a numbering pattern (`Holiday-{n:03}`, `{name}`, `{ext}`, `{date}`), find and replace (`IMG=>Holiday`), or case; the first new name shows while typing and clashes are refused. **Undo** (Ctrl+Z) takes back the last renames, moves and trashings (20 by default). **Zip** (Ctrl+Shift+Z) compresses the selection next to it. **Make a CBZ comic** (Ctrl+Shift+B, Actions → Archives): pictures, or folders of pictures, become a stored zip `.cbz` next to them in reading order (numbers compared as numbers; only pictures go in; several folders keep their names as prefixes); a single .zip, .rar, .7z, .cbr or .cb7 is converted the same way as in Comics (a new .cbz beside it, the original stays).

## Viewers (`done`)
Enter on a picture opens the **picture viewer** over the folder's pictures: arrows move the picture when it is larger than the screen and otherwise flip to the next or previous one, `+`/`-` zoom (Ctrl+wheel too), `0` whole picture, `W` fit the width, `1` actual size, `R` rotate, `I` details, `F` hide the bars, Page Down/Up change picture, Esc closes. A **PDF** opens the same way, a page at a time, fitted to the width; moving past the bottom goes to the next page. A **comic book** (`.cbz`, `.cbr`, `.cb7`) opens like a PDF, from the page where you stopped last time; Settings → Viewer chooses the layout (one page, two pages, a vertical strip, a horizontal strip), the page size, the reading direction (left to right or manga), whether the first page is alone in two-page layout, and whether to resume. While reading, `L` changes the layout, `D` the direction and `C` the pairing of the two pages (changes are saved as settings). `P` opens **all the pages** as a grid of thumbnails (Enter reads from the focused page; Space selects, Ctrl+A all, Ctrl+I inverts, `E` selects to the end, `+`/`-` change the thumbnail size, Settings → Comics → Size of the page grid); on a `.cbz`, Delete removes the selected pages (or the focused one) from the file after a confirmation, keeping a copy first (Settings → Comics library: confirmation, copy, how long copies are kept). `.cbr` and `.cb7` cannot be edited: the grid only navigates. The reader then carries on from the page it was on, or the one before if that one went. In the strips the arrows scroll (by a share of the window, of the first page on screen or of the middle page, Settings → Viewer: base, arrow step, Page Down step), Page Down/Up move by a screen and `+`/`-` zoom; Left/Right go page by page in the vertical strip. In the list, the preview pane shows the cover (first page) with the page count and the `ComicInfo.xml` facts. `zettai-explorer FILE` opens a file straight in its viewer over its folder. Text files open in a **reader** (Markdown is rendered); `W` toggles wrapping and `E` or `F4` edits small files (Ctrl+S saves, Ctrl+Z undoes, Esc closes and asks if unsaved). Settings → Viewer can hand everything to the system's applications instead.

## Organisation (`done`)
**Favourites** (Ctrl+D; Alt+F shows them, also in Places), **tags** (Alt+T: `holiday -draft`; Alt+G lists the tags; `#holiday` in the search), **folders left out** of searches and duplicate scans (Alt+X in a folder; "Folders left out" in the actions menu restores them), **duplicates** (Ctrl+Shift+U: scans the folder and below, then one group at a time: keep a chosen copy, or the oldest or newest; the rest goes to the trash and can be undone). The data lives in one small database file and follows the files when they are renamed or moved from the explorer; "Export" and "Import" in the actions menu make a backup as JSON.

## Picture wall (`done`)
Ctrl+G shows every picture in the folder and below as a wall of thumbnails, newest first, divided into days (G: months, folders, or none). Arrows move, Space selects, Enter opens the picture in the viewer, + and - change the thumbnail size, `[` and `]` jump between sections, Ctrl+D marks a favourite, Alt+T tags, F5 and F6 copy or move to a folder. Thumbnails are saved in a cache so the second visit is instant; Settings → Gallery sets its size limit and can empty it.

## Archives (`done`)
Enter on a zip, tar (gz, bz2, xz) or 7z file opens it like a folder you cannot change; every layout works, and Enter on a file inside unpacks a temporary copy and opens it. **Ctrl+E** extracts an archive next to itself into a new folder named after it, or, from inside, the selected items. Password-protected archives are reported, not guessed; archives that look like decompression bombs or try to write outside their folder are refused. Settings: whether Enter looks inside or uses another program, and the largest size an archive may unpack to.

## S — Silent Fill client (`zettai_silentfill`, `done` for the first version)
- First run asks for the server address (a full address with the secret path is accepted: only the origin is kept), then the passphrase (masked). The session token is kept between runs; when it ends, the passphrase is asked again. Wrong passphrase and lockout delays are reported.
- List (newest first, pinned marked `*`) with a preview pane on wide windows (Settings → Silent Fill → Layout): texts in full, links with their site, files with type/size/dates, picture thumbnails and the first lines of text files, fetched after a short pause and cached.
- Enter copies a text or a link (clipboard through `wl-copy` in a Wayland session, `xclip` only in a plain X session: xclip under Wayland starts Xwayland, which hung and froze the device; a tool that does not answer within 2 s is stopped and the reason is shown) and downloads a file into `~/Downloads`; `Ctrl+O` opens a link in the browser; `Ctrl+U` uploads a file (type its path, `~` and Tab completion work; sent in the server's 20 MiB chunks with the progress in the footer, resumed after a network drop, `Esc` cancels and removes what the server had; one at a time; the lifetime is the server's default), `Ctrl+N` / `Ctrl+V` add a text, a link or the clipboard; `Delete` deletes after asking; `Ctrl+F` searches on the server; `[` / `]` change the filter (all, files, texts, links, pinned); `Ctrl+G` filters by tag; `F5` refreshes; `Ctrl+Shift+S` changes the server (the old session is dropped), `Ctrl+Shift+Q` signs out. `?` lists every shortcut; everything is remappable.
- Settings: layout, refresh period (never / 30 s / 1 min / 5 min), ask before deleting, picture previews.
- Not yet: sharing links, editing tags, pinning, live sync, full-size picture viewer, French texts.

## C — Comics library (`zettai_comics`, `done`; run `comics`, `comics FILE`; proposal and revisions in `COMICS-LIBRARY.md`)
- **Menu and shelf**: from 640 units wide a **menu of views on the left** (Continue reading, Library, Collections, Tags, Recent, Favourites) holds the focus first; up and down choose a view and the grid beside it previews it. **A or right enters the grid; only B or Escape leaves it** (left never does, so nobody enters or leaves by accident). On a narrower window there is no menu on screen and `V` cycles the views. « Continue reading » lists what was started and not finished, the latest first (it resumes at once), and is no longer a row above the library. Covers show progress as a bar, a tick when finished, a drawn star for a favourite, sized by Settings → Comics library or `+`/`-`; the page counts and covers arrive while the chosen folders are scanned. A slim top bar. No series is guessed: the owner groups with tags such as `serie:berserk`.
- **Reading**: Enter opens the comic's sheet (cover, facts, tags, Read / Continue / Start over / Mark / Tags / Favourite / Add to a collection / All the pages / Show in the explorer), Space reads at once, and so does the continue row; Settings can skip the sheet. Page removal (`P` in the reader) is in `COMICS-PAGE-REMOVAL.md`.
- **Organise**: `S` selects (`Ctrl+A` all), then `T` tags (a checklist of the existing tags, « some of them » for a mixed selection, a new tag in two steps), `Ctrl+D` favourite, `A` add to a collection, `M` mark read. `G` shows only comics with given tags (`artist:*` any artist, a minus negates). The Tags view lists namespaces, then tags with their comics and a « No … » row; `F2` renames, `Alt+M` merges, `Delete` deletes, `C` cycles the namespace colour. Collections keep a manual order (`R` carries a comic: arrows, A drops, B puts back).
- **Menu**: the Actions menu lists only what has an effect now (`availability.py`); the shortcuts help lists everything. Everything is reachable by buttons; the keyboard is needed only for names.
- **Data**: the index (`media.db`, the scan) is a cache; tags, favourites, colours and collections are the owner's (`library.db`, shared with the explorer) and a rescan never touches them. Every comic goes through a `Gate` (the vault's door).

## Editing (`done`)
**F4** on a picture opens the picture editor (also E in the viewer): a list of tools beside the picture. Up and Down choose a tool, Left and Right change its value, Enter applies; Crop and Hide a zone open a window you move with the arrows, resize with + and -, reshape with A. Ctrl+Z and Ctrl+Y undo and redo, Ctrl+S saves a copy with a descriptive name; the original is never changed. "Remove the location" deletes the GPS position from the copy. **F4** on a video opens the video editor: start, end, sound, size, speed, or an animated GIF; "Make a copy" runs ffmpeg with progress and can be cancelled.

## Language (`done`)
Every message of the explorer, the launcher and the shared toolkit is translated into French (about a thousand strings); a test fails if a new string is left untranslated (`python3 tools/i18n.py missing fr`). Settings → General → Language chooses Automatic (the system's language), English or Français, and applies at once in every Zettai app; the older value in the appearance file still counts when the setting is Automatic.

## L — Launcher (`zettai_launcher`, `done`, replaces the single-file launcher)
- Same job as before: the home screen of the labwc session; apps start in their own process group, stay in the background (limit 2/3/4/6/8, default 4; the least recent is closed), are followed through `wlrctl`; Ctrl+Alt+H (compositor) returns home; launcher-kill and launcher-home keep working (`launcher-running.json`, `launcher-main.pid`, USR1).
- Built on the toolkit: shared skin and size (same files as every Zettai app), remappable keys (`~/.config/zettai-launcher/keymap.json`), contextual help (`?`), Appearance menu (Ctrl+T), skin-specific home layouts (matrix / menu / clock panel + big type).
- Keys (gamepad defaults in brackets): arrows move, Enter [A] opens or resumes, Tab [X] / S settings menu, R / Ctrl+C [Y] recent apps (Enter resume, Tab close, last row closes all), H hides, M moves the icon, G gamepad setup, Alt+←/→ [L/R] previous / next colours.
- Hidden apps: « Hidden » entry (before « Quit ») lists apps hidden by default (`hide =` in `launcher.conf`), hidden by the user or whose command is missing (hidden automatically); Enter opens one, Tab restores it. An app that exits without ever showing a window triggers a notice: H hides it.
- Quitting: Ctrl+Q, Alt+F4 / window close and the « Quit » entry first ask « Leave the launcher? » (focus on Stay); a second close request while asking quits at once (compositor shutdown). Setting Launcher → Ask before quitting (default on). The reason still goes to `launcher.log` (`launcher quit: …`). SDL turns a `SIGTERM` into the same close request, so a first `kill` asks the question and a second one quits (`SIGKILL` always works; no system script signals the launcher).
- Gamepad: profiles per context (launcher / zettai apps / terminal / other apps / one app), following the window in front and published for this home's console only; L, R, Select and Start are given to the launcher and zettai apps only; edited in a list (each button alone and with the layer button), with presets and key capture. The mapping follows the window in front; emulators (`raw =`) free the buttons.
- Files unchanged: `~/.config/launcher.conf`, `launcher-state.json` (appearance keys ignored but kept), `launcher-pad.json`.
- Safety: `~/.local/bin/launcher` falls back to `launcher-legacy` (the previous launcher) if the new one crashes within 5 s; `LAUNCHER_LEGACY=1` forces the old one.
- Not carried over: icon shapes and sizes (the skin decides; UI size is Ctrl+= / Ctrl+-), a fixed number of columns, the French labels (UI strings are English for now; i18n planned).

## Phase 1 — core
- **F1 Folder explorer** (`done` except the items below): list and grid views, natural sort by name/size/date/kind with a sort menu, folders first, hidden files, history, parent, cursor remembered per folder, empty and unreadable folder states, scrolling and paging. In list view Left/Right go to the parent / into the folder (D-pad), in grid view they move. Choices (view, hidden, sort) are saved in `~/.config/zettai-explorer/settings.json`; the header shows the clock and battery. *Not done yet*: go to path, type shortcuts (Images, Videos, …), storage switcher (SD, USB).
- **Look** (`done`): Appearance menu (Ctrl+T) lists every skin and variant, Ctrl+Shift+T cycles the variants, interface size Ctrl+= / Ctrl+- (60 to 200 %); stored in `~/.config/zettai/appearance.json`. One unit scale from the real pixel density (read from `wlr-randr`, or `ZETTAI_PPI`) and Android-style size classes (compact < 600 units, medium < 840, expanded): compact rows show name and details on two lines, wider windows show columns.
- **F2 Selection and operations** (`done`: copy, cut, paste, rename, new folder and file, copy path, properties; see ROADMAP M1; selection `done`: toggle with Space, Shift+arrows for a range, all, none, invert, count in the header; operations `done`, M1 and M4): copy, cut, paste, rename (several at once), new folder/file, properties, copy path. Copies and moves run in a worker thread with progress, never overwrite silently, verify before deleting a source.
- **F3 Trash** (`done`, M4): delete asks first and moves to the freedesktop trash (`~/.local/share/Trash`); a Trash screen restores or empties.
- **F4 Image viewer** (`done`, M5; PDF pages are in-app, videos and sounds still open in another program): fit/zoom/pan, next/previous in the folder, rotate, details; GIF. Videos and PDFs open with VLC and Evince at first; PDF pages and video frames in-app later.
- **F6a Search** (`done`, M3 and M6): by name, then `#tag` once tags exist.
- **Open with** (`done`, M3): default application by type, or choose one.

## Later phases
- **Phase 2 — organisation**: favourites, tags, sort rules, excluded folders, duplicates, export/import of the data (JSON).
- **Phase 3 — gallery**: photos and videos by date, folder or collection; thumbnail cache on disk.
- **Phase 4 — archives**: browse, extract, zip (`zip`, `7z`, `tar.*`).
- **Phase 5 — editing**: image (crop, rotate, resize, light/colour, filters, hide a zone, remove location), video trim.
- Text viewer/editor, Markdown viewer, storage clean-up, picture batch: ported from the Android spec when needed.
