"""What an action and a context are. Each app declares its own actions; the common ones live in `common_actions`."""
from __future__ import annotations

from dataclasses import dataclass

from .i18n import tr, tr_var


@dataclass(frozen=True)
class Action:
    id: str  # "<group>.<name>", stable: it is the key of the user's keymap file
    label: str
    context: str
    keys: tuple[str, ...] = ()  # default chords (see keymap.normalize_chord)

    @property
    def title(self) -> str:
        """The label in the user's language (`label` is the English text and the translation key)."""
        return tr_var(self.label)


@dataclass(frozen=True)
class Context:
    parent: str | None  # a key is looked up in the active context, then in its parents
    label: str          # shown as a group title in the help and in the shortcut editor

    @property
    def title(self) -> str:
        return tr_var(self.label)


def action(id_: str, label: str, context: str, *keys: str) -> Action:
    return Action(id_, label, context, keys)
