# Architecture

```
src/zettai_explorer/
  actions.py     registry of actions: id, label, context, default chords; the context tree
  keymap.py      chords, contexts, user overrides, conflicts, load/save   (pure, no Pygame)
  keymap_editor.py  state machine of the shortcut editor (capture, conflict)  (pure)
  filekinds.py   file type by extension                                   (pure)
  listing.py     list a folder, sort, errors as values                    (pure)
  browser.py     state of the folder browser: cursor, selection, history  (pure)
  formatting.py  sizes and dates                                          (pure)
  settings.py    theme, scale, view, sort: JSON in the config folder      (pure)
  app.py         window, event loop, routing chord -> action -> layer/browser
  ui/metrics.py  scale unit from the pixel density, size classes, scrolling   (pure)
  ui/display.py  real density from wlr-randr
  ui/input.py    Pygame key events -> chords
  ui/theme.py    colour, shape and density tokens (four themes)
  ui/draw.py     Painter: fonts, fitted text, rounded shapes, file icons
  ui/browser_view.py  list and grid drawing from a BrowserState
  ui/overlays.py help, menus, shortcut editor drawn over the browser
  (next) ops/    file operations (copy, move, trash) in worker threads    (pure + threads)
tests/           unittest, temporary directories only; test_app.py drives the whole app headless
tools/shots.py   headless screenshots at 1280x720, 720x1280, 800x480 and 1920x1080
```

## Data flow (target)
Pygame event → `ui/input` builds a chord → `Keymap.resolve(active_context, chord)` → action id → `App.run_action`: application actions (help, menu, theme, scale, keymap, quit) first, then the top layer, else the browser state → state changes → everything is redrawn from the state, the theme tokens and the metrics. A layer that captures keys (the shortcut editor) receives chords raw, before the keymap. A menu item runs *after* its menu is closed, so its action reaches the layer below.

## Rules
- Pure logic (`keymap`, `listing`, `ops`) never imports Pygame; the UI never touches the file system directly.
- Each screen declares its context (`browser`, `viewer`, …); the help overlay and the remap screen read the same registry, so a new action appears everywhere by being registered once.
- Layout is computed from the window size at every resize; no pixel constant outside theme tokens and the scale unit.
- Configuration lives in `~/.config/zettai-explorer-pi/` (`keymap.json`, later `settings.json`), thumbnails in `~/.cache/zettai-explorer-pi/`.
