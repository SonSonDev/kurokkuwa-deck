# Architecture

```
src/zettai_explorer/
  actions.py     registry of actions: id, label, context, default chords; the context tree
  keymap.py      chords, contexts, user overrides, conflicts, load/save   (pure, no Pygame)
  filekinds.py   file type by extension                                   (pure)
  listing.py     list a folder, sort, errors as values                    (pure)
  (next) ui/     Pygame: input (events -> chords), theme tokens, size classes, widgets, screens
  (next) ops/    file operations (copy, move, trash) in worker threads    (pure + threads)
tests/           unittest, temporary directories only
```

## Data flow (target)
Pygame event → `ui/input` builds a chord → `Keymap.resolve(active_context, chord)` → action id → the active screen handles the action → state changes → the screen redraws from its state and the theme tokens.

## Rules
- Pure logic (`keymap`, `listing`, `ops`) never imports Pygame; the UI never touches the file system directly.
- Each screen declares its context (`browser`, `viewer`, …); the help overlay and the remap screen read the same registry, so a new action appears everywhere by being registered once.
- Layout is computed from the window size at every resize; no pixel constant outside theme tokens and the scale unit.
- Configuration lives in `~/.config/zettai-explorer-pi/` (`keymap.json`, later `settings.json`), thumbnails in `~/.cache/zettai-explorer-pi/`.
