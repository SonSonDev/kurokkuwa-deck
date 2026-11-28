# Decisions (newest first)

## 2026-11-28 — Pygame, custom-drawn UI
- Choice: Pygame 2.1 (already installed, already used by the launcher) with an own small widget layer, instead of GTK3, Qt5 or a TUI.
- Why: the developer wants fully themable and fully adaptive components on a 5-inch screen, navigable by keys. GTK3 has no breakpoints, its widgets impose minimum sizes that overflow small screens, and GTK4/libhandy are not installed; PyQt5 here lacks QtQuick/QtMultimedia; a TUI cannot show thumbnails. Pygame costs widgets written by hand (lists, text input, dialogs), accepted.
- Revert: the pure modules (`keymap`, `listing`, `ops`) do not depend on Pygame and can serve another front end.

## 2026-11-28 — Everything remappable, actions instead of keys
- Choice: screens only receive action ids; a `Keymap` maps chords to actions per context, with user overrides in JSON (`~/.config/zettai-explorer-pi/keymap.json`), conflict detection and reserved system chords.
- Why: requested by the developer ("remap everything"); keyboard shortcuts are welcome besides the gamepad; the help overlay and the remap screen are generated from the registry, so they never drift.
- Detail: the physical gamepad buttons are remapped by the launcher's profiles (`launcher-pad.json`), not here; they reach this app as keys.

## 2026-11-28 — Shortcuts on demand, not displayed everywhere
- Choice: no permanent shortcut hints; one discreet hint opens the contextual help (`?`, F1).
- Why: small screen; supported by Nielsen Norman Group guidance on accelerators and by research on on-demand overlays (ExposeHK, KeyMap); no study found that settles permanent vs on-demand display, so to be re-evaluated in use.

## 2026-11-28 — Standard library tests, no new dependency
- Choice: `unittest` (pytest is not installed); runtime dependencies are Debian packages (`python3-pygame`, `python3-pil`).
- Why: library policy (ask before adding anything); nothing to install or maintain.
