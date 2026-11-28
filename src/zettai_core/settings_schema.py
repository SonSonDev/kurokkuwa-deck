"""Declarative settings: every user-adjustable option is declared once, here, and the settings screen is generated from it.

Why a registry: the options of a feature that cannot be tried on the device (the trackball, a layout, a speed) are exposed
as settings instead of being guessed, so organisation and readability matter. Declaring a setting validates it at import
time and the tests enforce the conventions:
  - a short label (<= 30 characters) and ONE sentence of help (<= 120) that says what it does and when to change it;
  - named choices (<= 24 characters, an optional hint <= 70) rather than raw numbers when a name speaks better;
  - basic settings first, `advanced=True` ones in a separate section;
  - texts marked with N_() so they are translated (`tr_var` shows them).
Kinds: "choice" (one of several), "toggle" (on/off), "number" (range and step), "action" (a row that runs something).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .i18n import tr_var

KINDS = ("choice", "toggle", "number", "action")
_KEY = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")
MAX_LABEL, MAX_HELP, MAX_CHOICE, MAX_HINT = 30, 120, 24, 70


@dataclass(frozen=True)
class Choice:
    value: str
    label: str          # N_("…"): English text, the translation key
    hint: str = ""      # N_("…"): what this option means, shown when it is selected

    @property
    def title(self) -> str:
        return tr_var(self.label)

    @property
    def explanation(self) -> str:
        return tr_var(self.hint) if self.hint else ""


@dataclass(frozen=True)
class Setting:
    key: str                      # "<group>.<name>", lower case: the key in settings.json
    kind: str
    label: str                    # N_("…")
    help: str                     # N_("…"): one sentence
    default: object = None
    choices: tuple[Choice, ...] = ()
    minimum: float = 0
    maximum: float = 0
    step: float = 1
    unit: str = ""                # N_("…"), shown after a number: "ms", "counts"
    advanced: bool = False
    action: str = ""              # kind "action": the id the application handles

    @property
    def group(self) -> str:
        return self.key.split(".", 1)[0]

    @property
    def title(self) -> str:
        return tr_var(self.label)

    @property
    def description(self) -> str:
        return tr_var(self.help)

    def coerce(self, raw):
        """The valid value for `raw` (clamped and snapped for numbers) or ValueError."""
        if self.kind == "toggle":
            if not isinstance(raw, bool):
                raise ValueError(f"{self.key}: expected true or false")
            return raw
        if self.kind == "choice":
            if raw not in {c.value for c in self.choices}:
                raise ValueError(f"{self.key}: {raw!r} is not one of {[c.value for c in self.choices]}")
            return raw
        if self.kind == "number":
            if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                raise ValueError(f"{self.key}: expected a number")
            snapped = self.minimum + round((min(self.maximum, max(self.minimum, raw)) - self.minimum) / self.step) * self.step
            return int(snapped) if float(self.step).is_integer() and float(self.minimum).is_integer() else snapped
        raise ValueError(f"{self.key}: an action has no value")


@dataclass(frozen=True)
class Group:
    key: str
    label: str                    # N_("…")
    intro: str                    # N_("…"): what the group is for
    order: int = 100

    @property
    def title(self) -> str:
        return tr_var(self.label)

    @property
    def description(self) -> str:
        return tr_var(self.intro)


@dataclass
class Registry:
    groups: dict[str, Group] = field(default_factory=dict)
    settings: dict[str, Setting] = field(default_factory=dict)

    def group(self, g: Group) -> Group:
        if g.key in self.groups or not re.fullmatch(r"[a-z][a-z0-9_]*", g.key):
            raise ValueError(f"bad or duplicate group {g.key!r}")
        self.groups[g.key] = g
        return g

    def add(self, s: Setting) -> Setting:
        _validate(s, self)
        self.settings[s.key] = s
        return s

    def in_group(self, group: str, *, advanced: bool | None = None) -> list[Setting]:
        return [s for s in self.settings.values() if s.group == group and (advanced is None or s.advanced == advanced)]

    def ordered_groups(self) -> list[Group]:
        return sorted((g for g in self.groups.values() if self.in_group(g.key)), key=lambda g: (g.order, g.key))


def _validate(s: Setting, reg: Registry) -> None:
    def bad(msg: str):
        raise ValueError(f"setting {s.key!r}: {msg}")
    if not _KEY.match(s.key):
        bad("key must look like 'group.name' in lower case")
    if s.key in reg.settings:
        bad("declared twice")
    if s.group not in reg.groups:
        bad(f"group {s.group!r} is not declared")
    if s.kind not in KINDS:
        bad(f"kind must be one of {KINDS}")
    if not s.label.strip() or len(s.label) > MAX_LABEL:
        bad(f"label needed, at most {MAX_LABEL} characters")
    if not s.help.strip() or len(s.help) > MAX_HELP:
        bad(f"one sentence of help needed, at most {MAX_HELP} characters")
    if s.kind == "choice":
        values = [c.value for c in s.choices]
        if len(values) < 2 or len(set(values)) != len(values):
            bad("a choice needs at least two distinct options")
        if s.default not in values:
            bad("default must be one of the options")
        for c in s.choices:
            if not c.label.strip() or len(c.label) > MAX_CHOICE or len(c.hint) > MAX_HINT:
                bad(f"option {c.value!r}: label at most {MAX_CHOICE} characters, hint at most {MAX_HINT}")
    elif s.kind == "toggle":
        if not isinstance(s.default, bool):
            bad("default must be true or false")
    elif s.kind == "number":
        if not (s.minimum < s.maximum and s.step > 0):
            bad("needs minimum < maximum and a positive step")
        if s.default is None or s.coerce(s.default) != s.default:
            bad("default must lie in the range and on a step")
    elif s.kind == "action" and not s.action:
        bad("an action row needs the id of the action it runs")
    if s.kind != "choice" and s.choices:
        bad("only a choice has options")


REGISTRY = Registry()
