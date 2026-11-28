"""Theme tokens. Screens read colours, shape and density from here; nothing visual is hard-coded elsewhere."""
from __future__ import annotations

from dataclasses import dataclass

Color = tuple[int, int, int]


def mix(a: Color, b: Color, t: float) -> Color:
    """`a` moved toward `b` by `t` (0..1)."""
    return (round(a[0] + (b[0] - a[0]) * t), round(a[1] + (b[1] - a[1]) * t), round(a[2] + (b[2] - a[2]) * t))


@dataclass(frozen=True)
class Theme:
    key: str
    label: str
    dark: bool
    bg: Color
    surface: Color     # raised areas: rows, panels
    surface2: Color    # focused row, pressed
    text: Color
    dim: Color         # secondary text
    accent: Color
    on_accent: Color
    danger: Color
    palette: tuple[Color, ...]  # blue, purple, green, amber, red, cyan: file type colours are picked from it
    radius: float = 10.0        # corner radius, in units
    row: float = 44.0           # list row height, in units (density)


def _theme(key, label, dark, bg, text, accent, palette, danger, **kw) -> Theme:
    t = 0.07 if dark else 0.05
    surface = mix(bg, text, t)
    return Theme(key, label, dark, bg, surface, mix(bg, text, t * 2.2), text, mix(text, bg, 0.42), accent,
                 bg if dark else (255, 255, 255), danger, tuple(palette), **kw)


THEMES: dict[str, Theme] = {t.key: t for t in (
    _theme("tokyo", "Tokyo Night", True, (26, 27, 38), (192, 202, 245), (122, 162, 247),
           [(122, 162, 247), (187, 154, 247), (158, 206, 106), (224, 175, 104), (247, 118, 142), (125, 207, 255)],
           (247, 118, 142)),
    _theme("nord", "Nord", True, (46, 52, 64), (216, 222, 233), (136, 192, 208),
           [(129, 161, 193), (180, 142, 173), (163, 190, 140), (235, 203, 139), (191, 97, 106), (143, 188, 187)],
           (191, 97, 106), radius=6.0),
    _theme("gruvbox", "Gruvbox", True, (40, 40, 40), (235, 219, 178), (250, 189, 47),
           [(131, 165, 152), (211, 134, 155), (184, 187, 38), (250, 189, 47), (251, 73, 52), (142, 192, 124)],
           (251, 73, 52), radius=4.0, row=38.0),
    _theme("light", "Light", False, (239, 241, 245), (76, 79, 105), (30, 102, 245),
           [(30, 102, 245), (136, 57, 239), (64, 160, 43), (223, 142, 29), (210, 15, 57), (4, 165, 229)],
           (210, 15, 57)),
)}

_KIND_COLOR = {"dir": 3, "image": 2, "video": 1, "audio": 5, "pdf": 4, "archive": 3, "markdown": 0, "html": 0,
               "text": 0}


def kind_color(theme: Theme, kind: str) -> Color:
    i = _KIND_COLOR.get(kind)
    return theme.palette[i] if i is not None else theme.dim


def get_theme(key: str) -> Theme:
    return THEMES.get(key, THEMES["tokyo"])


def next_theme(key: str) -> str:
    keys = list(THEMES)
    return keys[(keys.index(key) + 1) % len(keys)] if key in keys else keys[0]
