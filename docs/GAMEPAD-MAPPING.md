# Gamepad — free mapping in every view (proposal, to review before any code)

Status: **proposal** (2026-12-04). Builds on the per-console mapping of 2026-12-04 (`DECISIONS.md`).

Owner: « on va développer une fonctionnalité pour mapper à loisir le gamepad dans les différentes vues, console, launcher,
chaque app, autre ? dans l'écran de mapping ils seront nommés a,b,x,y,l,r,select,start, on pourra ajouter des combinaisons ».
`Fn` is left out (the keyboard's firmware never sends it).

## 1. Views (where a mapping applies)
```
base                         what every view starts from
├─ console                   text console without a home
│  └─ program: nano, claude… (optional, phase 4)
├─ launcher                  the home screen
├─ zettai apps  └─ one app   └─ one screen of the app (viewer, player…; optional, phase 4)
├─ terminal     └─ one app
├─ other apps   └─ one app (Firefox, Obsidian…)
└─ graphical                 graphical console without a home
```
Profiles are **sparse**: a view stores only what differs from its parent; each line is *inherited*, *nothing* or *set*.
(Today a copy of the whole profile is made on the first edit, so later changes of the parent do not reach it.)
The login screen and consoles of other users use the system default.

## 2. Triggers and actions
Buttons: `a b x y l r select start`.

| Trigger | Example | Phase |
|---|---|---|
| button | `a` | 1 |
| gamepad + gamepad (the first one held) | `x+a`, `select+y` | 1 |
| keyboard modifier + button | `ctrl+a`, `alt+b`, `shift+y`, `ctrl+shift+x` | 2 |
| long press | `start (long)` | 3 |

Any button may be the held one, several per view (today: one). A button that starts a combination sends its own key on
release; the others stay immediate.

Actions: a key or key combination (captured or picked); nothing; inherit; home; close the app; previous / next / given
console. **Not proposed**: running a command (a root service must not run user commands; it would need a user-side agent).

## 3. How it works
- One user file, `~/.config/zettai/gamepad.json`, holds every view, console included (no more `sudo` to change it).
- The service resolves the mapping. A home only publishes *what is in front* (app, family, raw) for its console; without a
  home the service uses the user's `console` view. It reads the user's file only for consoles that user owns, with the
  same checks as the published state, and reloads it on change: an edit applies everywhere at once.
- `/etc/gamepad-keys.conf` remains the system default (login screen, no user file).
- Keyboard combinations: the service also reads the keyboard, and only follows Ctrl, Alt, Shift.

### Safety
- Rescue chord, never remappable: `select+start` held 3 s = factory mapping until the next boot or until released again.
- Raw mode keeps its exit chord.
- The editor warns before saving a view with no way to confirm, go back or go home.
- A broken or unreadable file: defaults, with the reason shown by `padcheck`.

### The modifier leak (decision needed)
A keyboard modifier is received by the app as it is pressed. `ctrl+a → F5` would arrive as Ctrl+F5.
- **A. Read only (recommended to start):** keyboard untouched; the editor says « the app also receives Ctrl ».
- **B. Grab and relay the keyboard:** exact result; a fault of the service touches all typing. Needs a systemd watchdog
  (a hung service is killed, which releases the keyboard).

To confirm on the device before phase 2: labwc groups the keyboards (`wlr_keyboard_group`), so a modifier of the keyboard
should combine with a key of the gamepad. Try: in Firefox, hold Shift and press Y (Tab): the focus should go backwards.

L and R: keys are added to the click. Replacing the click would need the same grab-and-relay for the trackball; not
proposed now.

## 4. The editor
An app « Gamepad » (launcher entry; the launcher's « Gamepad… » opens it on the current app).
```
 Gamepad                                  View: Firefox (inherits Other apps)
 ─────────────────────────────────────────────────────────────
  a            Enter                         inherited
  b            Esc                           inherited
  x            Home                          inherited
  y            Ctrl+T                        set here
  l            click only                    inherited
  r            click only                    inherited
  select       —                             inherited
  start        —                             inherited
 ─ Combinations ──────────────────────────────────────────────
  x + a        Ctrl+C                        inherited
  ctrl + b     F5                            set here
  + Add a combination…
```
Add: « press the combination » (the buttons and the keyboard are read directly, the mapping is suspended meanwhile), then
pick or capture the action. Also: reset a line, reset a view, copy from another view, test mode (shows what is received and
what would be sent). `pad` stays as the console editor of the `console` view (same file).

## 5. Putting it in service
| Phase | Content |
|---|---|
| 0 | Device check of the current version; Shift+Y try; remove the transition code (`write_map`, `legacy_pid`) |
| 1 | New file and migration, resolution in the service, gamepad combinations, console view, editor, rescue chord, `padcheck` |
| 2 | Keyboard combinations (A or B) |
| 3 | Long press, copy between views, export / import |
| 4 | Per console program, per screen of a zettai app |

Migration: `launcher-pad.json` and `/etc/gamepad-keys.conf` are converted once into the new file, originals kept. One
`sudo` install of the service per phase that changes it; then no `sudo` to edit mappings.
Tests: pure resolution (every view, inheritance, combinations, order of presses and releases, console switch in the middle),
file checks, editor state, two homes in headless compositors; then a checklist on the device.

## 6. Questions
1. « Different views »: per app is enough, or also per screen inside an app (comic viewer vs shelf)?
2. Console: one mapping, or also per program (nano, claude, tmux)?
3. Modifier leak: A or B?
4. Which combinations do you want first, and for what?
5. Long press: wanted?
