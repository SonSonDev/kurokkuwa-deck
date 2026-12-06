# Vault (proposal, to review before any code)

Status: **V1, V2 and V3 done** (2026-12-04): the code, the state, the prompt, the settings, and **whole applications** (the
second « ok » took the recommended order, applications before Comics). V2 (comics) followed. V4 and later are still proposals. Replaces section 7 of `COMICS-LIBRARY.md`; section 8 (the seams
already built into Comics) stays valid.

Working assumptions (the recommendations, taken after the owner's « ok »; any of them may be changed):
level 1 first; whole applications and chosen comics, tags, collections and folders can be locked; whether the vault shows
itself while locked is a setting.

## 1. What it protects against
| Level | Protects against | Does not protect against |
|---|---|---|
| **1. Hide and ask** (this proposal) | someone who borrows the console and uses the Kurokkuwa apps | a terminal, another program, a copy of the SD card |
| **2. Encrypted folder** (later, own decision) | also theft of the console or card while closed | an open vault, traces kept outside it |

Level 1 is not security against a determined person, and the help text in the app must say so.

## 2. Behaviour
- Locked, a protected thing **does not exist on screen**: no tile, count, cover, history, recent entry or search hit; no
  « locked » placeholder.
- **Rules**: a comic or file, a folder (all below it), a tag, a collection, an application. A thing is protected if any
  rule matches. Put in or taken out from the actions menu (« Put in the vault », section Organise), only while unlocked.
- **One code for the device**, shared by every app.
- Unlocked things carry a discreet mark (setting, on by default).

## 3. The code
The prompt records **chords**, as the shortcut editor does: Enter validates, Esc cancels, Backspace erases the last one.
So a gamepad sequence of arrows and a typed passphrase are the same mechanism, with no separate setting.
- The default gamepad mapping gives an app only the arrows, Enter (A), Esc (B) and F1 (Select); X and Y are unmapped. A
  button code is therefore made of arrows. Minimum length 6 (4096 combinations).
- Stored as a salted `hashlib.scrypt` hash, file mode 600. Never logged, never shown (dots only).
- After 3 wrong codes the wait doubles each time (1 s up to 5 min); the count survives closing the app.
- Forgotten: delete the vault file from a terminal. That is the accepted limit of level 1.

**One gesture** (`vault.toggle`, remappable, default `ctrl+alt+v`): locks an open vault, asks the code of a closed one,
chooses a code when there is none. The same shortcut or Esc closes the prompt. For the gamepad, the owner binds a
combination to that chord in the mapping editor. `select+start` is **not** usable (rescue chord): this corrects the older
proposal.

Inside a text field or while a shortcut is being captured, keys belong to the field: the gesture does nothing there.

## 4. State and relocking
- State in `$XDG_RUNTIME_DIR/kurokkuwa/vault.json`: an expiry on `CLOCK_BOOTTIME` (ignores clock changes) and the time
  slept so far: **any sleep of the device locks**. No file, unreadable file or past expiry: locked; a reboot closes it.
  Blanking the screen without sleeping does not lock (only the inactivity delay does).
- Input in any app pushes the expiry back (written at most every 5 s). Reading by buttons counts as input.
- Without a runtime folder the state stays inside the app that opened it.
- (V2) Every open app watches the state and, on locking, drops protected pictures from memory and the screen.

| Setting (group « Vault ») | Default | Choices | Since |
|---|---|---|---|
| Set or change the code… | | | V1 |
| Lock after inactivity | 10 min | 1, 5, 10, 30 min, never | V1 |
| Lock when an app closes | off | on, off | V1 |
| While locked, the vault is | invisible | invisible · listed in menus | V1 |
| Reading when it locks | finish, lock on leaving | finish · close at once | V2 |
| Mark what is in the vault | on | on, off | V2 |

The settings of the vault show only when there is no code yet or the vault is open. « Listed in menus » adds « Open the
vault… » to the Actions menu; invisible also removes the action from the help and the shortcut editor while locked. The
documentation, the repository and the vault file itself still show that the feature exists.

## 4b. Whole applications (V3, done)
- A rule is the window class of an application (`StartupWMClass`; its name when the entry declares none). Put in or taken
  out while open: the app's own Actions menu, or the launcher's for the selected entry.
- An app that cooperates (`AppShell.vault_id`, `guard_vault`, `watch_vault`: Files, Gallery, Comics, Silent Fill, and
  applications outside this repository) shows only the prompt while locked: nothing is drawn behind it and no key, text
  or ball movement reaches it. At the start, Esc ends the app. Under a running app, Esc only clears what was typed and the
  quit key leaves (an app with unsaved work then asks, behind the prompt: unlock to answer).
- Other programs can only be left out of the launcher: started elsewhere, they open.
- The launcher drops a locked app from the grid, the hidden apps, the recent apps, the header, its notices and the gamepad
  views; it keeps its place in a custom order.
- A damaged vault file: every cooperating app that asks stays locked; the launcher cannot know the names and lists them all.
- Limits: pictures stay in memory behind the prompt; work already running (downloads, scans) goes on; the system's window
  switcher still shows the window and its title; entries in other menus are untouched. No log filter: paths in an
  unexpected error may still be written.

## 4c. Comics (V2, done)
- Held: a comic or several, the folder of a comic (all below it), a tag, a collection. Chosen with `shelf.vault`
  (Alt+V, Actions menu → Organise), which exists only while the vault is open: on a comic or a selection, on a tag in the
  Tags view, on a collection in the list. The same choice takes it out.
- Rules sit beside the code in `vault.json` (`kurokkuwa_core/vault_rules.py`); tags and collections by name, whatever
  the case. Renaming a held tag, namespace or collection while open keeps the rule; deleting drops it. A namespace with a
  held tag cannot be renamed while locked. Path rules follow the moves the comics scan finds and conversions to CBZ.
- Locked: not on the shelf, in counts, continue reading, recent, favourites, tags, Tab completion, collections or the
  folders screen. `comics FILE` of a held comic asks the code once; Esc ends the app.
- When it locks: dialogs and menus close, a tag filter naming a held tag is dropped; a held comic being read follows
  « Reading when it locks » (finish · close), and the owner's own shortcut in that window always closes it.
- Covers: the cover and thumbnail caches are cleared when more becomes held while Comics runs, and no cover of a held
  comic is written. A comic tagged elsewhere while Comics is closed keeps a cached cover until the cache is cleared.
- Limits until V4: the explorer shows the files and makes its own thumbnails; a move made there is followed only when
  the comics scan can pair it; the copies folder, the trash and logs are not filtered.

## 4d. The explorer (V4, first part, done 2026-12-05)
- Held files and folders are put in or out with `browser.vault` (Alt+V, Actions menu → Favourites and tags): the item or
  selection, or the folder being shown. Offered while open (with no code yet, it first asks to choose one).
- Locked: not in the lists, the parent column, folder previews, Tab completion, « Go to », search or any list drawn by the
  browser; links leading into something held are hidden too; a tagged folder holds all below it. A held folder being shown
  is left for the closest visible one, and the way back is forgotten. Previews and thumbnail and cover caches are cleared,
  a held clipboard and held background music are dropped, dialogs and viewers close.
- With an editor or a running job open, nothing is closed: the whole window waits behind the prompt.
- Moves and renames made in the explorer carry the path rules along. `kurokkuwa FILE` of a held file asks the code.
- Every folder scan (search, kinds of files, the picture wall, the Gallery app) skips what is held, through links too; the
  trash screen does not list an item whose original place is held (emptying it still empties it, silently).
- The duplicates finder skips what is held, folders and single files.
- What was unpacked from an archive to be opened (`archive-open` cache) is removed when the vault closes (unless work is
  open: then nothing is closed). The list of tags leaves out held tags and does not count held files. Open, held things
  carry a discreet mark beside the row (`vault.mark`, already a setting).
- Nothing is left of V4; V5 is the trial on the device. Copying, moving, deleting or archiving a folder that contains held things is **not** refused: the owner chose to let it happen silently (2026-12-06).

## 5. Where a protected thing can leak (inventory)
| Place | What leaks | Treatment |
|---|---|---|
| `media.db` (index, reading places) | titles, paths, progress | file stays; every screen reads through the gate |
| `library.db`, its JSON export | tags, collections, rules | gate on screen; export only while unlocked |
| `~/.cache/kurokkuwa/covers`, `thumbs` | pictures | protected items never written to disk; both caches cleared when a rule is added |
| `~/.cache/kurokkuwa/archive-open` | files extracted from archives | purged on locking |
| `comic-backups` | copies from page removal | follow the rules of the original |
| Trash (explorer and system) | deleted protected files, with their paths | an item whose original path is protected is hidden |
| `~/.cache/kurokkuwa/*.log` | paths in messages | a filter replaces protected paths |
| Window titles, toasts, running and recent apps | names | none for protected things or applications |
| Pick results, clipboard of the explorer | paths | not offered while locked; emptied on locking |
| Other programs (`~/.cache/thumbnails`, their recents) | anything | **out of reach** at level 1, stated in the help |

## 6. Cases
| Situation | Behaviour |
|---|---|
| Several apps, several consoles of the same user | one shared state; all follow within a second |
| `comics FILE`, « Open with », bookmark | prompt once; refusing opens nothing and names nothing |
| Locked application started from a terminal or menu | prompt; refusing exits quietly |
| Locked application already running when the vault locks | its window shows the prompt only, nothing behind |
| Protected file renamed or moved by the explorer | path rules follow (`Library.moved`) |
| Moved by another program | path rule lost; **a tag rule follows what the scan can pair** (same size and time): recommend tags |
| Moved into a protected folder | protected at once |
| New file in a protected folder | protected from its first appearance (the rule is checked, not stamped on files) |
| Tag used as a rule: renamed, merged, deleted | needs the vault unlocked |
| A held folder deleted for good (Delete, « Delete for good » in the trash, emptying it, retention) | its path rule is dropped at once, open or closed, unless a copy of it is still in the trash; only what the app saw deleted, never a path merely missing (a drive may be unplugged). Put in the trash, the rule stays so that a restore is held again. Deleted outside Kurokkuwa: the rule stays |
| Rules damaged or unreadable while a code exists | everything the vault applies to stays hidden, with a message to repair |
| Copy, move or delete of a parent folder while locked | **done as usual, silently**, hidden things included (owner, 2026-12-06: no refusal) |
| Name collision with a hidden file while locked | the usual « name taken » (the file system is the truth) |
| Rescan, enrichment, cover workers | run as usual but publish nothing protected |

## 7. Code shape
- `kurokkuwa_core/vault.py` (pure, V1): code hash and check, delay after errors, state and expiry; later rules and `visible(path)`.
- `kurokkuwa_ui/vault_actions.py` (V1): what every app does with it, mixed into `AppShell`.
- Rules (V2) beside the code hash in `vault.json`, in the shared configuration folder (mode 600), not in `library.db`: a library
  export or import never carries or drops them. Path rules are rewritten by the same calls as `Library.moved`.
- `kurokkuwa_ui/vault_layer.py`: the prompt, drawn by a new skin hook, covered by the contract tests.
- Comics: `VaultGate` behind the existing `Catalogue`. Explorer: the same gate in listing, search, preview, favourites,
  tags, trash. Launcher: entries of locked applications are filtered.
- Applications outside this repository use the same public module to declare themselves lockable.
- An architecture test lists the screens that show files and fails when one does not go through the gate.

## 8. Milestones
| | Content | Visible result |
|---|---|---|
| V1, done | core module, prompt, settings, lock by the same shortcut | a code that opens and closes, nothing protected yet |
| V2, done but backups | Comics: gate, rules, caches, backups, `comics FILE` | comics, tags, collections, folders can be hidden |
| V3, done but the log filter | launcher and `kurokkuwa` log filter; whole applications | applications can be hidden |
| V4, done | explorer: listing, search, preview, completion, putting in and out, wall, trash, duplicates, archives, tags, mark (4d) | no way round through the explorer |
| V5 | trials on the device | |
| V6 | level 2, separate proposal | |

From V4 on, the explorer hides what Comics hides.

## 9. Level 2 (notes for later)
The card is not encrypted; neither `gocryptfs` nor `fscrypt` is installed; the processor reports no AES instructions, so
`gocryptfs` with XChaCha would be measured first. A button code is far too short to encrypt with (a copy of the card can
be tried without limit): a real passphrase is needed, and losing it loses the files.

## 10. Left for the owner
1. Try it on the device, then the explorer (V4)?
2. Which gamepad combination for `ctrl+alt+v`?
3. Level 2: wanted at all?
