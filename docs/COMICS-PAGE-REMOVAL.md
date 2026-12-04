# Comics — removing pages from a comic (proposal, to review before any code)

Status: **approved**, R1 to R4 done (`comic_edit.py`, `tests/test_comic_edit.py`). Open points below took the recommended answers. Fits milestone C (Comics app) and the existing comic viewer.

## 1. Goal
Select several pages of a comic and remove them from the file in one go (scans, ads, duplicates, credits pages).

## 2. Scope
- **Zip comics only** (`.cbz` that `zipfile.is_zipfile` accepts). `.cbr` / `.cb7` are read through 7z and cannot be
  rewritten safely: the action is shown disabled with the reason, never hidden.
- Pages are removed from the archive; non-page members (`ComicInfo.xml`, other files) are kept.
- Out of scope for version one: reordering, cropping, undo after the backup is gone.

## 3. Pure module `kurokkuwa_media/comic_edit.py` (no Pygame, tested on temp folders)
- `remove_pages(path, members, backup_dir) -> RemovalResult`
  1. refuse if the file is not a zip, is not writable, or `members` would leave no page;
  2. copy the original to `backup_dir` (unless the setting says no backup);
  3. write a new zip next to the original (`.name.tmp`), copying every other member **as stored** (no recompression,
     same compression type, same order, same timestamps), update `ComicInfo.xml` `PageCount` if present;
  4. verify the new zip (`testzip`, member count = old − removed);
  5. `os.replace` over the original (atomic). On any error the temporary file is deleted and the original is untouched.
- Removal is by **member name**, never by page index, so a stale index cannot delete the wrong page.
- A free-space check comes first (needs about the archive size, twice with a backup on the same disk).

## 4. Interface (buttons first, adaptive, themable)
Two ways in, one confirmation:
- **Reader**: a "Pages" action opens a **page grid** (thumbnails from the existing thumbnail cache, current page
  highlighted). A, or a long tap, toggles the selection of a thumbnail; a counter shows "N selected".
- **Grid actions**: select all / none, invert, "from here to the end", "remove selected…".
- **Confirmation**: "Remove N pages from *name*? A copy is kept in *backup folder*." Buttons Remove / Cancel, default Cancel.
- Shortcuts help is on demand, like the other screens. All strings in the French and English catalogs.
- The shelf of the Comics app offers the same action on the selected comic (opens the same grid).

## 5. After a removal
- The viewer reopens the book at the nearest remaining page (same member if still there, else the previous one).
- `ReadingProgress` for that comic is remapped by member name; the index row (page count, cover) is refreshed through
  the enrichment, and the thumbnail cache entries of the file are invalidated (the cache key includes the mtime).
- If the cover page was removed, the cover is recomputed.

## 6. Settings (organised, with reasonable defaults)
Category Media > group "Comics library" (shared with the shelf settings: Comics already holds the most settings allowed and Media the most groups):
- *Keep a backup before removing pages*: on (default).
- *Backup folder*: fixed, `comic-backups` in the shared data folder (`comic_edit.backup_folder()`). The registry has no
  folder setting kind yet; it becomes a setting if the picker is wired to one.
- *Keep backups for*: 30 days, then the oldest are purged at start (or "never").
- *Confirm before removing*: on (default).

Also in Comics > Pages: *Size of the page grid* (small, medium — default, a little above the wall's medium — or large), changed
in the grid with `+` / `-`.

## 7. Tests
- Zip with 10 pages + `ComicInfo.xml`: remove 3 → 7 pages, other members byte-identical, `PageCount` updated.
- Failure in the middle (injected error): original unchanged, no temporary file left.
- Not a zip / read-only / removing every page / unknown member name: refused with a clear reason.
- Backup present and identical to the original; no backup when the setting is off.
- Progress remapping and cover recomputation; contract test for the new skin hooks of the page grid.

## 8. Steps
| Step | Content |
|---|---|
| R1 | `comic_edit.remove_pages` + tests (no interface) — done |
| R2 | Settings (`comics_library.backup`, `comics_library.backup_keep`, `comics_library.confirm`) and backup purge (`purge_backups`, to be called when the app starts) — done |
| R3 | Page grid layer with multi-selection, wired to the reader (`P`) — done, in the explorer's viewer |
| R4 | Post-removal refresh — done for the reader (rebuilt on the new file, progress recorded); thumbnails refresh by themselves (the key holds the mtime); the shelf's index row refreshes with the Comics app (C1) |
| R5 | Entry from the shelf, catalogs, screenshots at four sizes, docs |

## 9. Points to decide
1. Backup **on by default** (recommended) or off?
2. Backup in a **central folder** (recommended) or next to the file (`name.cbz.bak`)?
3. Should `.cbr` / `.cb7` offer a **conversion to cbz** later, or stay read-only?
4. Page grid reachable from the reader only first (recommended), or from the shelf too in version one?
