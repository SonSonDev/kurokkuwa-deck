# Zettai Explorer Pi

A file manager that is also a gallery, for the ClockworkPi uConsole (Raspberry Pi CM4, 5-inch 1280x720 screen, no touch).
Personal tool. Companion of [zettai-explorer](https://github.com/SonSonDev/zettai-explorer) (Android).

- Pygame, drawn entirely by the app through swappable **skins** (Silkscreen, Phosphor, Swiss; add your own): the layout follows the real window size.
- Keyboard and gamepad first; **every action can be remapped** (in-app screen or JSON file).
- Shortcuts are not shown everywhere: `?` opens the list of those that apply on the current screen.

## Run and test

```
PYTHONPATH=src python3 -m unittest discover -s tests   # unit tests
PYTHONPATH=src python3 -m zettai_explorer      # the app (not written yet)
```

Dependencies are Debian packages: `python3-pygame`, `python3-pil`.

## Documentation

`docs/BRIEF.md` (why), `docs/SPEC.md` (features and status), `docs/ARCHITECTURE.md` (code map), `docs/SKINS.md` (how to add a look), `docs/DECISIONS.md` (decision log).
Device rules (screen, buttons, shortcuts): `~/docs/ETAT-INTERFACES.md` on the uConsole.
