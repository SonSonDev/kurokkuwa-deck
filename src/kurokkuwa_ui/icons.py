"""Application icons from the system's icon themes: find, load, scale. Never raises (a missing icon is just None)."""
from __future__ import annotations

import os
from functools import lru_cache

import pygame
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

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
            except (pygame.error, OSError) as exc:
                log.debug("find_icon: ignored %s", exc)
                continue
    return None


# (id of the picture, width, height of the box) -> (the picture, its scaled copy). The picture is kept in the entry: while the
# entry lives its id cannot be given to another surface, which would then be shown as the old one.
_scaled: dict[tuple[int, int, int], tuple[pygame.Surface, pygame.Surface]] = {}


def _cached_scale(img: pygame.Surface, box_w: int, box_h: int) -> pygame.Surface:
    key = (id(img), box_w, box_h)
    if key not in _scaled:
        if len(_scaled) > 512:
            _scaled.clear()
        w, h = img.get_size()
        k = min(box_w / max(w, 1), box_h / max(h, 1))
        _scaled[key] = (img, pygame.transform.smoothscale(img, (max(1, round(w * k)), max(1, round(h * k)))))
    return _scaled[key][1]


def scaled(img: pygame.Surface, box: int) -> pygame.Surface:
    """`img` fitted in a `box`-pixel square, aspect ratio kept (cached)."""
    return _cached_scale(img, box, box)


def fitted(img: pygame.Surface, box_w: int, box_h: int) -> pygame.Surface:
    """`img` as large as possible inside a `box_w` x `box_h` rectangle, aspect ratio kept (cached)."""
    return _cached_scale(img, box_w, box_h)
