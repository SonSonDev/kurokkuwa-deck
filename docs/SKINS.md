# Skins: swappable looks

A *skin* decides how everything looks (colours, fonts, shapes, density, the way the focus is shown). Screens never draw:
they hand **view models** to the current skin. Changing the skin changes every screen of every Kurokkuwa app at once.

## Built in
| Skin | Variants | Idea |
|---|---|---|
| `silkscreen` (default) | orange, mint, blue, yellow | black matte case, hairlines, engraved numbers, one vivid accent, the focus is a filled bar |
| `phosphor` | green, amber, cyan | 1980s terminal: monospace, one glowing colour, inverse-video focus, scanlines |
| `swiss` | light, dark | editorial typography: huge titles, hairlines instead of cards, one accent colour |

Choose one: the Appearance menu (Ctrl+T, or Actions → Appearance…), Ctrl+Shift+T cycles the variants of the current skin.
Stored in `~/.config/kurokkuwa/appearance.json` (`{"skin": "swiss", "variant": "dark", "ui_scale": 1.0}`), shared by all apps.

## Add a new look with no code (JSON)
`~/.config/kurokkuwa/skins/midnight.json`:
```json
{"key": "midnight", "label": "Midnight", "base": "silkscreen", "default_variant": "violet",
 "variants": {"violet": {"from": "orange", "accent": "#B18CFF", "on_accent": "#0E0E0F"}}}
```
`from` names a variant of the base to start from; the other keys are palette roles (`bg surface surface_alt text dim accent on_accent line danger`, as `#RRGGBB`). A broken file is skipped and reported at start.

## Add a new look with code
1. Create `src/kurokkuwa_ui/skins/<name>.py`, subclass `Skin`, decorate with `@register`, and import it in `skins/__init__.py`.
2. Fill `key`, `label`, `variants` (palettes), `default_variant`, `fonts` (logical family → bundled family), `type` (roles `small label body cell title display`), the unit sizes (`header_u`, `col_head_u`, `footer_u`, `row_u`, `tile_u`, `margin_u`, `layer_row_u`), `inverse_focus`, and `required_glyphs` if you draw characters beyond `…·—↑↓`.
3. Implement `paint_header`, `paint_footer`, `paint_row`, `paint_tile` (and `paint_col_heads` if `col_head_u` > 0). Override `paint_panel`, `paint_menu_row`, `paint_chips`, `paint_help_row`, `paint_banner`, `paint_message`, `paint_scrollbar`, `paint_background`, `paint_foreground` only when the defaults do not suit.
4. Draw only through the `Painter` (`p.text`, `p.fill`, `p.border`, `p.hline`, `p.tick`…) with sizes in **units** (`p.m.px(n)`), never raw pixels, and never a colour that is not in the palette.
5. Run `PYTHONPATH=src python3 -m unittest discover -s tests`: the contract tests check your skin and every variant (contrast, a visible focus and selection, long names that never reach the edge, glyphs present in the fonts, everything drawing at five window sizes). Then `python3 tools/shots.py OUT yourskin` and look at the pictures.

## Home screen hooks (the launcher)
`home_layout(m)` (cells of the grid: a matrix in Silkscreen, a two-column menu in Phosphor, a clock panel beside big type in Swiss),
`paint_home_header` (given the whole screen above the footer, so a skin can draw side panels), `paint_app` (an `AppView`: number or
icon or monogram, running mark, loading spinner, focus, moving) `paint_progress` (the loading screen) and `paint_load_line` (a thin line for work in progress: filled to a fraction, or a sweeping dash when the total is unknown; the base class paints it from the palette, a skin may override it). Type roles
`clock` and `heading` exist for them. The contract tests check layout fit, visible focus/running/moving/loading, no overflow.

## Add a new component
Add a view model in `views.py`, a `paint_*` hook with a palette-based default on `Skin`, implement it in the skins that want a special look, and add it to the contract test's "everything draws" list.

## Layout is not the skin's job
Which columns exist (`itemview.columns_for`), how many rows fit (`viewport_for`) and the compact two-line rows depend on the window's size class and are the same for every skin; skins only choose how to draw them.
