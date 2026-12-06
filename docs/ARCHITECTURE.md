# Architecture

Packages, dependencies only downward: `kurokkuwa_core` ← `kurokkuwa_ui` ← `kurokkuwa_media` ← the apps. `tests/test_architecture.py` enforces it. `kurokkuwa_media` (added 2026-11-29, empty until the media modules move into it step by step, see `docs/MEDIA-APPS.md` section 8) holds what the media apps share.

```
src/
  kurokkuwa_core/            pure logic shared by every Kurokkuwa app (no Pygame)
    actions.py            Action, Context
    common_actions.py     actions and contexts every app has (help, menu, appearance, quit, nav.*, keymap.*)
    keymap.py             chords, contexts, user overrides, conflicts, load/save
    keymap_editor.py      state machine of the shortcut editor
    vault.py              the vault: the code (hashed) and whether it is open, shared by the apps (`ui/vault_actions.py`, `ui/vault_layer.py`)
    appearance.py         skin, variant, UI scale: ONE file shared by all apps (~/.config/kurokkuwa/appearance.json)
    settings_schema.py settings_defs.py settings_defs_comics.py settings_defs_vault.py settings_store.py   declared settings (groups, options, defaults), values in settings.json
    textfield.py          single-line editing state (selection, word moves)
    trackball.py          raw ball movement -> steps (dead zone, speed boost, axis lock…), pure
    paths.py jsonstore.py config folders; atomic JSON files
    sorting.py            natural_key: names sorted with numbers compared as numbers
    formatting.py status.py   sizes and dates (units and names from the catalogs); clock and battery text (charge from `batt --json`, gauge as fallback)
    i18n.py               tr / trn / tr_var / N_, language choice, catalogs (src/<package>/locales/<lang>.json)
  kurokkuwa_ui/              Pygame toolkit shared by every app
    metrics.py            scale unit from the real pixel density, size classes, Viewport, scroll   (pure)
    views.py              view models: HeaderView, FooterView, RowView, Columns, MenuRow, HelpRow (pure)
    skin.py               Skin base class, Palette, TypeStyle, SkinLayout, registry, contrast maths
    skins/                one file per look: silkscreen, phosphor, swiss; custom.py = skins declared in JSON
    painter.py fonts.py   drawing primitives in units; font loading with fallbacks (bundled fonts in fonts/), CJK characters drawn and measured with a system font (`runs`, `text_width`, `render_text`)
    panes.py              pane layouts (single, preview, columns, two lists) and how widths are shared (pure)
    flags.py              small national flags drawn by the program (no flag characters in the fonts) and a neutral label for the rest, cached; `RowView.flag` shows one at the end of a list row
    itemview.py homeview.py   lay out and draw a list/grid of RowViews, or the home grid of AppViews, through the skin
    icons.py              application icons from the system themes
    fileicons.py iconshapes.py   icons of files and folders in the writing of the skin (`icon_style`: silk, pix, solid), cached; the drawings are data (docs/ICONS.md)
    dialogs.py            text input and choice dialogs (compact frame)
    settings_layer.py     the settings screen generated from the registry
    trackball_reader.py trackball_input.py   reads the ball (evdev thread), engine + settings + routing to actions
    layers.py             menu, help and shortcut editor layers (talk to the skin only)
    framerate.py          30 frames a second at rest, 60 while the top layer says it is `animating`
    input.py display.py   key events -> chords; real density from wlr-randr, hiding the pointer
  kurokkuwa_launcher/        the launcher (home screen of the labwc session), the second app on the toolkit
    vault_apps.py         the vault in the launcher: locked apps are in no list
    desktop.py state.py home.py   .desktop files and launcher.conf; remembered state (order, usage, hidden); grid selection    (pure)
    running.py windows.py         apps kept in the background, followed through `wlrctl` (injectable runner)       (pure)
    pad.py pad_editor.py          gamepad profiles and the state machine of their editor                           (pure)
    pad_migrate.py                upgrades profile files saved by earlier versions                                 (pure)
    programs.py                   buttons per console program: defaults, console fallback, program in front      (pure)
    agent.py                      user service: publishes each console's program view, types bound commands
    padfollow.py session.py           mapping following the window in front, published per console; pid files of a home
    screens.py actions.py paths.py   recents / hidden / gamepad lists as toolkit layers; actions; every file path
    app.py                        window, loop, signals (USR1), polling every 0.5 s, routing chord -> action -> layer or grid
  kurokkuwa_media/           what the media apps share (modules move in step by step, docs/MEDIA-APPS.md section 8)
    filekinds.py viewing.py thumbs.py   file kinds by extension, page sources and loader, thumbnail cache and worker   (pure)
    tagging.py      two-level tags (`namespace:value`): the two-level list, completion, merge, rename a namespace, palette slots   (pure)
    covers.py       the thumbnail cache filled from the first page of a comic   (pure)
    library.py      favourites, tags, excluded folders in SQLite with migrations, export/import; shared by the explorer and the media apps   (pure)
    comic_edit.py   removing pages from a CBZ (rewrite beside, check, atomic rename; optional backup)   (pure)
    comic_pages_layer.py   the grid of a comic's pages: select, jump, remove (worker thread), reader notified   (layer)
    comics.py comic_strip.py   CBZ/CBR/CB7 books (page list, spreads, reading progress), strips for vertical/horizontal reading   (pure)
    glide.py prescale.py   smooth motion (a critically damped spring, time passed in) and whole-page scaling on a worker thread   (pure)
    image_viewer.py comic_viewer.py   the picture/PDF viewer layer and the comic reader layer over it
    gallery.py gallery_layer.py   the wall's grouping and layout (pure), the wall layer and its `GalleryServices`
    folders_layer.py pick_layer.py actions.py   the checklist screen for those folders, the layer that waits for the explorer while a folder is picked, the actions shared by every media app (the picture viewer and comic reader's `viewer.*` / `comic.*`, the folders screen)
    folders.py            the folders a media app scans (roots of the index): default once, checklist of chosen and nearby folders, unplugged cards kept   (pure)
    pick.py               the pick protocol between a media app and the explorer: request, command line, atomic result file, child state   (pure)
    enrich.py             facts read from the files, trickled in the background: comic page counts, durations and tags (ffprobe); newest and on-screen items first   (pure)
    scanner.py            background walk of the chosen folders: `describe()` (title, series, number, album, artist from names and folders), incremental, forgets what vanished, keeps an unplugged drive's items   (pure)
    index.py progress.py  the shared media index (SQLite, WAL, numbered migrations): roots, items, where each file was left; the store that buffers places (written at most every 10 s) and imports the old JSON files once   (pure)
    media_preview.py player_engine.py player_audio.py player_layer.py playback_progress.py   ffprobe facts and previews, decoding and pacing of one sound or video, the sound sink, the player layer, where long files were left (resume)
  kurokkuwa_files/        the file explorer
    actions.py            explorer actions and contexts, on top of the common ones
    listing.py browser.py settings.py picking.py        pure logic and state (`picking.py`: what the explorer does when another app asks it to choose, `--pick`)
    fileops.py trash.py jobs.py   copy/move/rename/create/delete (conflicts asked, temp-name writes, verified), freedesktop trash, worker-thread jobs (pure)
    imageedit.py image_editor.py videoedit.py video_editor.py   picture and video editing: the model (pure), the layers
    archives.py archive_actions.py   safe reading and extraction of zip/tar/7z, and the explorer actions around it
    organisation.py duplicates.py   the actions for favourites/tags/exclusions (the data is `kurokkuwa_media.library`), duplicate finder
    text_viewer.py text_editor.py reading.py viewers.py   text reader and editor
    trash_screen.py batch_rename.py undo.py archive_write.py   the trash list, renaming several, the undo journal, zip writing
    navigation.py places.py search.py opener.py   go to / search / filter / places / type views, drives, the scanner, opening with applications
    preview.py explorer_view.py   the preview worker (text, pictures, folders) and the pane geometry + drawing of the explorer
    operations.py job_layers.py   the file actions (clipboard, paste, rename, trash…) and the progress / name-clash / report layers
    browser_screen.py     BrowserState -> view models -> skin
    app.py                window, event loop, routing chord -> action -> layer or screen
  kurokkuwa_comics/          the Comics library app (`python3 -m kurokkuwa_comics`); see docs/COMICS-LIBRARY.md
    vault_gate.py         the vault's gate: what its rules hold does not exist while closed                       (pure)
    vault_shelf.py        putting in and out from the shelf; what leaves the screen when it locks
    catalogue.py          PURE: the comics as entries with their reading state, filters, sorts; EVERY screen reads through it, and every comic goes through its `Gate` (the future vault's door)
    state.py screen.py    PURE focus state of the shelf (continue row + grid); band geometry and drawing through the skin's `paint_shelf_tile`
    jobs.py sheet.py      PURE background scan + page counts (`LibraryJobs`); the sheet of one comic (modal layer: cover, facts, actions as callbacks)
    actions.py app.py     actions and menu sections; window, loop, scan and page counts in the background, the reader, the page grid
  kurokkuwa_silentfill/      client of the Silent Fill drive (a web service on the owner's Pi), the third app on the toolkit
    client.py             HTTP client on `urllib` (cookie session, items, tags, download that never overwrites or escapes its folder)   (pure)
    connection.py state.py rows.py system.py worker.py actions.py   saved address + session token (0600), list state (filter, cursor, paging), items → row/preview view models, clipboard/browser helpers, network worker thread, actions   (pure)
    screen.py prompts.py app.py   panes and drawing through the skin, the masked passphrase dialog, window + loop + routing chord → action → layer or screen
tests/                    unittest; test_skins_contract.py checks every skin; test_app.py drives the app headless
tools/shots.py shots_launcher.py   screenshots of every skin and variant at four window sizes (explorer, launcher)
tools/i18n.py             extract strings, keep the catalogs in sync, list what is untranslated
```

## Data flow
Pygame event → `kurokkuwa_ui.input` builds a chord → `Keymap.resolve(active context, chord)` → action id → `App.run_action`: application actions (help, menu, appearance, scale, keymap, quit) first, then the top layer, else the screen's state → state changes → the screen builds **view models** from its state → `skin.paint_*` turns them into pixels using the palette, the type styles and the metrics. A layer that captures keys (the shortcut editor) receives chords raw, before the keymap. A menu item runs *after* its menu closed (`after_close`), so its action reaches the layer below.

## The skin seam
- A screen knows data and layout *decisions* (which columns, how many rows) but no colour, font, shape or border. A skin knows how things look, not what a file is.
- `Skin` declares unit sizes (`header_u`, `row_u`…), `type` roles, `fonts`, `variants` (palettes) and implements the `paint_*` hooks. Layers (menus, help, editor) have palette-based defaults in the base class, so a minimal skin only needs header, footer, row and tile.
- The skin is chosen at run time (`appearance.json`, the Appearance menu, Ctrl+T) and applies to the whole app at once.

## Position (decided 2026-11-30)
kurokkuwa-deck does two jobs and stays independent: it ships the **base apps** (explorer, launcher, Silent Fill, later Comics, Gallery, Player, Videos) and it is the **toolbox** the other repositories build on (`kurokkuwa-eh`, `blackbox-view`, future apps). The dependency goes one way only: apps depend on deck, deck never imports another repository, and it runs alone. What an app of another repository may use is the toolbox's **shared surface**: `kurokkuwa_core/shared.py`, `kurokkuwa_ui/shared.py` and `kurokkuwa_media/shared.py`, each a plain list of re-exported names (about 80). It is a note to ourselves, not a published API: nothing leaves the machine. Everything else in those packages is internal and can change freely. `tests/test_shared.py` freezes the list; `kurokkuwa-eh` and `blackbox-view` have an architecture test that makes them import only from the `shared` modules. To remove or rename a shared name, change it and its users in the same change; to add one, it must be used by two apps or be generic by nature.

**What belongs in the toolbox.** A module is in deck's toolbox when at least two apps use it, or when it is generic by nature and a second app will plausibly want it (the skins, the layers, the keymap, the settings screen). What a single app alone uses lives in that app's repository, not here; it is promoted into the toolbox on its second use. Exception: `kurokkuwa_media` is shared on purpose, it is the base of the four planned media apps. Today's single-consumer modules are listed in `AUDIT.md` (« Toolbox or app? »).

## Rules
- Pure logic (`kurokkuwa_core`, listing, browser state, file operations) never imports Pygame; `kurokkuwa_ui` never imports an app; apps never call `pygame.draw` or load fonts.
- Layout is computed from the window size at every resize; no pixel constant outside skins (in units) and metrics.
- Configuration: `~/.config/kurokkuwa/` (appearance, `skins/*.json`), `~/.config/kurokkuwa-files/` (keymap, settings); thumbnails later in `~/.cache/kurokkuwa-deck/`. `KUROKKUWA_CONFIG_ROOT` moves everything (tests).
- Text a skin draws must exist in its fonts: every skin lists `required_glyphs` and the contract tests check them (Font.metrics cannot: see `fonts.has_glyphs`).
- Logging (`kurokkuwa_core/log.py`): each module does `log = get(__name__)`; an error that is survived is logged (`log.debug("what: %s", exc)`, `warning` with `exc_info` for a broad `except`), never swallowed silently. Each app calls `setup("name")` first thing in `main()`: `~/.cache/kurokkuwa/<name>.log` (rotating, 200 kB x 4, `KUROKKUWA_LOG=DEBUG` for detail); uncaught exceptions, in any thread, are written there. `tests/test_quality.py` keeps the number of silent handlers at the two `queue.Full` flow-control ones, and accepts a broad `except Exception` only when it cleans up and re-raises or says why (`# noqa: BLE001 - reason`, on a thread, decoder or driver boundary).
- Shared infrastructure in `kurokkuwa_core`: `worker.Worker` (one background thread, results through `poll()` on the UI thread: network, disk) and `atomic.write_atomic` (temporary file, rename, permissions kept, `private=True` for secrets, `fsync=True` for user files); `jsonstore.write_json` is built on it. Apps do not write their own copies. `kurokkuwa-eh` keeps its own `store/atomic.py` because its pure layers may not import the toolkit.
- The modal layers an app shows (menus, dialogs, help, editors) live in a `kurokkuwa_ui.layerstack.LayerStack` (`self.layers`): it is a list plus the behaviour every app used to copy (`context(default)`, `dispatch(action)` which closes a layer that answers `close` or marks itself `closed` and then runs its `after_close`, `reap()`, `wants_raw_keys()`, `accepts_text()`, `is_live()`). The layer contract is documented in its docstring. Apps do not read `getattr(layer, "closed")` themselves.
- `kurokkuwa_ui.shell.AppShell` is the base class of every app (the rest of the shell is being moved in): the look (`_apply_appearance`, `_set_look`, `_look_menu`, saved to the shared `appearance.json`), the interface size (`scale_ui`), the notice line (`toast`, `current_toast`, `TOAST_SECONDS`), `_save_keymap`, and the window events: `handle_event` turns keys, the wheel, typed text, resizes and the close request into `on_chord` (raw keys to a capturing layer, else the keymap and `run_action`), `on_text`, `on_wheel`, `on_ball`, `on_quit_request`. `run_shell_action` runs the actions every app has (`app.quit`, `app.help`, `app.menu`, `app.look`, `app.settings`, `app.keymap`, `app.theme`, `app.scale_up/down`) and says whether it did. An app provides `screen`, `ppi`, `appearance`, `keymap`, `layers`, `shared_dir`, `keymap_path`, `use_default_keys`, `context`, `_toggle_actions_menu` and `run_action` (which starts with `if self.run_shell_action(action): return`), and overrides a hook only when it differs (the launcher asks before quitting and tracks the window focus; blackbox-view's wheel moves the cursor). Its strings live in the toolkit's catalog, so every app is translated the same way.
- `kurokkuwa_ui.display.open_window(caption, wm_class, size=None, fullscreen=False)` opens the window of every app (Wayland first, then X11, no pointer, resizable, 1280x720 by default); `wm_class` is the app_id the launcher follows the app by, so an entry that starts the same program for another purpose gives its own.

## Planned (not built)
A shared `kurokkuwa_media` package between `kurokkuwa_ui` and the apps (core ← ui ← media ← apps), to hold the media code now inside the explorer so that dedicated Comics, Gallery, Player and Videos apps can use it. Proposal and milestones: `docs/MEDIA-APPS.md`.
