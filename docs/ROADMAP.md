# Roadmap

Where Kurokkuwa Deck is going, in order, and why. `SPEC.md` describes behaviour feature by feature; this file orders the work.
Status: **done**, **in progress**, **next**, **planned**. Updated at the end of each milestone (the milestone's last commit).

## 0. Ground rules for every milestone
- **Device first**: 1280x720 landscape but adaptive (portrait, 800x480, HDMI); keys, gamepad and trackball only, no pointer; shortcuts
  listed on demand (`?`), everything remappable. Details: `~/docs/ETAT-INTERFACES.md`.
- **Use the width.** The screen is wide and short (696 x 391 units): lists are tall-limited (about 8 rows) but the width is
  free. Rows already show columns; from M2 the explorer shows *panes* (parent | list | preview, or two lists), and every new
  screen is designed for width first, with a single-pane fallback for compact windows (portrait).
- **Options over guesses**: when a choice cannot be judged without the device, ship the viable options as settings
  (declared in the registry, organised and readable: `SETTINGS.md`). Each milestone lists the settings it adds.
- **Safe with data**: nothing overwritten silently, copies verified before a source is removed, deletes go to the trash first.
- **Definition of done** (every milestone): unit tests (temp folders only), the contract tests for any new skin hook, headless
  screenshots at four sizes for every skin looked at (`tools/shots.py`), French catalogs in sync (`tools/i18n.py check`),
  settings declared, docs (SPEC, ARCHITECTURE, DECISIONS) updated, committed in small steps.
- **Validation only the owner can do** is listed per milestone ("Try on the device"): feel (speed, density), layout defaults,
  real SD/USB behaviour. Defaults are chosen blind and are meant to be changed.

## 1. Done
| | |
|---|---|
| Toolkit | skins (Silkscreen, Phosphor, Swiss) with variants and JSON skins, contract tests, size classes, fonts, layers, item and home views, charts/stats (another session) |
| Core | actions + remappable keymap (ball and wheel chords too), appearance, **settings registry and screen**, translation (English text as key, French catalogs prepared), trackball engine and reader |
| Apps | explorer (browse list/grid, sort, history, hidden files, selection, help, menus, shortcut editor, settings), launcher (grid per skin, background apps, hidden apps, gamepad editor) |
| Files | **file operations** (copy/move with conflicts asked, temp-name writes, verification, progress, cancel; rename, create, delete) and the **freedesktop trash** (trash, list, restore, purge, per-volume), 44 safety tests |
| Dialogs | text field (selection, word moves), text input dialog, choice dialog, compact dialog frame |
| Explorer operations | copy / cut / paste with progress and name-clash dialogs, rename, new folder/file, trash, delete for good, copy path, properties (M1) |

| Silent Fill client | `kurokkuwa_silentfill`: sign-in, list with preview, search, filters, tags, copy, download, add text, delete (first version, 2026-11-28) |

## 2. Milestones

### M1 — Operations in the explorer *(done)*
Make everything above usable from the keys.
- **Job runner** (worker thread, progress snapshot, conflict questions answered from the UI, cancel) and its layers: a progress
  layer (bar, current file, counts, speed, Esc cancels) and a conflict dialog (Replace / Keep both / Merge / Skip / Cancel, "do this for all").
- **Clipboard**: copy (Ctrl+C), cut (Ctrl+X), paste (Ctrl+V); cut items shown dimmed; the pasted items become the selection; status line says what happened.
- **Rename** (F2; the stem is preselected), **new folder / new file**, **move to trash** (Delete), **delete for good** (Shift+Delete, always asked), **copy path**, **properties** (name, type, size with folders measured in the background, dates, permissions, free space of the volume).
- Errors and results as toasts; a failed item never stops the others; a report layer when something was skipped or failed.
- Settings (group *Files*): confirm before moving to the trash (on/off/only for several items), verification of moves across volumes (size / full checksum), default answer to a name clash (always ask / keep both / skip), when to show the progress layer (always / only if longer than N seconds), measure folder sizes (on demand / automatically).
- Gamepad: Y+A / Y+X already send Ctrl+C / Ctrl+V; an explorer gamepad profile adds L/R = history back/forward (a setting in the gamepad editor, not code).
- Try on the device: a copy to the SD card or a USB drive (speed, verification time), the feel of the dialogs on the gamepad.
- **Delivered**: job runner and layers (progress, name clash with "do this for all", report of what failed), clipboard with dimmed cut items, rename (stem preselected, live validation), new folder/file, trash (asked by setting) and delete for good (always asked, Cancel preselected), copy path (internal clipboard + `wl-copy` when present, Ctrl+V in text fields), properties (measured in the background), settings group *Files* (ask before the trash, when a name is taken, show the progress, check moves), 26 end-to-end tests.
- **Left for later milestones**: renaming several items (M4), the trash screen (M4), undo (M4), the explorer's own gamepad profile (L/R = history; a setting of the gamepad editor, not code), folder size setting (M2 with the preview).

### M2 — Wide layouts and the preview pane *(done)*
Done early so every later screen inherits the pane structure.
- **Layout engine**: a screen is a row of panes sized by weights and size class; each pane draws through the skin (new hooks: pane frame with title, active-pane mark, divider).
- **Layouts** (setting *Layout*: Auto / Single / List + preview / Columns / Two lists): *Columns* = parent | current | preview, a natural fit for the D-pad (Left = parent, Right = enter) and the trackball; *List + preview*; *Two lists* = two folders side by side, the other pane is the target of "copy/move to the other pane" (F5/F6 style, with Tab-like switching on a remappable key); *Single* = today's list. Auto = single in compact windows, columns on medium and expanded landscape.
- **Preview provider** (pure, cached, computed off the UI thread, cancelled when the focus moves on): text excerpt, image thumbnail with dimensions, folder summary (counts, size), file properties, later archive listing and media information. A *preview delay* avoids thrashing while rolling the ball.
- Settings (group *Explorer*): layout, preview content (what to show), preview delay, columns of the list (name / size / date / type), pane proportions (balanced / wide list / wide preview), show the parent column.
- Also uses the width elsewhere: Settings screen as two panes (groups | settings; planned, the screen is still one list at a time: groups under categories, then a group's settings under sections), shortcut editor with a detail pane, Help with the context's actions beside the key map.
- Try on the device: which layout reads best at arm's length, pane proportions, preview latency on the CM4.
- **Delivered**: pane planner (`kurokkuwa_ui/panes.py`: single / list + preview / three columns / two lists, `auto` by width with automatic fall-back when a layout does not fit), pane geometry shared by drawing and paging (`explorer_view.py`), per-pane columns (a narrow pane shows two-line rows, a wide one size, date and type), skin hooks `paint_pane_frame` and `paint_preview` (every skin gets a default), the preview worker (`preview.py`: text excerpt, picture thumbnail with EXIF orientation and dimensions, folder content, file facts; one worker, newest request wins, cache, delay), the parent column, two independent lists with *Switch pane* (Ctrl+Tab), *Copy/Move to the other pane* (Shift+F5 / Shift+F6) and *Next layout* (Ctrl+Shift+L), settings group *Explorer* (layout, pane widths, preview pictures, preview delay, largest picture previewed), 45 new tests.
- **Left**: the Settings and shortcut-editor screens as two panes (planned with the screens' redesign), the folder-size setting, previews of PDF, audio and video (done: `media_preview.py`).

### M3 — Moving around: path, places, search, open with *(done, with gaps)*
- **Delivered**: go to path with Tab completion (`navigation.py`), places and drives with eject (`places.py`, Ctrl+P), recursive search with live results (`search.py`, Ctrl+F or `/`), list filter (Ctrl+Shift+F), every file of a type (Ctrl+Shift+K, scan from the current folder), open with the default application or a chosen one (`opener.py`, Enter / Shift+Enter; `gio` and `xdg-open`).
- **Gaps**: a cache for type scans, favourites, and launching through the launcher's process list (applications are started detached for now). Eject and `gio` were tested with fakes only: try them with a real card.
- **Go to path** (Ctrl+L, with completion), **places** (home, standard folders, favourites later, mounted SD/USB volumes detected from `/proc/mounts` with eject), **type shortcuts** (Images, Videos, Audio, PDF, Documents, Downloads, Archives: filtered views across the tree via a background scan and a small cache).
- **Search** (Ctrl+F or `/`): as-you-type filter of the folder, and a recursive name search in a worker with live results (list + preview, path shown); `#tag` once tags exist.
- **Open with**: default application by type through `gio`/`xdg-open` run through the launcher's process handling so apps join the background list; "Open with…" chooser from installed applications; viewers of M5 take over for images and text.
- Settings: search scope (this folder / below), case sensitivity, include hidden files, how many results to keep, which application opens which type.

### M4 — Trash screen, batch work, undo *(done, with gaps)*
- **Delivered**: trash screen (`trash_screen.py`, Ctrl+Shift+Delete or the Trash place: restore, delete for good, empty, each asked first; retention applied only when it opens), batch rename (`batch_rename.py`: numbering pattern, find and replace, lower / upper / title case; live hint of the first result; refuses duplicates and taken names; two-step rename so shifted numbers never collide, rolled back on error), undo (`undo.py`, Ctrl+Z: rename, move, trash), zip the selection (`archive_write.py`, Ctrl+Shift+Z). Settings: ask before emptying, clean the trash by itself, steps that can be undone.
- **Gaps**: the trash is a list without a preview pane or "restore to…"; batch rename shows the first new name, not the whole list; copies are not undone (reported by their absence from the journal); per-volume trash and undo across volumes were tested with the temporary trash only.
- **Trash screen** (list + preview, restore, restore to…, empty with confirmation, sizes and dates, per-volume trashes) and an "Open trash" place.
- **Batch rename** (pattern, numbering, case, replace; live preview of the result list before applying), **zip the selection** (M8 shares the code).
- **Undo for the last move/rename/trash** (a small journal of reversible operations; copies are not undone, they are reported).
- Settings: trash retention (never / after N days, applied only when the trash screen opens), confirm empty, undo depth.

### M5 — Viewers *(done, with gaps)*
- **Delivered**: picture viewer (`viewing.py`, `image_viewer.py`: whole picture / fit the width / actual size, zoom, rotation, EXIF orientation, animated GIF, pictures of the folder as a slideshow in the list's order, neighbours loaded ahead, only the visible part scaled), PDF through `pdftoppm` (same viewer, pages flow into each other, fitted to the width), text and Markdown reader (`reading.py`, `text_viewer.py`: first 1 MiB, wrapped, headings, lists, quotes, code), small-file editor (`textbuffer.py`, `text_editor.py`: F4 or E from the reader, atomic save, keeps line endings, encoding and permissions, undo, asks before discarding). Settings group *Viewer* (built-in or system, first size, enlarge small pictures, smoothing, arrows at full size, wrap, pictures loaded ahead).
- **Gaps**: no page strip for PDF, no PDF text search, no selection or copy in the editor, no horizontal paging when lines are not wrapped (Left/Right move by character), media played in-app since 2026-11-29 (see `DECISIONS.md`), Markdown tables and inline emphasis are shown as plain text. Real photo decoding speed on the CM4 is untested.
- (Original plan below.)
- **Image viewer**: fit / zoom / pan / rotate / next-previous in the folder / details panel / GIF; trackball pans when zoomed, flicks to the next picture at fit size, `Ctrl+wheel` zooms; preloading of the neighbours; EXIF orientation.
- **Text and Markdown viewers** (first 1 MiB, wrapped, monospace; Markdown rendered headings/lists/code), **text editor** for small files (uses the text field, saved atomically).
- **PDF**: pages rendered with `pdftoppm` in a worker, page by page, with a page strip on wide screens. **Media**: a hand-off to VLC at first; an in-app player (seek with the ball: coarse/fine speed, volume, resume position) is a candidate for its own app.
- Settings: default zoom (fit / fill / 100 %), image smoothing, ball role in the viewer (pan / next-previous / seek), preload count, text wrapping and size.
- Try on the device: ball feel while panning and seeking, decoding speed of large photos on the CM4.

### M6 — Organisation *(done, with gaps)*
- **Delivered**: `library.py` (SQLite in `~/.config/kurokkuwa/library.db`, numbered migrations each in one transaction, a newer file refused and left alone; favourites, tags, folders left out; the data follows renames, moves and undo, and is forgotten on a permanent delete; JSON export/import that merges and rejects bad data; "forget missing items"), `organisation.py` (Ctrl+D favourite, Alt+T tags with `name` / `-name`, Alt+F favourites, Alt+G by tag, `#tag` in the search, Alt+X leave a folder out, duplicates screen), `duplicates.py` (size, then ends, then full hash; hard links and links ignored; group by name and size as a faster option), the keep-one wizard (Enter on a group, then on the copy to keep; `O` oldest, `N` newest; the others go to the trash and Ctrl+Z brings them back). Settings group *Organisation*: where tags show, how duplicates are judged.
- **Gaps**: tags show after the size and date of two-line rows and in the preview, not as chips in the wide columns; no "sort rules" (nothing in the explorer needed them yet); no tag rename/delete screen (the library supports it); export/import use a fixed file (`~/.config/kurokkuwa/library-export.json`); the excluded-folders list has no add-by-path (use Alt+X in the folder).
- (Original plan below.)
- **Favourites, tags, sort rules, excluded folders, duplicate finder, export/import of the data (JSON).** Storage: SQLite (standard library), one file in the config folder, with migrations and migration tests (the Android app uses Room).
- Tag chips in the preview and list, `#tag` search, a favourites place, a duplicates screen (group by size then checksum, keep-one wizard, everything through the trash).
- Settings: where tags show, duplicate comparison (size+name / checksum), excluded folders list.

### M7 — Gallery *(done, with gaps)*
- **Delivered**: picture wall (Ctrl+G: every picture below the folder, found by the scanner while you look; `gallery.py` model, `gallery_layer.py`), sections by day, month, folder or none (G cycles), thumbnails sized small / medium / large (+ / -) cropped to a square or whole, a rail of section names on wide screens, selection, favourites and tags, copy/move to a folder with completion, Enter opens the viewer over the wall's order and the cursor follows you back. **Thumbnail cache** (`thumbs.py`, `~/.cache/kurokkuwa/thumbs`): small JPEGs keyed by path, modification time, size and bucket, size-limited with the oldest removed first, filled by two worker threads, the visible rows first, then a few rows each way; JPEGs are decoded at reduced size. Settings group *Gallery* (size, grouping, shape, clear the cache, cache limit).
- **Gaps**: dates come from the file's modification time (not EXIF); no collections (named groups of folders); no thumbnails for PDF or video; the wall is one scan of the folder below, not a standing index, so a big card is rescanned each time; no free-text search inside the wall. Scrolling smoothness with thousands of pictures on the CM4 is untested.
- (Original plan below.)
- Timeline by date, folders view, collections (named groups of folders), several layouts, a date rail on the side on wide screens, **thumbnail cache on disk** (`~/.cache`, size-limited, generated by worker threads with priority to what is on screen; Pillow with draft mode for JPEG to stay fast on the CM4).
- Selection and "move to / copy to" from the gallery, favourites and tags, open in the image viewer.
- Settings: thumbnail size, grouping (day / month), cache size, layout.
- Try on the device: scrolling smoothness with thousands of pictures, cache size.

### M8 — Archives *(done, with gaps)*
- **Delivered**: `archives.py` (zip and tar through the standard library, 7z through the `7z` program; listing with the folders the paths imply; extraction into a hidden `.part` folder renamed at the end, removed on failure or cancel), the explorer browses an archive as a read-only folder (Enter, columns and every layout work, sorting and filter too; Left or Esc goes up and out), opening a file from inside unpacks a temporary copy (cleaned after a day) and uses the usual viewer, Ctrl+E extracts an archive next to itself into a new folder named after it (never over an existing one) or, from inside, the selected items. **Protection, all tested**: names that are absolute, contain `..`, a NUL or a drive letter are left out and counted; nothing is written through a link; links, devices and other special members are skipped; limits on member count, total size (setting) and compression ratio are checked before writing; a member may not outgrow its declared size while being written; free space is checked first; encrypted archives (zip, 7z, even 7z with encrypted names) are reported, never guessed at. Settings: Open archives (look inside / another program), Largest archive unpacked.
- **Gaps**: no preview inside an archive (the facts only); no creating tar or 7z (zip exists since M4); no `.rar`; a big `.tar.gz` is read by decompressing it, which is slow to open and to open files from; 7z extraction is checked after the fact (links removed, size verified) rather than member by member.
- (Original plan below.)
Browse `.zip` / `.7z` / `.tar.*` like read-only folders (columns work here too), extract to a new folder next to the archive, zip the selection; `zipfile`/`tarfile` from the standard library and `7z` for the rest; password-protected archives reported, not guessed; zip-bomb and path-traversal protection on extraction (tested).

### M9 — Editing *(done, with gaps)*
- **Delivered**: picture editor (`imageedit.py` model, `image_editor.py` layer; F4 on a picture or E in the viewer): rotate, flip, crop (free, square, 3:2, 4:3, 16:9 and portrait shapes, a window moved with arrows and resized with + and -), resize, brightness, contrast, colour, filters (black and white, sepia, soft focus, sharpen, negative), hide a zone (pixelate, black box, blur: destroys the zone's pixels), remove the location (GPS only, the rest of the EXIF stays), undo and redo, always saved as a new file next to the original with a descriptive name (`photo-cropped-mono.jpg`), atomically. Everything is non-destructive: operations are fractions of the picture, applied to a small working copy for the live view and to the full picture when saving. Video editor (`videoedit.py`, `video_editor.py`; F4 on a video): start, end, sound (muted, quieter, louder), size, speed, make a GIF; the copy is made by ffmpeg as a job with a percentage and cancel, under a temporary name; a picture of the video at the start or end is shown. Settings group *Video*: fast (copy) or exact trimming, software or Pi hardware encoder.
- **Gaps**: no freehand or free-corner crop, no rotate by angle, no text or drawing, no red-eye or curves; the picture editor has no side panel preview of before/after; video has no audio extraction, no joining, no timeline scrubbing with the ball (times move by one or ten seconds); the hardware encoder path was built but not tried on the device; ffmpeg speed on the CM4 is untested.
- (Original plan below.)
Images (Pillow): crop, rotate, resize, light and colour, filters, hide a zone, remove the location, always saved as a copy with a descriptive name, undo/redo inside the editor. Video (ffmpeg): trim, sound, size, speed, GIF export, progress through the job runner. Tool panel on the side on wide screens.

## 3. Cross-cutting tracks (done alongside the milestones)
- **Settings consolidation**: move the app-specific options (explorer view and sort, launcher background limit, language, appearance) into the registry so there is one Settings screen with groups; add a language row when French is ready.
- **French**: translate the catalogs once the texts settle (about 250 now, `tools/i18n.py missing fr`), then the language selector.
- **Performance on the CM4**: big folders (listing in a worker, incremental rendering), thumbnails and previews off the UI thread, redraw only when needed; measured, not guessed (notes in `DECISIONS.md`).
- **Trackball** (readers done 2026-12-06: a roll turns one page, strips and zoomed pages follow the ball, see SPEC): tune the defaults on the device; later, optional system-wide modes in `gamepad-keys` for third-party programs.
- **Launcher**: shortcuts to the explorer's places, a recent files section, widgets built on the chart/stat components (battery, storage, temperature).
- **Skins**: the pixel skin (direction B), a preview of each skin in the Appearance menu, per-app skin override if wanted.
- **Quality**: the contract tests extend to every new skin hook; architecture tests keep the three layers apart; screenshots reviewed at four sizes per skin.

## 4. Order and why
1. **M1** first: the explorer is not a file manager until it can copy, rename and delete safely.
2. **M2** before more screens: panes change how every screen is built; doing it early avoids reworking M3 to M9.
3. **M3, M4** complete the daily workflow (find, open, clean up).
4. **M5** brings the viewers the preview pane already advertises.
5. **M6, M7** add the organisation and gallery layers, which depend on the viewers, the preview and the job runner.
6. **M8, M9** are independent and can move earlier if a need arises.

## 4b. Proposed, not scheduled: the media apps
See `MEDIA-APPS.md` (milestones A to G: extract `kurokkuwa_media`, index and pick protocol, then Comics, Gallery, Player, Videos). **Comics is done** as a library app (`COMICS-LIBRARY.md`, L0 to L6, 2026-11-30 to 12-01: shelf, tags with two levels and colours, collections with a manual order, page removal, a gate for a future vault); Gallery, Player and Videos stay proposals until their review.

## 5. Not planned
Cloud sync, network protocols (FTP/SMB), OCR, PDF forms and search, Android-specific storage access, a private vault (set aside in the Android project too; **asked for again for later**, with the seams already built into Comics: see `VAULT.md`: V1 (the code), V2 (comics) and V3 (whole applications) are done, V4 (explorer) is next; and `COMICS-LIBRARY.md`, section 8).

## 6. Open questions (answer when you have tried it)
- Which default layout feels best (columns, list + preview, two lists)? It is a setting; the default can change.
- Trackball: the five sensitivity levels and the speed boost were chosen blind (Settings → Trackball → Test).
- ~~Should media playback be its own app (`kurokkuwa_player`) rather than a viewer inside the explorer?~~ Decided 2026-11-29 for a viewer inside the explorer, then **reversed the same day**: four dedicated apps (Comics, Gallery, Player, Videos), see the proposal below.
- **Proposal to review**: `MEDIA-APPS.md` (shared `kurokkuwa_media` package, a light media index, explorer pick mode, milestones A to G). Nothing is started; the points to decide are in its section 8.
- Language: French by default on this device once translated, or English with a selector?

## 4c. Tag lists (Comics and the toolkit), step by step
Goal: one list for adding tags and for searching by tags (strip of namespaces, boxes, prefix dropped under a filter), with the two uses told apart at a glance (✓ box and « apply at once » to add; `+` / `−` and « Show N comics » to search). Mocks: reviewed with the owner on 2026-12-06. **Method, to break nothing**: the new component is built beside the old screen, every call site is switched one at a time, the old code is deleted only once nothing uses it; each step is one commit with the whole suite green (`tools/runtests.py`), screenshots looked at in every skin at four sizes (`tools/shots.py`), tests on temporary folders only; a step that fails its check is reverted, not patched forward.
- **T0 Safety net** (done 2026-12-06): rolling copy of `library.db` (last three, `library-backups/` beside it, at most one per ten minutes) before a bulk tag change, a rename, a merge or a delete; `Ctrl+Z` takes back the last tag given or taken off comics (one step; a rename, merge or delete forgets it and relies on the copy). The Tags view's Esc and Enter paths were already covered by `test_comics_app.py`.
- **T1 Toolkit**: chip strip view model + `Skin` hook with a default + contract test; box marks per use (`check`, `include`, `exclude`); exported through `kurokkuwa_ui/shared.py` and the frozen list in `tests/test_shared.py`.
- **T2 Comics, adding** (done 2026-12-06): chips and boxes in the checklist, the prefix dropped under a chip, « New tag… » as a type-ahead layer with live suggestions, a typed namespace sets the chip. (The tags of the file and the namespace filter came first: 31173a2.)
- **T3 Comics, searching**: (a, done 2026-12-06) the Tags view as one list under the strip, boxes with plus and minus, results kept inside Tags (Esc returns to the choice, boxes intact), the Library view's own filter untouched; (b, done 2026-12-06) narrowing counts (« 9 → 6 », faded when nothing would be found) and the setting `comics_library.tag_match` (all / any of the chosen tags).
- **T6 Small ones** (done 2026-12-06): rescan of new comics when the window comes back to the front (`comics_library.rescan_on_focus`, on by default; the app already looked at start); `Alt+D` merges look-alike tags after asking.
- **T7 To decide after a mock**: saved searches (dynamic collections); the same list in the explorer.
