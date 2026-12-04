# Gamepad — free mapping in every view (proposal, to review before any code)

> **Status (2026-12-04): phase 1 is written** (short and long presses, per-app views, new defaults, rescue, screen off).
> Phase 2 (views per program, typed commands, key sequences) is written for text consoles; terminals of a home, the tmux bar
> and the on-demand help are not. Implementation choices: `DECISIONS.md`.

## 0. The owner's answers (2026-12-04) — they win over the text below
1. Views **per app** (not per screen inside an app).
2. Console and terminal: a view **per program**. Wanted: at the shell, buttons that run commands (`claude`, `home`…); inside
   Claude Code, buttons for `Ctrl+O`, `Ctrl+C`…
3. **Combinations are not developed now**; kept as a possible improvement (sections 2 and 3).
4. Every button has a **short press** and a **long press** mapping.
5. Typed commands are on a **long press by default**, and that is **configurable**: any command can be put on a short or a
   long press, per button.

### Views per program
```
console | terminal  →  shell · claude · nano · … (any program) · else: the console / terminal view
```
The program is the one in front: with tmux, the active pane's command (seen on 2026-12-04: `claude`, `bash`); without it,
the foreground process of the console or terminal. A small user-side agent publishes it per console, as a home does; when
it cannot tell, the plain console / terminal view applies.

New action **type a command**: text, with or without Enter. Offered in the `shell` view only, and only while the shell is
known to be in front (never typed into another program). It is typed as keystrokes by the user's own console: nothing is
run by the root service. Open: clear the line first (`Ctrl+U`) or append to what is typed?

Proposed defaults (to discuss):

| Button | shell: short / long | claude: short / long |
|---|---|---|
| a | Enter / — | Enter / — |
| b | Ctrl+C / — | Esc / Ctrl+C |
| x | Tab / — | Tab / Shift+Tab |
| y | ↑ (history) / Ctrl+R | Ctrl+O / — |
| select | type `claude` + Enter / — | — / — |
| start | type `home` + Enter / — | — / — |

### Short and long press
- A button with no long mapping sends its key at once and repeats while held, as today.
- With a long mapping: the short action is sent on release; the long one as soon as the threshold is reached (setting,
  500 ms by default), once.
- A key meant to be held (a lone modifier) takes no long mapping.
- `l`, `r`: the click always goes through, so a long press would also be a drag; allowed only where they have keys.
- A view or program change, or a console switch, while a button is held: nothing more is sent for that press.

### The existing `x` held layer
It is a combination, and it conflicts with a long press on `x`. Proposed: remove it, its copy / paste moving to long
presses. Open.

### Phases (replace section 5)
0 device check, transition code removed · 1 new file and migration, resolution in the service, short / long press, views per
app, editor, rescue chord · 2 per program (agent, command typing) · later: combinations.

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
├─ kurokkuwa apps  └─ one app   └─ one screen of the app (viewer, player…; optional, phase 4)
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
- One user file, `~/.config/kurokkuwa/gamepad.json`, holds every view, console included (no more `sudo` to change it).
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
| 4 | Per console program, per screen of a kurokkuwa app |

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

## 7. Edge cases (study of 2026-12-04) and proposed handling

### Typing commands at the shell
| Risk | Handling |
|---|---|
| The keyboard layout (`us intl`, dead keys, another layout) changes the text typed as key codes | the user-side agent types with `tmux send-keys -l` (exact text); without tmux, key codes limited to characters safe in the layout |
| A script is running, or `ssh`, `sudo`, an editor | type only when the shell itself is in the foreground (`tpgid == pane_pid`, checked on tty1–3 on 2026-12-04) |
| The program changed between the press and the typing | the agent checks again right before typing |
| tmux copy mode | type nothing while `pane_in_mode` |
| A line already begun | `Ctrl+E`, `Ctrl+U` first (setting); `Ctrl+Y` brings it back |
| `home` typed in a terminal of a home (refused there) | each command says where it is allowed: console, terminal or both |
| A shell builtin waiting for input (`read`) looks idle | accepted, rare; long press by default |

### Safety of the actions
| Risk | Handling |
|---|---|
| In Claude Code, `a` = Enter accepts a permission question | to decide: `a` on a long press in the `claude` view, or short (as proposed) |
| Buttons pressed in a bag or with the screen off | screen off: the first press does nothing (setting) |
| A mapping without confirm / back / home locks the user out | the editor always runs with the factory buttons; warning on save; rescue chord |
| Removing home from an app's view | warning: only `Ctrl+Alt+H` on the keyboard is left |

### Short and long press
| Risk | Handling |
|---|---|
| A long mapping costs the key repeat (erase, scroll) | the editor says so |
| `select+start` (rescue) while both have long mappings | their long actions are suppressed while both are down |
| `x+y` (raw mode exit) | stays reserved |

### Apps and views
| Risk | Handling |
|---|---|
| An app renamed, translated, or whose window class changes | views keyed by desktop file id and window class, not by the shown name |
| The user remapped a kurokkuwa app's keyboard shortcuts: a button's key now does something else | the editor shows the effect from the app's keymap (« Enter → Open ») |
| An app removed | its view is kept, listed as absent |

### Files and processes
| Risk | Handling |
|---|---|
| Two homes edit at once | reload before writing, merge per view |
| Corrupted file (power cut) | atomic write, previous version kept and used |
| File written by a newer version | read what is known, never overwrite |
| The agent or a home dies | the console / graphical view applies; `padcheck` says so |

## 8. Owner's answers to section 7 (2026-12-04)
- The recommendations are accepted (editor on factory buttons; first press ignored with the screen off; effect of each key
  shown for kurokkuwa apps; commands sent through tmux after a last check).
- Accidental approval of a Claude Code permission question with `a`: judged unlikely, **kept as a noted risk**. `a` stays
  Enter on a short press by default; moving it to a long press is a per-button choice.

## 9. Default mappings — under discussion (2026-12-04), replaces the table of section 0
Rules: `a` confirms, `b` cancels, `x` is about home, `y` completes / opens the menu; `a` stays immediate everywhere; long
presses mostly on `select` / `start`; program views never redefine `x`; no `↑` binding (the D-pad has it).
`short / long`:

| Button | launcher | kurokkuwa | terminal | other apps | console | shell | claude |
|---|---|---|---|---|---|---|---|
| a | Enter | Enter | Enter | Enter | Enter | Enter | Enter |
| b | Esc | Esc | Esc / Ctrl+C | Esc | Esc / Ctrl+C | Ctrl+C | Esc / Ctrl+C |
| x | Home | Home | Home | Home | Ctrl+L | Ctrl+L / type `home` (console only) | inherited |
| y | Tab | Tab | Tab | Tab | Tab | Tab / Ctrl+R | Ctrl+O / Tab |
| l | Enter | Enter | click | click | Alt+← | inherited | inherited |
| r | Esc | Esc | click | click | Alt+→ | inherited | inherited |
| select | F1 | F1 / Ctrl+C | — / Ctrl+Shift+C | — / Ctrl+C | — | — / type `claude` | Shift+Tab |
| start | Pause | Pause / Ctrl+V | — / Ctrl+Shift+V | — / Ctrl+V | — | — | inherited |

## 10. Owner's answers to section 9 (2026-12-04)
- `x` and `y`: **unmapped for now** (the owner is thinking about their use).
- `start`: short = home, long = close the app. `select`: short = help, long = settings.
- Open: with `y` unmapped no button sends `Tab` (the actions menu); `start` no longer sends Pause (play / pause, and
  confirming in the explorer's picker); what `start` and `select` do in the console, shell and claude views.
- Decided: no button needs to send `Tab`; the keyboard's key is easy to reach and to find. `x` and `y` stay free. This is
  an exception, on purpose, to « everything reachable with the buttons » for the actions menu.

## 11. Default mappings — current recap (replaces the tables of sections 0 and 9)
`short / long`; `x` and `y` free everywhere; `—` = nothing.

| View | a | b | l | r | select | start |
|---|---|---|---|---|---|---|
| launcher | Enter | Esc | Enter | Esc | help / settings | — / leave the home |
| kurokkuwa apps | Enter | Esc | Enter | Esc | help / settings | home / close |
| terminal | Enter | Esc / Ctrl+C | click | click | — | home / close |
| other apps | Enter | Esc | click | click | — | home / close |
| graphical, no home | Enter | Esc | click | click | — | home / — |
| console | Enter | Esc / Ctrl+C | Alt+← | Alt+→ | — | — |
| shell | Enter | Ctrl+C | parent | parent | — / type `claude` | type `home` (console only) / — |
| claude | Enter | Esc / Ctrl+C | parent | parent | parent | parent |

Open: whether `Ctrl+O` (claude) gets a button; the table of the console, shell and claude views is a proposal.

## 12. Claude Code view (2026-12-04)
Decided (the table below accepted as a whole; keys checked on the Claude Code « interactive mode » page):

| Button | Short | Long |
|---|---|---|
| a | Enter | — |
| b | Esc (interrupt, decline) | Ctrl+C (interrupt or clear; twice exits) |
| x | **Ctrl+O** (transcript) | Esc Esc (clear the draft, or rewind) |
| y | Ctrl+T (task list) | Shift+Tab (permission mode; on a prompt it can allow for the session, hence long) |
| select | Ctrl+B (background the running command; sent twice under tmux) | Ctrl+R (search the history) |
| start, l, r | parent view | parent view |

Needs an action made of a **sequence of keys** (`Esc Esc`, `Ctrl+B Ctrl+B`): an output, not a button combination.
