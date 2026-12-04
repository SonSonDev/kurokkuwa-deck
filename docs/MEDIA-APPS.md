# Media apps — proposal (to review, nothing started)

Status: **proposal**, written 2026-11-29 after the owner asked for four dedicated apps. No code has been moved or written.
Decisions already taken by the owner: build order **Comics, Gallery, Player, Videos**; apps and explorer talk as **two
processes**; media come from **chosen folders with a light index**. Everything else below is a recommendation to discuss.

## 1. Goal
Four apps, each with its own screen and layout suited to its medium, none of them opening the explorer:

| App | Medium | Home screen is… |
|---|---|---|
| **Comics** | `.cbz` `.cbr` `.cb7`, later PDF | a shelf of covers grouped by series, with a "continue reading" row |
| **Gallery** | pictures | the picture wall (sections by day, month or folder) with albums on a side rail |
| **Player** | music | the library by artist / album / track, and a "now playing" screen |
| **Videos** | films and series | a shelf of posters with a "continue watching" row |

Each app can *fetch media from the explorer* (pick mode) and the explorer can *open media in each app* (and back).
The explorer keeps its own quick viewers for previewing: the apps are for living in a medium, not for glancing.

## 2. What exists today (checked in the code, 2026-11-29)
The media code is already modular but lives inside the explorer's package, so another app cannot use it without breaking the
rule "apps never import other apps":

| Needed by | Module(s) today (`kurokkuwa_explorer/`) | Nature |
|---|---|---|
| all | `viewing.py` (page sources, loader, view state), `thumbs.py` (thumbnail cache + worker), `filekinds.py` | pure / worker |
| Comics | `comics.py` (CbzSource, SpreadSource, ReadingProgress), `comic_strip.py`, `comic_viewer.py` | pure + layer |
| Gallery | `gallery.py` (model), `gallery_layer.py` (wall, `GalleryServices`), `image_viewer.py` | pure + layers |
| Player, Videos | `player_engine.py`, `player_audio.py`, `player_layer.py`, `media_preview.py` (ffprobe) | engine + layer |
| later | `library.py` (favourites, tags in SQLite) | pure |

Reading progress is a JSON file (`~/.config/kurokkuwa/reading-progress.json`). The explorer's "Open with" already lists
applications through `gio mime` and the `.desktop` files, so a new app that declares its `MimeType` appears there by itself.

## 3. Architecture
### 3.1 A new shared package: `kurokkuwa_media`
Dependencies stay downward: `kurokkuwa_core ← kurokkuwa_ui ← kurokkuwa_media ← apps`. `tests/test_architecture.py` gets a fifth row
(`kurokkuwa_media` may import core, ui, pygame, PIL; apps may import media). Pure modules stay free of Pygame, as today.

```
kurokkuwa_media/
  sources.py viewing.py thumbs.py filekinds.py      page sources, loaders, thumbnail cache         (moved, pure)
  comics.py comic_strip.py                           CBZ/CBR/CB7 reading, strips, spreads            (moved, pure)
  probe.py player_engine.py player_audio.py          ffprobe, decoders, audio                        (moved, pure/worker)
  gallery.py                                         grouping of pictures into sections              (moved, pure)
  image_viewer.py comic_viewer.py gallery_layer.py player_layer.py   the layers                      (moved, Pygame)
  index.py scanner.py roots.py progress.py           NEW: shared index, background scan, folders, resume positions
  pick.py                                            NEW: the pick-mode protocol (section 5)
```
The explorer imports from `kurokkuwa_media` and keeps what is about files: browser, listing, file operations, trash, jobs,
organisation, preview, editors. The move is done with `git mv`, one module family per commit, tests green after each.

### 3.2 One package per app
`kurokkuwa_comics`, `kurokkuwa_gallery`, `kurokkuwa_player`, `kurokkuwa_videos`: each has `actions.py` (its own keys on top of the
common ones), `state.py` + `rows.py`/`shelf.py` (pure view models), `screen.py` (geometry; drawing only through the skin),
`app.py` (window, loop, routing chord → action → layer or screen). Same shape as Silent Fill and the launcher.

### 3.3 New skin hooks (with defaults and contract tests, as the rules require)
`paint_shelf_tile` (cover + title + progress bar), `paint_poster_tile`, `paint_rail` (section/album rail),
`paint_now_playing` (cover, title, artist, time bar, volume). Every skin gets a default; the contract tests cover contrast,
focus visibility and overflow at the four sizes.

## 4. The library: chosen folders, light index
- **Folders** ("roots") per medium, defaults `~/Comics`, `~/Pictures`, `~/Music`, `~/Videos`, editable in each app and in
  settings. Added from the explorer in pick mode (section 5) or by typing a path.
- **One shared SQLite file**, `~/.local/share/kurokkuwa/media.db` (WAL mode, so several apps can read while one scans):
  `roots(kind, path)`, `items(path, kind, root, size, mtime, title, series, number, duration, width, height, meta JSON,
  added)`, `progress(path, position, total, finished, updated)`. Progress replaces `reading-progress.json` (migrated once,
  the old file kept until the owner deletes it).
- **Scanner**: a low-priority background thread, incremental by `(size, mtime)`, removes what disappeared. Cost control:
  comics read only the zip directory (cheap); audio and video call `ffprobe` (~0.1 s a file on the Pi, so a 10 000-song
  library takes about 15 minutes the first time) → visible items are probed first, the rest trickles in, and the screen
  never waits for the scan.
- **Grouping** comes from the index: comics by series (ComicInfo.xml, else folder or name pattern), music by artist and
  album (tags), videos by folder and episode pattern (`S01E02`), pictures by EXIF date then file date.
- **Settings** (declared in the registry, organised, one sentence each): folders, grouping, sort, scan speed, whether to
  look inside archives, thumbnail size.

## 5. Explorer ⇄ apps (two processes)
```
App ──spawn──▶ kurokkuwa-explorer --pick [--kind K] [--multiple] [--dirs] [--start PATH] --result FILE
App ◀─ FILE ── {"paths": ["…"]}  written atomically; exit 0 = chosen, exit 1 = cancelled
App ──spawn──▶ kurokkuwa-explorer --select PATH          "show this file in the explorer"
Explorer ──"Open with"──▶ comics PATH | gallery PATH | player PATH | videos PATH   (a file or a folder)
```
- **Pick mode**: the explorer starts with a restricted action set (navigate, select, confirm, cancel), only the wanted kinds
  highlighted, a banner saying what is being picked. The app shows "Waiting for the explorer…" and polls the child.
- **From the explorer**: "Open with" lists the apps through their `.desktop` `MimeType`; a new explorer setting chooses what
  Enter does on media: *built-in viewer* (default, fastest) or *the dedicated app*.
- Opening a path in an app: a file plays/opens at once; a folder is shown as a temporary source without being added to the
  library unless the owner chooses "Add to the library".
- **Risk to test on the device**: window focus when the picker closes (labwc), and two windows of the same app. Mitigations:
  the launcher already tracks apps by `StartupWMClass`; if focus is lost the app raises itself on the child's exit.

## 6. Each app (first version; layouts are defaults, the options are settings)
**Comics** — home: "Continue reading" row (progress bars), then covers by series; filters All / Unread / Reading / Finished;
sort by title, recent, added. A strip of facts for the selection (series, number, pages, progress). Reader: the existing
comic viewer. Keys: open, mark read/unread, add folder (pick), show in explorer.
The Comics app is a **library** (rail, series, tags, collections, manual order, a vault later): proposal in `COMICS-LIBRARY.md`, which replaces this paragraph once approved.
Removing pages from a comic (multi-selection): `COMICS-PAGE-REMOVAL.md` (pure module done, interface with the app).

**Gallery** — home: the existing wall with sections (day, month, folder) and a rail of albums (favourites, tags, folders);
viewer with zoom and pan; slideshow with interval; copy/move to a folder chosen in the explorer (pick, `--dirs`).

**Player** — wide: three columns Artists | Albums | Tracks; compact: one list that drills down. "Now playing" screen (large
cover, title, artist, time bar, volume), queue editing, shuffle, repeat. Keeps playing when the window is in the background
(the launcher already keeps apps alive). Sleep timer is a later idea.

**Videos** — shelf of posters (a frame at 10 % of the duration, extracted once with `ffmpeg`, cached), "Continue watching"
with the resume position, series grouped by folder, playback layer from the engine (to verify: audio track and subtitle
choice, which the current engine may not offer).

## 7. Milestones (no durations promised)
| | Content | Visible result | Size |
|---|---|---|---|
| A | Extract `kurokkuwa_media`, update the architecture test, imports in the explorer | **none** (tests green, screenshots identical) | M |
| B | Index + scanner + roots + progress (with migration), pick protocol (`--pick`, `--select`), "Open with" | explorer can pick; no new app yet | M |
| C | **Comics** app, `comics` command and launcher entry (replaces the `cbz` entry; `cbz` stays an alias) | shelf + reader | M |
| D | **Gallery** app | wall + albums + slideshow | S |
| E | **Player** app | library + now playing + queue | L |
| F | **Videos** app | posters + resume + playback | L |
| G | Polish: default associations, French catalogs, docs, device validation notes | | S |

Definition of done per milestone is the roadmap's: unit tests on temp folders only, contract tests for new skin hooks,
screenshots at four sizes for every skin, catalogs in sync, settings declared, docs updated, small commits.

## 8. Points to decide at the review
1. **Names**: commands `comics`, `gallery`, `player`, `videos` and launcher entries with the same names — fine? (The existing
   "Comics" entry would then point to the new app instead of the explorer.)
2. **Shared database** (recommended) or one file per app.
3. **Enter on a media file in the explorer**: keep the built-in viewer by default (recommended) or open the app.
4. **Progress file migration**: migrate once into `media.db` and keep `reading-progress.json` untouched (recommended).
5. **First scan policy** for music and video: probe visible items first (recommended) or scan everything on first start.
6. **Player in the background**: is control from outside the window (media keys, a status-bar widget) wanted?
7. **Subtitles / audio tracks** in Videos: required for the first version or later?
8. **Scope guard**: what to leave out of version one (e.g. PDF in Comics, playlists files, tag editing in Player).
9. **Validation only the owner can do**: grid density of the shelves, poster size, whether the picker round-trip feels
   natural with the gamepad, the first-scan duration on the real library.

## 9. Risks
- Moving ~4 000 lines touches many test imports: mitigated by moving in small commits, tests green after each, and by
  keeping behaviour identical in milestone A.
- Several processes writing one SQLite file: WAL mode, busy timeout, a single scanner per app and short transactions.
- Memory on 4 GB when two media apps run together (decoded pages, thumbnails): bounded caches already exist in the moved
  modules; the apps reuse them and the launcher can close the background ones.
- Window focus after the picker (see section 5): to try early, in milestone B, before the apps depend on it.

## 7. Annex — what the Android app (F4b, F9, F11) suggests, adapted to the buttons (to review, nothing built)
Source: the Android app's `docs/SPEC.md` (local reference copy, read-only). Rule for every row: reachable with the D-pad
and A/B/X/Y/L/R/Start/Select, one or two presses for the frequent actions, B always goes back. Nothing here is Android-only
(no MediaStore, no gestures: those become buttons).

Real layout (official photo): D-pad left; **L / R** (the trackball's two buttons) right of the D-pad; **Select** (Print) and
**Start** (Pause) keys under the D-pad; trackball centre; **Y X** over **B A** on the right. Proposed shared roles in every
media app (**updated 2026-11-29, one-hand use: L = A and R = B**, see below): **L = confirm / open (Enter), R = cancel / close (Escape)**; in the viewers L also turns the page forward and the ball goes back; **Start = play / pause** (or the main action of the
screen); **Select = shortcut help**; D-pad = move or seek; A = open / confirm; B = back; X = home; Y = actions menu.

| App | Idea from Android | Kurokkuwa today | Proposal on the buttons |
|---|---|---|---|
| Videos, Player | **Resume**: a video of 2 min+ left between 10 s and 95 % restarts 3 s before the place, no question | resume exists for comics only | same rule from the shared `progress` table; nothing to press |
| Videos | **Speed** 0.5x…2x, kept from video to video | none | Y menu "Speed"; or hold R = 2x while held |
| Videos, Player | **Skip ±10 s**, bigger skips | `back`/`forward` and `*_big` exist | D-pad left/right = ±10 s (the ball too, for one hand) |
| Videos | **Fit / Fill** the screen | `video_size` setting | quick toggle in the Y menu |
| Videos | **Frame**: save the current picture as a JPEG beside the video | none | Y menu "Save frame" |
| Videos, Gallery | controls **hide after 3 s**, thin progress line at the bottom edge | `player_bars` setting (auto/always/never) | already close; add the thin line |
| Gallery | **Timeline / Folders / Collections** selector; filter All / Photos / Videos | grouping and filter exist in part | the ball or the D-pad switch the view at the top of the wall; collections later |
| Gallery | position "n / m" in the viewer; date headers | headers by section exist | keep |
| Gallery | favourites, tags, move/copy to | `gallery.favourite/tag/move_to/copy_to` exist | keep; Y menu |
| Player | **Shuffle / Repeat** (off, all, track) | none (no action) | Y menu, or Select+direction; show state on the now-playing screen |
| Player | **Library** Songs / Albums / Artists / Folders | planned (section 4) | the D-pad or the ball cycle the four lists |
| Player | **Background playback** | `player.background` exists | keep; open question 6 stays |
| Player | tag editing, cover art, sleep timer, speed | none | later, one at a time (Android asks the same) |
| Comics | **Resume**, direction, layouts, strips | done in the explorer's viewer | L = next page, R = close, the ball goes back; Start = zoom to fit toggle |

Not taken from Android: gestures (double tap, pinch, brightness/volume drags), notification, share sheet, permissions.

## 8. Execution plan (started 2026-11-29; decided by the owner: do all of it, step by step, one commit per step, the whole test battery between steps)
Status is updated in the commit that finishes each step.
| Step | Content | Status |
|---|---|---|
| 0 | Launcher entry **Gallery** (stopgap): `kurokkuwa-explorer --gallery`, `gallery` command, `.desktop` | done |
| A1 | Package `kurokkuwa_media` + architecture rule (core ← ui ← media ← apps) | done |
| A2 | Move the pure helpers: `viewing`, `thumbs`, `filekinds`, `sources` | done |
| A3 | Move the pure comics modules: `comics`, `comic_strip` (and `natural_key` to `kurokkuwa_core.sorting`) | done |
| A4 | Move the layers: `image_viewer`, `comic_viewer`, `gallery`, `gallery_layer` (`comic_viewer` needs `image_viewer`) | done |
| A5 | Move player: `media_preview`, `player_engine`, `player_audio`, `player_layer`, `playback_progress` | done |
| B1a | Shared index module `kurokkuwa_media.index` (SQLite WAL, migrations, roots, items, progress, two apps at once) | done |
| B1b | Reading and playing progress stored in the index (`ProgressStore`, API unchanged), one-time import of the JSON files (left untouched), `App.data_dir` | done |
| B2a | Scanner: background incremental walk, names and folders give title/series/number/album (`kurokkuwa_media.scanner`) | done |
| B2b | Enrichment: comic page counts (zip directory), duration and tags of sounds and videos (ffprobe), trickled in the background (`kurokkuwa_media.enrich`) | done |
| B3a | Pick protocol module `kurokkuwa_media.pick`: request, command line, result file, child state | done |
| B3b | Explorer side: `--pick` (restricted actions, banner, dimmed files, Enter/Start/Esc) and `--select PATH` | done |
| C1 | Comics app: window, shelf of covers from the index, scanner and enrichment running | done (the library proposal `COMICS-LIBRARY.md` refines the next steps: L2 onwards) |
| D | **Gallery** app (wall, albums, slideshow), replaces the stopgap | |
| E | **Player** app (library, now playing, queue, shuffle/repeat) | |
| F | **Videos** app (posters, continue watching, playback) | |
| G | Polish: associations, French catalogs, docs, device notes | |

