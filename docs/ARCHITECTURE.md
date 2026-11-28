# Architecture

Three packages, dependencies only downward. `tests/test_architecture.py` enforces it.

```
src/
  zettai_core/            pure logic shared by every Zettai app (no Pygame)
    actions.py            Action, Context
    common_actions.py     actions and contexts every app has (help, menu, appearance, quit, nav.*, keymap.*)
    keymap.py             chords, contexts, user overrides, conflicts, load/save
    keymap_editor.py      state machine of the shortcut editor
    appearance.py         skin, variant, UI scale: ONE file shared by all apps (~/.config/zettai/appearance.json)
    paths.py jsonstore.py config folders; atomic JSON files
    formatting.py status.py   sizes and dates; clock and battery text
  zettai_ui/              Pygame toolkit shared by every app
    metrics.py            scale unit from the real pixel density, size classes, Viewport, scroll   (pure)
    views.py              view models: HeaderView, FooterView, RowView, Columns, MenuRow, HelpRow (pure)
    skin.py               Skin base class, Palette, TypeStyle, SkinLayout, registry, contrast maths
    skins/                one file per look: silkscreen, phosphor, swiss; custom.py = skins declared in JSON
    painter.py fonts.py   drawing primitives in units; font loading with fallbacks (bundled fonts in fonts/)
    itemview.py           lay out and draw a list or a grid of RowViews through the skin
    layers.py             menu, help and shortcut editor layers (talk to the skin only)
    input.py display.py   key events -> chords; real density from wlr-randr
  zettai_explorer/        the file explorer (one app; the launcher and others will sit beside it)
    actions.py            explorer actions and contexts, on top of the common ones
    listing.py filekinds.py browser.py settings.py        pure logic and state
    browser_screen.py     BrowserState -> view models -> skin
    app.py                window, event loop, routing chord -> action -> layer or screen
tests/                    unittest; test_skins_contract.py checks every skin; test_app.py drives the app headless
tools/shots.py            screenshots of every skin and variant at four window sizes
```

## Data flow
Pygame event → `zettai_ui.input` builds a chord → `Keymap.resolve(active context, chord)` → action id → `App.run_action`: application actions (help, menu, appearance, scale, keymap, quit) first, then the top layer, else the screen's state → state changes → the screen builds **view models** from its state → `skin.paint_*` turns them into pixels using the palette, the type styles and the metrics. A layer that captures keys (the shortcut editor) receives chords raw, before the keymap. A menu item runs *after* its menu closed (`after_close`), so its action reaches the layer below.

## The skin seam
- A screen knows data and layout *decisions* (which columns, how many rows) but no colour, font, shape or border. A skin knows how things look, not what a file is.
- `Skin` declares unit sizes (`header_u`, `row_u`…), `type` roles, `fonts`, `variants` (palettes) and implements the `paint_*` hooks. Layers (menus, help, editor) have palette-based defaults in the base class, so a minimal skin only needs header, footer, row and tile.
- The skin is chosen at run time (`appearance.json`, the Appearance menu, Ctrl+T) and applies to the whole app at once.

## Rules
- Pure logic (`zettai_core`, listing, browser state, file operations) never imports Pygame; `zettai_ui` never imports an app; apps never call `pygame.draw` or load fonts.
- Layout is computed from the window size at every resize; no pixel constant outside skins (in units) and metrics.
- Configuration: `~/.config/zettai/` (appearance, `skins/*.json`), `~/.config/zettai-explorer-pi/` (keymap, settings); thumbnails later in `~/.cache/zettai-explorer-pi/`. `ZETTAI_CONFIG_ROOT` moves everything (tests).
- Text a skin draws must exist in its fonts: every skin lists `required_glyphs` and the contract tests check them (Font.metrics cannot: see `fonts.has_glyphs`).
