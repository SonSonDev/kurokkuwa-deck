# Comics — a library, not a file viewer (proposal, to review before any code)

Status: **approved** (the owner's answers: as recommended). **L0 to L6 done** (2026-11-30 and 12-01), with the revisions of section 0; left: the vault, when asked, and what the owner finds on the device. Replaces the "C1 shelf" paragraph of `MEDIA-APPS.md` section 6
and builds on its sections 3 to 5 (shared index, scanner, pick mode). Page removal (`COMICS-PAGE-REMOVAL.md`) plugs into it.

## 0. Revisions after the first tries (2026-11-30) — they win over the text below
- **No guessed series.** The owner groups with tags, such as `serie:berserk`. The series inferred from file names and folders,
  the Series view, the series page, `SeriesEntry`, the « Series, then number » sort and the planned `overrides` table
  (series, number, title) are **gone**. The shelf shows a comic's own title; the default order is by title (numbers compared
  as numbers). The Tags view (next) lists `serie` → `berserk` → its comics and takes the place of the Series view.
- **Tags are added and removed with a checklist, not typed**: A checks or unchecks a tag for the comics aimed at (« some of
  them » when a selection is mixed); the last row makes a new tag in two steps (namespace from a list, then the value typed
  with Tab completion).
- **The Tags view** (rail, `V`) is done: a two-level list (namespaces, then the tags of one, after « All of serie »), each row
  with the colour of its namespace, ending with a **« No serie » row** (the comics that have no tag in that namespace; hidden when there are none; « No plain tag » for the plain ones); Enter on a tag, on « All of … » or on that row shows those comics on the shelf (`#serie:berserk` in the
  bar); Esc or left goes up a level. Managing: `F2` rename a tag or a whole namespace (an existing name merges), `Alt+M` merge
  into another tag (a list), `Delete` (asks first, Cancel by default), `C` next colour of the namespace (cycles the eight slots
  then back to the usual one); all also in the Actions menu, section Tags. Filtering by tag in the Library view is still `G`
  (typed; it also accepts a minus: `-artist:*` is no artist, `-sci-fi` not that tag). Not yet: protecting a tag that is a vault rule (no vault yet).

- **Collections (L4) are done**: a view in the rail (list of collections with their counts and a « New collection… » row; Enter
  opens one, Esc leaves it). `A` adds the comic under the focus, or the selection, to a collection chosen from a list (or a new
  one); the sheet has the same row. Inside a collection `R` carries the focused comic (arrows move it, A drops it and writes
  the order, B puts it back), `Delete` takes the selection out (the comics stay in the library), `F2` renames the collection.
  On the list, `F2` renames and `Delete` deletes a collection (asks first). A comic may be in several collections. They live in
  `library.db` (migration 3) so moving or deleting a file in the explorer is followed, and the library export carries them. The
  gate hides comics from a collection and from its count, and a hidden comic keeps its place behind the shown ones.

- **After the first tries on the device (2026-12-01)**: titles drop everything between `[]`, `()` and `{}`, nested too, and a stray
  bracket (the old rule stopped at the first closing bracket of any kind and left a `]` at the start); the titles already in the index
  are made again once (`DESCRIBE_VERSION`, what was read from the files is kept). The **whole file name** of the focused comic is in
  the footer, on the sheet and under the title of the tag checklist, to help placing tags. The comics of **one tag** can be
  put in an order of their own: filter by exactly one plain tag (`G`, or from the Tags view) and carry them with `R` as in a
  collection (the order is kept in `library.db`, migration 4; comics tagged later come after). A file that is **moved or renamed**
  keeps its tags, favourite, collections and reading place: the scan pairs a vanished path with a new one that has the very same
  size and modification time (and no twin), and the app carries the library data to the new path.

- **Archives (2026-12-01)**: Settings → Comics library → « Also list .zip, .rar and .7z » (off by default) lists plain archives
  too, and keeps only those that hold pages (an archive with none stays out: the count read in the background decides);
  `comics FILE.zip` reads one at once. The sheet and `K` offer **Convert to CBZ…**: a new `.cbz` beside the archive (a zip is
  copied as it is, a RAR or 7z is written page by page, not recompressed; a taken name gets a number; nothing is overwritten),
  checked before anything else; the original is kept, or moved to the folder of copies (`comic-backups`, purged as set).
  Tags, favourite, collections, the order under a tag and the reading place go to the new file.

- **The menu (2026-12-01)**: the rail moved to the left and became the main menu (Continue reading, Library, Collections, Tags,
  Recent, Favourites): it holds the focus first, the grid beside it previews the highlighted view, **A or right enters the
  grid and only B or Escape leaves it**. « Continue reading » is a view of that menu (it is no longer a row above the library).
  Shown from 640 units wide; `V` cycles the views on narrower windows. See `DECISIONS.md`.

## 1. What the owner asked
1. Comics is a **library dedicated to comics**, with an excellent UX, yet consistent with the other apps.
2. The owner can **tag, sort, organise and order** comics.
3. A **vault** will come later (restrict access to some files, folders, applications): propose a clean, efficient,
   unobtrusive UX for it and **build Comics so that adding it later is cheap**.

## 2. Principles
- **Nothing about files on screen**: no paths, no folder tree, no extensions. The unit is a comic, then a series.
  (The explorer stays the place to move and rename files; Comics can hand a comic over to it: "Show in explorer".)
- **Pick up and read in two presses**: the home screen answers "what do I read now?" before anything else.
- **Everything with the buttons**: D-pad moves, A opens, B goes back, Y opens the actions menu, X is the launcher's
  (see `~/docs/ETAT-INTERFACES.md`). Every action is also in the menu, remappable, with contextual help on demand.
- **Adaptive**: wide (landscape), compact (800x480), portrait; the layout follows the window, never fixed sizes.
- **Options over guesses**: what cannot be judged without the device (cover size, density, default sort) is a setting.
- **The index is a cache, the owner's choices are data**: rescanning must never lose a tag, a custom order or a
  collection; those live in tables the scanner never touches.

## 3. Screens
```
Home ─A→ Series ─A→ Comic sheet ─A→ Reader (existing) ─P→ Page grid (existing)
 │ rail: Library · Series · Tags · Collections · Recent ·(later: Vault)
 └ Y: actions menu        Select (Space/X+A): organise several at once
```
**Home** (wide): a side **rail** (Library, Series, Tags, Collections, Recent), a top row **Continue reading** (covers with a
progress bar, most recent first, A resumes at once), then the **shelf** of the chosen view. Compact: the rail becomes a
title bar you cycle with L / R; portrait: two columns of covers. A thin strip under the shelf shows the focused comic
(series, number, pages, progress, tags).
**Series page**: header (cover, title, count read / total, tags), the issues in reading order, "Continue" button first.
**Comic sheet** (a light layer, not a screen): big cover, facts, tags, collections it is in, buttons Read / Start over /
Mark read / Tags… / Add to… / Pages… (the grid) / Show in explorer. Skippable: a setting makes A on a comic read at once.
**Reader**: the existing one; B returns to where you came from; "next issue" at the end of a comic.
**Views** (rail entries): *Library* (everything, grouped by series or flat), *Series*, *Tags* (the tag cloud as a list with
counts; A opens the comics with that tag; several tags combine, AND by default, a toggle for OR), *Collections*,
*Recent* (opened, added), and filters on any view: All / Unread / Reading / Finished.

## 4. Tags, sort, organise, order
- **Tags**: the same vocabulary as the explorer (`#word`, the `holiday -draft` edit syntax already written, one dialog).
  Tag one comic, a selection, or a whole series. Tag names complete as you type; a tag can be renamed or merged.
  **Decision (done in L0)**: move `kurokkuwa_files/library.py` (favourites, tags, SQLite, migrations, export/import) to
  `kurokkuwa_media` unchanged, so a tag means the same thing in the explorer, the gallery and Comics. The explorer keeps
  importing it from there; the tests move with it.
- **Namespaced tags** (two levels): `artist:mimo`, `parody:granblue`, `character:djeeta`, `language:french`, or plain
  `sci-fi`. A tag is one string; the part before the **first colon** is its namespace (lower case), the rest its value, so
  the table and the export format do not change and old tags stay valid (no namespace). Suggested namespaces when typing:
  `artist`, `group`, `parody`, `character`, `genre`, `language`; any other word works.
  - *Typing*: the dialog completes the namespace after a few letters, then the value among the values already used in it.
  - *Tags view*: two levels, namespaces first (with counts, plus "no namespace"), A opens its values, A again the comics.
  - *Filtering*: `artist:mimo` or a whole namespace (`artist:*`, "any artist"); several filters combine (AND, toggle for OR).
  - *On a comic*: the sheet shows its tags grouped by namespace; the shelf strip shows the first ones.
  - *Colour of a namespace*: each namespace has a colour, shown as a small band or dot on its tags (chips, tag view, sheet,
    shelf strip). It is a **palette slot** (eight named slots), never a raw RGB value: each skin paints the slots with colours
    it has checked for contrast (the contract tests cover every skin and variant), so a colour is always readable and fits the
    look; a monochrome skin renders slots as intensities or marks. The name is always written too: colour never carries the
    meaning alone. Without any setup every namespace already has one (the usual ones have fixed defaults, others get a slot
    from a stable hash of their name); the owner changes it from the namespace's Y menu (choose among the eight, or reset).
    A setting turns colours off. Stored in a small `namespace_colours(namespace, slot)` table of the library (one migration).
  - *Managing*: rename or merge a value **or a whole namespace** (`artist:` to `author:`), same confirmations as below.
  - *From the file* (a setting, off by default): suggest tags from `ComicInfo.xml` (Writer, Penciller → `artist:`,
    Genre → `genre:`, Characters → `character:`, LanguageISO → `language:`), accepted with one press, never applied silently.
  - Deeper levels (`a:b:c`) stay possible later: only the first colon splits today, the rest is the value.
- **Tag management**: a Tags view lists tags with counts; rename, merge into another, delete (with the number of comics
  touched, confirmed). A tag that is a **vault rule** cannot be renamed, merged or deleted without the vault code.
- **Favourites** (★) are the same table: a view "Favourites" in the rail.
- **Sort** (a menu, remembered per view, direction toggle): title, series then number (default for a series), recently
  added, recently read, progress, page count, rating (later), **custom order**.
- **Organise**: *Select* mode (Space, then move), then the actions: Tag, Add to collection, Mark read/unread, Set series,
  Set number, Remove from library (hides it: the file is untouched; "Move to trash" is a different, confirmed action).
  Series are inferred (ComicInfo.xml, then folder, then file name); the owner can **override** series, number and title of
  a comic, or merge two series. Overrides are kept apart from the scan results.
- **Collections** (reading lists): named, ordered lists of comics from any series (e.g. "To read", "Summer 2026"). A
  collection has a **manual order**: in order mode (Y → Reorder) a comic is *grabbed* with A, moved with the D-pad, dropped
  with A; B cancels. The same mode orders the issues of a series when the numbers are wrong ("custom order").
- **Smart views** (later, not v1): saved filters ("unread and tagged #sci-fi").
- **Page removal** is an action of the comic sheet and the reader, as already built.

## 5. Data (shared `media.db`, new migrations; the scanner only writes `items`)
```
overrides(path PRIMARY KEY, series, number, title)             -- the owner's corrections of the scan
collections(id, name, kind, position)  collection_items(collection_id, path, position)
view_state(view, sort, direction, filter, group)                -- the sort and filter last used per view
```
Tags and favourites: `library.db` as today, moved with its module. Paths are the key everywhere, as already in the
index and in the explorer's library; the explorer's move/rename already updates them (`moved`), and Comics must call the
same function when the owner moves a comic. Progress stays in `progress`.

## 6. Code shape (consistent with `docs/NEW-APP.md`)
Package `kurokkuwa_comics` like Silent Fill and the launcher: `actions.py` (actions, contexts, menu groups: 3 to 7
rubriques), `catalogue.py` (**pure**: queries, grouping, sorting, filtering, overrides, collections; no Pygame),
`state.py` (one pure state per screen), `shelf.py` (view models), `screen.py` (geometry), `app.py` (window, loop).
New skin hooks with defaults and contract tests: `paint_shelf_tile` (cover, title, progress, badges), `paint_rail`,
`paint_comic_sheet`. Settings group "Comics app": cover size, density, series grouping on/off, sheet or read at once, default
sort. French catalogue, screenshots at the four sizes for every skin, headless tests, temporary folders only.

## 7. The vault (later) — UX proposal
*Replaced by `VAULT.md` (2026-12-04), which covers the whole device; kept as the first sketch.*

**Concept.** A vault is a **lock on things** (a comic, a series, a folder, a tag, a collection, an application). While
locked, those things are **simply not there**: no tile, no count, no cover, no recent entry, no search hit, no notification
line, no progress row. Unlocked for a while, they appear like everything else (with a discreet mark, a setting can turn
the mark off). No padlock icons scattered over locked areas, no "locked" placeholders: nothing to look at, nothing to ask.
**Putting something in.** The same *Organise* menu: "Put in the vault". A rule is stronger than a one-off: lock a folder
(everything below it), or a **tag** (a comic tagged `#private` is locked, whoever tagged it), or a collection. The
launcher can lock an application entry the same way; the explorer a folder.
**Unlocking without being annoyed**
- **One code for the whole device**, entered **with the buttons**: a sequence of 4 to 8 presses among D-pad, A, B, X, Y
  (fast, no keyboard, hard to watch). A passphrase on the keyboard is an alternative setting.
- **Where**: a discreet gesture opens the prompt anywhere (a chord such as Select + Start held, remappable; also in the
  actions menu under "Vault"). A wrong code says nothing more than "no" and waits longer each time.
- **How long**: unlocked **for the session of the device**, shared by all Kurokkuwa apps (one small state file in
  `$XDG_RUNTIME_DIR`, so unlocking in the launcher unlocks Comics too), and re-locked by: manual "Lock now" (one chord),
  an idle time (setting, default 10 minutes of no input), the screen locking or the machine sleeping, and optionally when
  leaving the app. Reading a comic never interrupts itself: the lock applies at the next list or app launch.
- **Opening a locked thing directly** (`comics FILE`, "Open with" from the explorer): the prompt appears once, then the
  comic opens; refusing opens nothing and says nothing about what it was.
- **Emergency**: "Lock now" also clears what is on screen at once (covers, thumbnails in memory).
**What it is, honestly.** Version 1 is an **access gate in the Kurokkuwa apps** (hide and ask), not encryption: the files stay
readable from a shell or another program. That is enough against a person who borrows the console, not against someone
who copies the SD card. A **hard vault** (files encrypted at rest, mounted on unlock, with `gocryptfs` or `fscrypt`) is a
separate, later decision with its own packages and risks; the design below keeps both open.

## 8. Building Comics so that the vault fits later (seams, cheap now)
1. **One door to the data.** Everything that shows a comic goes through `Catalogue`, which takes a `Gate` (default
   `OpenGate`: everything visible). Later a `VaultGate` answers `visible(path)` and `locked_paths()`. No screen queries the
   index directly (a test enforces it).
2. **Derived data goes through the same door**: counts, "continue reading", recent, search, tag lists, collection sizes
   and the series covers are computed from what the gate lets through, so nothing leaks through a total.
3. **Caches are keyed so they can be dropped**: thumbnails and covers of a locked item are neither shown nor kept
   readable; `ThumbCache` gets `forget(paths)` (also used when a file is deleted), called when the vault locks.
4. **Every entry point checks the gate**: opening a path from the command line, from the explorer, from a collection,
   a tag or a bookmark all call `gate.check(path)`; there is exactly one function that opens a comic.
5. **Locks are data, not code**: a future table `locks(kind, key)` (kind: path prefix, tag, collection, app id) read by
   `VaultGate`; adding it is one more migration. Comics does not write it yet.
6. **Lock state is a shared module**, `kurokkuwa_core.vault` (pure: code check, unlocked-until, idle timer), so the launcher
   and the explorer use the same one; Comics only calls `is_unlocked()` through the gate.
7. **Nothing the vault hides may appear in logs, toasts, the window title or the recent-files menus.**

## 9. Milestones (no durations promised; each ends with tests green, screenshots, docs, a small commit)
| | Content | Visible result |
|---|---|---|
| L0 | Move `library.py` to `kurokkuwa_media` (explorer unchanged) — done | none |
| L1 — done | `kurokkuwa_comics` skeleton, `Catalogue` + `Gate` seam, shelf of covers from the index, scanner and enrichment running, reader opened from the shelf | a shelf you can read from |
| L2 | Home: Continue reading row, rail, filters, sort menu, series page, comic sheet, `comics PATH`, launcher entry, pick mode for folders | the library screen. **Done so far**: `comics` command and launcher entry, `comics FILE`, filters, folders by pick mode, purge of old copies at start. **Also done**: the views (Library, Recent, Favourites; Series was removed again) with the rail on wide windows and `V` everywhere, the series page (Enter on a series, Esc back), sort menu (`O`, setting `comics_library.sort`), marking a whole series. The comic sheet (Enter on a comic: cover, facts, Read / Continue / Start over / Mark read / All the pages… / Show in the explorer; Space reads at once, the continue row always does; setting `comics_library.sheet`) and a slim top bar instead of the skin's big header. **L2 is done**; Tags and Collections join the rail with L3/L4 |
| L3 — step 1 (two-level tags, colours table, merge: `tagging.py`) and step 2 (tags `T`, favourites `Ctrl+D` with a drawn star, selection `S`/`Ctrl+A`, tag filter `G`, Favourites view, tags on the sheet) done; **left**: the two-level Tags view, tag management and colours on screen, overrides | Tags and favourites (dialogs with namespace completion, two-level tag view, tag management, multi-select tagging), overrides (series, number, title) | tag and correct |
| L4 | Collections and manual order (grab and move), views remembered | organise and order |
| L5 | Page removal wired into the sheet and the reader (R5), purge of old copies at start | clean up books |
| L6 — done | Polish: French, four sizes for every skin (`tools/shots_comics.py`: 3 skins, 4 sizes, 9 screens; draw tests at the four sizes), settings, device validation notes (`~/docs/ESSAIS-APPAREIL.md`, section 7) | |
| later | Vault (own proposal review, then `kurokkuwa_core.vault`, `VaultGate`, `locks` table, prompts) | |

## 10. Points to decide
1. **Rail + shelf** home (recommended) or a single scrolling page of sections?
2. **Comic sheet** before reading (recommended, with a setting to skip it) or read at once by default?
3. **Move `library.py` into `kurokkuwa_media`** so tags are shared by every app (recommended)?
4. **Series overrides**: kept in `overrides` (recommended) or written into the file's `ComicInfo.xml` (touches the files)?
5. **Remove from library** only hides the comic (recommended); deleting the file stays the explorer's job and goes to the trash.
6. **Namespaced tags** as `namespace:value` in the same string (recommended), or a table with a namespace column (a migration that rebuilds `tags`)?
7. **Vault unlock**: a button sequence as the main method (recommended) with the passphrase as an option?
8. **Vault scope in version 1**: a hide-and-ask gate in the Kurokkuwa apps (recommended), the hard vault left for later?
9. Anything to leave out of the first release (smart views, ratings, PDF in Comics)?
