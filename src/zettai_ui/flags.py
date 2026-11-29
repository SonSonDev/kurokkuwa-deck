"""Small national flags, drawn by the program (the bundled fonts have no flag characters) and cached.

`flag_surface("jp", w, h)` gives a ready surface; `badge_surface("HE", w, h)` a neutral rounded label for what has no flag
(a language shared by many countries, or none). Codes are lower-case ISO 3166 country codes. Flags are drawn four times larger
and scaled down, so their edges are smooth at a few dozen pixels. Used by the lists (`RowView.flag`), by any app."""
from __future__ import annotations

import math
from collections.abc import Callable
from functools import lru_cache

import pygame

SUPERSAMPLE = 4

WHITE, BLACK = (255, 255, 255), (20, 20, 20)
RED, BLUE, GREEN, YELLOW = (206, 17, 38), (0, 40, 104), (0, 122, 61), (252, 209, 22)


def _bands(colors, weights=None, vertical=False):
    weights = weights or [1] * len(colors)

    def draw(s: pygame.Surface) -> None:
        w, h = s.get_size()
        total, at = sum(weights), 0.0
        for color, wt in zip(colors, weights):
            size = (w if vertical else h) * wt / total
            rect = (round(at), 0, round(at + size) - round(at), h) if vertical else (0, round(at), w, round(at + size) - round(at))
            s.fill(color, rect)
            at += size
    return draw


def _star(s: pygame.Surface, color, cx: float, cy: float, r: float, turn: float = -math.pi / 2) -> None:
    pts = []
    for i in range(10):
        a = turn + i * math.pi / 5
        rad = r if i % 2 == 0 else r * 0.382
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    pygame.draw.polygon(s, color, pts)


def _japan(s):
    w, h = s.get_size()
    s.fill(WHITE)
    pygame.draw.circle(s, (188, 0, 45), (w // 2, h // 2), round(h * 0.3))


def _union_jack(s):
    w, h = s.get_size()
    s.fill((1, 33, 105))
    for width, color in ((h * 0.2, WHITE), (h * 0.09, (200, 16, 46))):
        pygame.draw.line(s, color, (0, 0), (w, h), round(width))
        pygame.draw.line(s, color, (0, h), (w, 0), round(width))
    pygame.draw.rect(s, WHITE, (0, h * 0.5 - h * 0.17, w, h * 0.34))
    pygame.draw.rect(s, WHITE, (w * 0.5 - h * 0.17, 0, h * 0.34, h))
    pygame.draw.rect(s, (200, 16, 46), (0, h * 0.5 - h * 0.1, w, h * 0.2))
    pygame.draw.rect(s, (200, 16, 46), (w * 0.5 - h * 0.1, 0, h * 0.2, h))


def _usa(s):
    w, h = s.get_size()
    _bands([(178, 34, 52), WHITE] * 6 + [(178, 34, 52)])(s)
    s.fill((60, 59, 110), (0, 0, round(w * 0.42), round(h * 7 / 13)))
    for row in range(3):
        for col in range(4):
            pygame.draw.circle(s, WHITE, (round(w * 0.42 * (col + 0.5) / 4), round(h * 7 / 13 * (row + 0.5) / 3)), max(1, round(h * 0.035)))


def _china(s):
    w, h = s.get_size()
    s.fill((222, 41, 16))
    _star(s, YELLOW, w * 0.17, h * 0.3, h * 0.2)
    for cx, cy in ((0.34, 0.12), (0.4, 0.26), (0.4, 0.44), (0.34, 0.58)):
        pygame.draw.circle(s, YELLOW, (round(w * cx), round(h * cy)), max(1, round(h * 0.045)))


def _korea(s):
    w, h = s.get_size()
    s.fill(WHITE)
    c, r = (w // 2, h // 2), round(h * 0.25)
    pygame.draw.circle(s, (205, 46, 58), c, r)
    pygame.draw.circle(s, (0, 71, 160), c, r, draw_bottom_left=True, draw_bottom_right=True)
    for fx, fy in ((0.17, 0.22), (0.83, 0.22), (0.17, 0.78), (0.83, 0.78)):                       # the four trigrams, simplified
        for k in (-1, 0, 1):
            pygame.draw.rect(s, BLACK, (round(w * fx - w * 0.06), round(h * fy + k * h * 0.075 - h * 0.02), round(w * 0.12), round(h * 0.04)))


def _vietnam(s):
    w, h = s.get_size()
    s.fill((218, 37, 29))
    _star(s, YELLOW, w / 2, h * 0.52, h * 0.32)


def _turkey(s):
    w, h = s.get_size()
    s.fill((227, 10, 23))
    pygame.draw.circle(s, WHITE, (round(w * 0.38), h // 2), round(h * 0.26))
    pygame.draw.circle(s, (227, 10, 23), (round(w * 0.43), h // 2), round(h * 0.21))
    _star(s, WHITE, w * 0.55, h / 2, h * 0.11)


def _czech(s):
    w, h = s.get_size()
    _bands([WHITE, (215, 20, 26)])(s)
    pygame.draw.polygon(s, (17, 69, 126), [(0, 0), (w * 0.5, h / 2), (0, h)])


def _portugal(s):
    w, h = s.get_size()
    s.fill((255, 0, 0))
    s.fill((0, 102, 0), (0, 0, round(w * 0.4), h))
    pygame.draw.circle(s, YELLOW, (round(w * 0.4), h // 2), round(h * 0.2))
    pygame.draw.circle(s, (255, 0, 0), (round(w * 0.4), h // 2), round(h * 0.12))


def _cross(field, cross, nordic=True):
    def draw(s):
        w, h = s.get_size()
        s.fill(field)
        x = w * (0.36 if nordic else 0.5)
        pygame.draw.rect(s, cross, (0, h * 0.5 - h * 0.1, w, h * 0.2))
        pygame.draw.rect(s, cross, (x - h * 0.1, 0, h * 0.2, h))
    return draw


def _greece(s):
    w, h = s.get_size()
    _bands([(13, 94, 175), WHITE] * 4 + [(13, 94, 175)])(s)
    side = round(h * 5 / 9)
    s.fill((13, 94, 175), (0, 0, side, side))
    pygame.draw.rect(s, WHITE, (0, side / 2 - h * 0.045, side, h * 0.09))
    pygame.draw.rect(s, WHITE, (side / 2 - h * 0.045, 0, h * 0.09, side))


FLAGS: dict[str, Callable[[pygame.Surface], None]] = {
    "jp": _japan, "gb": _union_jack, "us": _usa, "cn": _china, "kr": _korea, "vn": _vietnam, "tr": _turkey, "cz": _czech,
    "pt": _portugal, "gr": _greece,
    "fr": _bands([(0, 85, 164), WHITE, (239, 65, 53)], vertical=True),
    "it": _bands([(0, 146, 70), WHITE, (206, 43, 55)], vertical=True),
    "de": _bands([BLACK, (221, 0, 0), (255, 206, 0)]),
    "es": _bands([(170, 21, 27), (241, 191, 0), (170, 21, 27)], [1, 2, 1]),
    "ru": _bands([WHITE, (0, 57, 166), (213, 43, 30)]),
    "pl": _bands([WHITE, (220, 20, 60)]),
    "id": _bands([(206, 17, 38), WHITE]),
    "nl": _bands([(174, 28, 40), WHITE, (33, 70, 139)]),
    "hu": _bands([(205, 42, 62), WHITE, (67, 111, 77)]),
    "th": _bands([(165, 25, 49), WHITE, (45, 42, 74), WHITE, (165, 25, 49)], [1, 1, 2, 1, 1]),
    "ua": _bands([(0, 87, 183), (255, 215, 0)]),
    "se": _cross((0, 106, 167), (254, 204, 0)),
    "fi": _cross(WHITE, (0, 53, 128)),
}


def has_flag(code: str) -> bool:
    return code.lower() in FLAGS


@lru_cache(maxsize=256)
def flag_surface(code: str, width: int, height: int) -> pygame.Surface | None:
    """The flag of `code` at this size, with a thin dark edge so a white flag shows on a light row; None if unknown."""
    draw = FLAGS.get(code.lower())
    if draw is None or width < 4 or height < 3:
        return None
    big = pygame.Surface((width * SUPERSAMPLE, height * SUPERSAMPLE))
    draw(big)
    out = pygame.transform.smoothscale(big, (width, height))
    pygame.draw.rect(out, (60, 60, 60), out.get_rect(), 1)
    return out


@lru_cache(maxsize=256)
def badge_surface(text: str, width: int, height: int, color=(90, 96, 110)) -> pygame.Surface:
    """A neutral label (two or three capitals) for what has no flag."""
    out = pygame.Surface((width, height))
    out.fill(color)
    pygame.draw.rect(out, (200, 200, 205), out.get_rect(), 1)
    size = max(6, round(height * 0.62))
    font = pygame.font.Font(None, size)
    label = font.render(text[:3].upper(), True, (245, 245, 248))
    out.blit(label, label.get_rect(center=out.get_rect().center))
    return out
