"""The Actions menu shared by the apps: a short list of sections, then the actions of the chosen section.

A flat menu of every action is a dumping ground; this one opens on a handful of sections (Esc in a section goes back to the
list) followed by the app's own entries (settings, appearance, shortcuts). Pure data in, a `MenuLayer` out."""
from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.keymap import format_chord

from .layers import MenuItem, MenuLayer

# (key, English title, action ids in display order): what an app declares; titles go through tr() where they are shown.
Group = tuple[str, str, Sequence[str]]
Section = tuple[str, str, list[str]]


def place_in_groups(groups: Iterable[Group], available: Iterable[str]) -> list[Section]:
    """The sections that have at least one available action, in menu order. An action no group lists is not lost: it goes to
    a last section "More" (apps keep a test that this section stays empty, so a new action gets a proper place)."""
    have = list(available)
    placed: set[str] = set()
    sections: list[Section] = []
    for key, title, ids in groups:
        found = [a for a in ids if a in have]
        placed.update(found)
        if found:
            sections.append((key, title, found))
    rest = [a for a in have if a not in placed]
    if rest:
        sections.append(("more", "More", rest))
    return sections


def actions_menu(sections: list[tuple[str, list[str]]], keymap, run_action: Callable[[str], None], push: Callable[[MenuLayer], None],
                 extras: Sequence[MenuItem] = (), *, cursor: int = 0, key: str = "actions", title: str = "") -> MenuLayer:
    """`sections` = [(translated title, action ids)]. `push` shows a layer on top of the others."""
    items = [MenuItem(name, "›", run=lambda i=i: push(_section_menu(i, sections, keymap, run_action, push, extras, key, title)))
             for i, (name, _) in enumerate(sections)]
    items.extend(extras)
    return MenuLayer(title or tr("Actions"), items, cursor=min(cursor, len(items) - 1), key=key)


def _section_menu(index: int, sections, keymap, run_action, push, extras, key: str, title: str) -> MenuLayer:
    name, ids = sections[index]
    items = []
    for action_id in ids:
        keys = keymap.keys_for(action_id)
        items.append(MenuItem(keymap.actions[action_id].title, format_chord(keys[0]) if keys else "",
                              run=lambda a=action_id: run_action(a)))
    back = lambda: push(actions_menu(sections, keymap, run_action, push, extras, cursor=index, key=key, title=title))
    return MenuLayer(name, items, key=f"{key}.{index}", back=back)
