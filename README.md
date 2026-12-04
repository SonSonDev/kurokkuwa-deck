# Kurokkuwa Deck

Apps for the ClockworkPi uConsole (Raspberry Pi CM4, 5-inch 1280x720 screen, no touch), built on one shared toolkit.
Personal tool. The explorer is the companion of [zettai-explorer](https://github.com/SonSonDev/zettai-explorer) (Android).

| Package | What |
|---|---|
| `kurokkuwa_core` | pure logic shared by every app: actions, remappable keymap, appearance, translation, formatting |
| `kurokkuwa_ui` | Pygame toolkit: **swappable skins** (Silkscreen, Phosphor, Swiss; add your own), fonts, layers, list/grid/home views |
| `kurokkuwa_explorer` | file manager and gallery (`kurokkuwa`) |
| `kurokkuwa_comics` | the comics library: a shelf of covers, tags with two levels, collections with a manual order, a reader (`comics`) |
| `kurokkuwa_silentfill` | native client of the [Silent Fill](https://github.com/SonSonDev) drive (`silentfill`) |
| `kurokkuwa_launcher` | home screen of the labwc session (`launcher`) |

- Drawn entirely by the toolkit: every look is a skin, the layout follows the real window size.
- Keyboard and gamepad first; **every action can be remapped** (in-app screen or JSON file).
- Shortcuts are not shown everywhere: `?` opens the list of those that apply on the current screen.
- Translation prepared (English text as the key, JSON catalogs); French to come.

## Run and test

```
PYTHONPATH=src python3 -m unittest discover -s tests   # unit tests (about 290 s on the Pi)
python3 tools/runtests.py [-v] [filter…]               # same tests, one process per module, all cores (about 140 s)
PYTHONPATH=src python3 -m kurokkuwa_explorer [folder]     # the explorer
PYTHONPATH=src python3 -m kurokkuwa_explorer --select FILE        # open on its folder with the file under the cursor
PYTHONPATH=src python3 -m kurokkuwa_explorer --pick --result R.json [--kind comic] [--multiple] [--dirs] [--start FOLDER]
                                                            # choose for another app: exit 0 + {"paths": [...]} in R.json, exit 1 = cancelled
PYTHONPATH=src python3 -m kurokkuwa_launcher              # the launcher (in a labwc session)
python3 tools/shots.py OUT  |  tools/shots_launcher.py OUT   # headless screenshots of every skin
python3 tools/i18n.py check                            # translation catalogs in sync
```

Dependencies are Debian packages: `python3-pygame`, `python3-pil`, `python3-evdev` (trackball).
Programs the apps call when present (each feature says so when one is missing): `ffmpeg` (video editor, video thumbnails), `poppler-utils` (PDF pages), `p7zip-full` (7z), `udisks2` and `libglib2.0-bin` (eject, open with), `wlr-randr` (screen density), `xdg-utils` (open a link), `wl-clipboard` (Silent Fill clipboard). For Korean text install `fonts-nanum` or `fonts-noto-cjk`; Japanese and Chinese work with the installed `Droid Sans Fallback`. The full list with the reason for each is kept in `~/docs/ETAT-PAQUETS.md` on the device.

## Documentation

`docs/BRIEF.md` (why), `docs/ROADMAP.md` (what comes next and in which order), `docs/SPEC.md` (features and status), `docs/ARCHITECTURE.md` (code map), `docs/SKINS.md` (how to add a look), `docs/I18N.md` (translation), `docs/DECISIONS.md` (decision log).
Device rules (screen, buttons, shortcuts): `~/docs/ETAT-INTERFACES.md` on the uConsole.

## Writing another app
kurokkuwa-deck is also the toolbox of the other Kurokkuwa apps. `examples/hello/` is a complete app in about 110 lines and `docs/NEW-APP.md` says what the toolbox gives and what an app writes.
