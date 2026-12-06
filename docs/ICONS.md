# File icons (proposal, validated in part)

Status: **built (I1–I4); device trials pending** (ids: `kurokkuwa_core/file_icons.py`; drawing: `kurokkuwa_ui/fileicons.py`, `iconshapes.py`). I3 is under way: list rows and grid tiles of Files show icons (setting `general.icons`, in Interface: it covers every app that lists files); the parent column and the title of the preview do too. The padlock of the vault is not drawn: the discreet "vault" note already says it. A row of 18 px or more gets the smallest icon (14 px). Decided so far: one icon language per skin (asked for by the owner), and the selection mark as a
badge on the icon (option B, 2026-12-06). Not started in code. Pictures: the private artifact « Proposition d'icônes de fichiers ».

## Principle
The explorer has no icons today. One vocabulary (a shape per kind of file, the same meaning everywhere), drawn three times,
once per skin. A skin made from JSON takes the icons of its `base`; a skin made in code declares its `icon_style`.

| Skin | Writing | Colour |
|---|---|---|
| `silkscreen` | hairline technical drawing (1.5 px at 48), sharp corners, registration marks; an accent band engraves the type (CBZ, MP3…) | ink + the variant's accent |
| `phosphor` | whole pixels on a character-cell grid, no smoothing; types without a clear drawing carry their code as text | the one phosphor colour |
| `swiss` | solid pictograms, no outline, symbols cut out in the paper colour; no label | ink for files, accent for folders |

Colour never tells the types apart (shape does); it stays the skin's own.

## Selection (decided: B)
- Nothing selected: no mark and **no empty column** (done: `Columns.marking`).
- Something selected: every row gets a badge on the corner of its icon: a ring (not selected) or a filled disc with a tick
  (selected). Sharp-cornered in silkscreen, round in swiss, a square of pixels in phosphor. Names do not move; the icon stays visible.
- Grid: the badge stays in the tile's corner, and shows only while something is selected.
- Rejected: A, a mark column that slides in (every row shifts when the first item is ticked).

## Where (priority)
1. Explorer: list, compact list, grid, parent column, preview without a thumbnail; states cursor, selected, cut, hidden, link.
2. Search, trash, duplicates, archive browsing, pick mode, places, folder lists of Comics and the Gallery.
3. Dialogs (delete, copy, move, rename, properties), progress of jobs, playlists.

## Edge cases to cover
Unknown, upper-case or missing extension; double extensions; links (arrow) and broken links; special folders (Music,
Pictures, Videos, Documents, Downloads, Comics, `.git`) with a symbol, no reading of the content; vault mark (a small padlock
on the icon, never while closed); special files; mounts; long names; enlarged text; below 14 px no icon; phosphor on whole
pixels only; contrast checks; a missing icon falls back to the neutral page *of the same skin*; load once per (skin, size,
colour), never open a file to choose an icon.

## Build plan
| Step | Content | Check |
|---|---|---|
| I1 (done) | `file_icons.icon_of` : about 330 extensions and the special folders → one of 51 ids; `filekinds` is untouched | every extension has an id; every extension the viewers know gets a real icon |
| I2 (done) | three writings (`silk`, `pix`, `solid`), `icon_style` on the skins, cached `skin_icon(skin, id, px)`; none under 14 px (under 16 for pixels); the engraved letters from 28 px, the written types of phosphor from 32 px (drawn as bitmaps below) | 51 kinds × 3 skins × variants × 7 sizes, none blank, none alike |
| I3 (done: rows, compact rows, tiles, parent column, preview title; no padlock, the "vault" note stays) | explorer with the states (cut and hidden faded, link arrow) and the badge on the icon; no icon when the row is under 14 px (a large low-density screen keeps names only) | `tools/shots.py` + the device |
| I4 (done) | Silent Fill rows (file by name, note = text, link = web page); trash, picker and search results are the explorer, so they already had them; Comics and Gallery show covers, not rows; `file_icons.py` moved to `kurokkuwa_core` so every app may use it | skins contract + shots |
| I5 (reduced) | the on/off setting exists (`general.icons`); what is left is the device trials | `~/docs/ESSAIS-APPAREIL.md` |

Every step is checked with the pictures of all use cases in every skin (rule 9 of `ETAT-INTERFACES.md`).

## Decided with the owner (2026-12-06, « ok » to the recommendations)
- Extension label inside the icon: kept (silkscreen band, phosphor text, none in swiss).
- Special folders get their own symbol.
- The « type » column of the wide list stays.
