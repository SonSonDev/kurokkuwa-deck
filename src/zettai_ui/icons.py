"""Application icons from the system's icon themes: find, load, scale. Never raises (a missing icon is just None)."""
from __future__ import annotations

import os
from functools import lru_cache

import pygame

HOME = os.path.expanduser("~")
ICON_DIRS = (HOME + "/.local/share/icons", "/usr/share/icons/hicolor", "/usr/share/icons/Adwaita",
             "/usr/share/icons/PiXflat", "/usr/share/pixmaps")
_SIZES = ("256x256/apps", "128x128/apps", "96x96/apps", "72x72/apps", "64x64/apps", "48x48/apps", "scalable/apps",
          "48x48", ".")


def candidate_paths(name: str, dirs=ICON_DIRS) -> list[str]:
    if not name:
        return []
    if os.path.isabs(name):
        return [name]
    return [os.path.join(base, sub, name + ext) for sub in _SIZES for base in dirs for ext in (".png", ".svg", ".xpm")]


@lru_cache(maxsize=512)
def find_icon(name: str) -> pygame.Surface | None:
    """The largest matching icon as a Surface, or None."""
    for path in candidate_paths(name):
        if os.path.isfile(path):
            try:
                img = pygame.image.load(path)
                return img.convert_alpha() if pygame.display.get_surface() else img
            except (pygame.error, OSError):
                continue
    return None


_scaled: dict[tuple[int, int], pygame.Surface] = {}


def scaled(img: pygame.Surface, box: int) -> pygame.Surface:
    """`img` fitted in a `box`-pixel square, aspect ratio kept (cached)."""
    key = (id(img), box)
    if key not in _scaled:
        if len(_scaled) > 512:
            _scaled.clear()
        w, h = img.get_size()
        k = box / max(w, h, 1)
        _scaled[key] = pygame.transform.smoothscale(img, (max(1, round(w * k)), max(1, round(h * k))))
    return _scaled[key]
