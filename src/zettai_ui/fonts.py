"""Font loading with fallbacks: bundled families first, then the system's, then Pygame's default. Never raises."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pygame

FONT_DIR = Path(__file__).parent / "fonts"

# family key -> (regular file, bold file), all under FONT_DIR (SIL Open Font Licence, see fonts/licenses)
BUNDLED: dict[str, tuple[str, str]] = {
    "plex-mono": ("IBMPlexMono-Regular.ttf", "IBMPlexMono-SemiBold.ttf"),
    "plex-sans": ("IBMPlexSans-Regular.ttf", "IBMPlexSans-SemiBold.ttf"),
    "space-grotesk": ("SpaceGrotesk-Regular.ttf", "SpaceGrotesk-Bold.ttf"),
    "space-mono": ("SpaceMono-Regular.ttf", "SpaceMono-Bold.ttf"),
}
_SYSTEM_SANS = (("/usr/share/fonts/opentype/cantarell/Cantarell-Regular.otf", "/usr/share/fonts/opentype/cantarell/Cantarell-Bold.otf"),
                ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))
_SYSTEM_MONO = (("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"),)


def candidates(family: str, bold: bool) -> list[Path]:
    """Font files to try for a family, best first."""
    found = []
    if family in BUNDLED:
        found.append(FONT_DIR / BUNDLED[family][1 if bold else 0])
    system = _SYSTEM_MONO if "mono" in family else _SYSTEM_SANS
    found += [Path(pair[1 if bold else 0]) for pair in system + _SYSTEM_SANS]
    return found


def is_bundled(family: str) -> bool:
    return family in BUNDLED and all((FONT_DIR / f).is_file() for f in BUNDLED[family])


@lru_cache(maxsize=128)
def load_font(family: str, bold: bool, px: int) -> pygame.font.Font:
    if not pygame.font.get_init():
        pygame.font.init()
    for path in candidates(family, bold):
        if path.is_file():
            try:
                return pygame.font.Font(str(path), px)
            except (pygame.error, OSError):
                continue
    return pygame.font.Font(None, px)


def _signature(font: pygame.font.Font, char: str) -> tuple:
    img = font.render(char, True, (255, 255, 255))
    return img.get_size(), pygame.image.tostring(img, "RGBA")


def has_glyphs(font: pygame.font.Font, text: str) -> bool:
    """True when the font draws every character of `text` itself. (Font.metrics cannot tell: it answers with the
    "missing glyph" box's metrics, so each character is compared with a noncharacter, which always draws that box.)"""
    missing = _signature(font, "\ufdd0")
    return all(_signature(font, c) != missing for c in text if not c.isspace())
