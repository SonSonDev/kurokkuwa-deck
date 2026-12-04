"""Skins declared in JSON: a new look made of an existing skin with other colours (no code).

File `~/.config/kurokkuwa/skins/<anything>.json`:
    {"key": "midnight", "label": "Midnight", "base": "silkscreen", "default_variant": "violet",
     "variants": {"violet": {"from": "orange", "accent": "#B18CFF", "on_accent": "#0E0E0F"}}}
`from` names a variant of the base to start from (default: the base's default), the other keys are Palette roles
(#RRGGBB). Invalid files are skipped and reported, never fatal.
"""
from __future__ import annotations

import json
from pathlib import Path

from kurokkuwa_core.i18n import tr

from ..skin import Palette, _REGISTRY, register


def load_custom_skins(folder: Path) -> list[str]:
    """Register every valid JSON skin of `folder`; returns the problems found (empty list: all good)."""
    problems: list[str] = []
    for path in sorted(Path(folder).glob("*.json")) if Path(folder).is_dir() else []:
        try:
            spec = json.loads(path.read_text(encoding="utf-8"))
            _register_one(spec)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(tr("{file}: {error}", file=path.name, error=exc))
    return problems


def _register_one(spec: dict) -> None:
    key, base = spec["key"], _REGISTRY[spec["base"]]
    if key in _REGISTRY:
        raise ValueError(f"skin {key!r} already exists")
    variants: dict[str, Palette] = {}
    for name, roles in spec["variants"].items():
        roles = dict(roles)
        start = base.variants[roles.pop("from", base.default_variant)]
        variants[name] = start.replaced(**roles)
    if not variants:
        raise ValueError("no variant")
    default = spec.get("default_variant", next(iter(variants)))
    register(type(key.title().replace("-", ""), (base,), {"key": key, "label": spec.get("label", key),
                                                           "variants": variants, "default_variant": default}))
