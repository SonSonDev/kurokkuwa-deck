"""Turn Pygame key events into chords (the strings the Keymap understands)."""
from __future__ import annotations

import pygame

from kurokkuwa_core.keymap import normalize_chord

_MODIFIER_KEYS = {pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_LALT, pygame.K_RALT,
                  pygame.K_LMETA, pygame.K_RMETA, pygame.K_LSUPER, pygame.K_RSUPER, pygame.K_MODE, pygame.K_CAPSLOCK,
                  pygame.K_NUMLOCK, pygame.K_SCROLLOCK}


_LONE = {pygame.K_LCTRL: "ctrl", pygame.K_RCTRL: "ctrl", pygame.K_LALT: "alt", pygame.K_RALT: "alt",
         pygame.K_LSHIFT: "shift", pygame.K_RSHIFT: "shift"}


def lone_modifier(ev) -> str | None:
    """'ctrl', 'alt' or 'shift' for the press or release of a modifier key (None for anything else): lets a screen that
    captures keys accept a modifier on its own, once it is released without another key having been pressed."""
    return _LONE.get(ev.key) if ev.type in (pygame.KEYDOWN, pygame.KEYUP) else None


def held_modifiers() -> frozenset:
    """{"shift", "ctrl", "alt"} currently held."""
    if not pygame.display.get_init():
        return frozenset()
    mods = pygame.key.get_mods()
    return frozenset(m for flag, m in ((pygame.KMOD_SHIFT, "shift"), (pygame.KMOD_CTRL, "ctrl"), (pygame.KMOD_ALT, "alt")) if mods & flag)


def wheel_chord(ev) -> str | None:
    """'wheel+up' (or down, left, right, with ctrl/alt/shift held) for a MOUSEWHEEL event: the mouse wheel and the
    trackball's firmware scroll mode both arrive this way."""
    if ev.type != pygame.MOUSEWHEEL:
        return None
    direction = "up" if ev.y > 0 else "down" if ev.y < 0 else "right" if ev.x > 0 else "left" if ev.x < 0 else None
    if direction is None:
        return None
    mods = pygame.key.get_mods() if pygame.display.get_init() else 0
    parts = [m for flag, m in ((pygame.KMOD_CTRL, "ctrl"), (pygame.KMOD_ALT, "alt"), (pygame.KMOD_SHIFT, "shift")) if mods & flag]
    return normalize_chord("+".join([*parts, "wheel", direction]))


def chord_from_event(ev) -> str | None:
    """The chord of a KEYDOWN event, or None (not a key press, a lone modifier, or an unnamed key)."""
    if ev.type != pygame.KEYDOWN or ev.key in _MODIFIER_KEYS:
        return None
    name = pygame.key.name(ev.key)
    if not name:
        return None
    if name.startswith("[") and name.endswith("]"):  # keypad keys count as their plain counterpart
        name = name[1:-1]
    parts = []
    if ev.mod & pygame.KMOD_CTRL:
        parts.append("ctrl")
    if ev.mod & pygame.KMOD_ALT:
        parts.append("alt")
    if ev.mod & pygame.KMOD_SHIFT:
        parts.append("shift")
    if ev.mod & pygame.KMOD_GUI:
        parts.append("super")
    chord = "+".join(parts + [name])  # "ctrl++" and "+" are valid chords: normalize_chord reads them
    try:
        return normalize_chord(chord)
    except ValueError:
        return None
