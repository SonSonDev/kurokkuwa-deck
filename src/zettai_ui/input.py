"""Turn Pygame key events into chords (the strings the Keymap understands)."""
from __future__ import annotations

import pygame

from zettai_core.keymap import normalize_chord

_MODIFIER_KEYS = {pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_LALT, pygame.K_RALT,
                  pygame.K_LMETA, pygame.K_RMETA, pygame.K_LSUPER, pygame.K_RSUPER, pygame.K_MODE, pygame.K_CAPSLOCK,
                  pygame.K_NUMLOCK, pygame.K_SCROLLOCK}


_LONE = {pygame.K_LCTRL: "ctrl", pygame.K_RCTRL: "ctrl", pygame.K_LALT: "alt", pygame.K_RALT: "alt",
         pygame.K_LSHIFT: "shift", pygame.K_RSHIFT: "shift"}


def lone_modifier(ev) -> str | None:
    """'ctrl', 'alt' or 'shift' for the press or release of a modifier key (None for anything else): lets a screen that
    captures keys accept a modifier on its own, once it is released without another key having been pressed."""
    return _LONE.get(ev.key) if ev.type in (pygame.KEYDOWN, pygame.KEYUP) else None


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
