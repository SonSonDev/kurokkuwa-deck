"""Font loading with fallbacks: bundled families first, then the system's, then Pygame's default. Never raises."""
from __future__ import annotations

import unicodedata
from functools import lru_cache
from pathlib import Path

import pygame
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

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


# Japanese, Chinese and Korean text: the bundled fonts have no such glyphs, so these characters are drawn with a system font.
# Best first. Droid Sans Fallback covers kana and Chinese but has no hangul, so each character takes the first font that has it.
_SYSTEM_CJK = ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
               "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
               "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
               "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf")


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


_PIXEL_SIZE: dict[pygame.font.Font, int] = {}   # font -> its size in pixels (a Font cannot tell), to build its CJK companion


@lru_cache(maxsize=128)
def load_font(family: str, bold: bool, px: int) -> pygame.font.Font:
    if not pygame.font.get_init():
        pygame.font.init()
    for path in candidates(family, bold):
        if path.is_file():
            try:
                font = pygame.font.Font(str(path), px)
                _PIXEL_SIZE[font] = px
                return font
            except (pygame.error, OSError) as exc:
                log.debug("load_font: ignored %s", exc)
                continue
    font = pygame.font.Font(None, px)
    _PIXEL_SIZE[font] = px
    return font


@lru_cache(maxsize=32)
def _cjk_fonts(px: int) -> tuple[pygame.font.Font, ...]:
    found = []
    for path in _SYSTEM_CJK:
        if Path(path).is_file():
            try:
                found.append(pygame.font.Font(path, px))
            except (pygame.error, OSError) as exc:
                log.debug("_cjk_fonts: ignored %s", exc)
                continue
    return tuple(found)


def _cjk_font(px: int) -> pygame.font.Font | None:
    """The preferred CJK font at this size, or None when the system has none."""
    fonts = _cjk_fonts(px)
    return fonts[0] if fonts else None


@lru_cache(maxsize=4096)
def _font_for(px: int, char: str) -> pygame.font.Font | None:
    """The first CJK font that really draws `char` (else the first one: its box is as good as any), None without CJK fonts."""
    fonts = _cjk_fonts(px)
    return next((f for f in fonts if has_glyphs(f, char)), fonts[0] if fonts else None)


def is_wide(char: str) -> bool:
    """True for characters the bundled fonts do not have: kanji, kana, hangul (jamo too), full-width forms (Unicode "wide")."""
    return ord(char) >= 0x1100 and unicodedata.east_asian_width(char) in ("W", "F")


def runs(font: pygame.font.Font, text: str) -> list[tuple[pygame.font.Font, str]]:
    """`text` cut into pieces, each with the font that can draw it: `font`, or the CJK font for wide characters."""
    px = _PIXEL_SIZE.get(font, 0)
    if not (px and any(is_wide(c) for c in text) and _cjk_fonts(px)):
        return [(font, text)]
    out: list[tuple[pygame.font.Font, str]] = []
    for c in text:
        f = (_font_for(px, c) or font) if is_wide(c) else font
        if out and out[-1][0] is f:
            out[-1] = (f, out[-1][1] + c)
        else:
            out.append((f, c))
    return out


def text_width(font: pygame.font.Font, text: str) -> int:
    """Width of `text`, counting the CJK font for wide characters (same as `font.size(text)[0]` for other text)."""
    return sum(f.size(t)[0] for f, t in runs(font, text))


def render_text(font: pygame.font.Font, text: str, color) -> pygame.Surface:
    """`font.render` that also draws wide characters, side by side on one surface."""
    pieces = runs(font, text)
    if len(pieces) == 1:
        return pieces[0][0].render(text, True, color)   # all in one font: the normal one, or the CJK one for all-wide text
    images = [f.render(t, True, color) for f, t in pieces]
    height = max(i.get_height() for i in images)
    out = pygame.Surface((sum(i.get_width() for i in images), height), pygame.SRCALPHA)
    x = 0
    for img in images:
        out.blit(img, (x, (height - img.get_height()) // 2))
        x += img.get_width()
    return out


def _signature(font: pygame.font.Font, char: str) -> tuple:
    img = font.render(char, True, (255, 255, 255))
    return img.get_size(), pygame.image.tostring(img, "RGBA")


def has_glyphs(font: pygame.font.Font, text: str) -> bool:
    """True when the font draws every character of `text` itself. (Font.metrics cannot tell: it answers with the
    "missing glyph" box's metrics, so each character is compared with a noncharacter, which always draws that box.)"""
    missing = _signature(font, "\ufdd0")
    return all(_signature(font, c) != missing for c in text if not c.isspace())
