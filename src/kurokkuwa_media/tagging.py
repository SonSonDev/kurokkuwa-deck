"""Tags with two levels (`artist:mimo`, `parody:granblue`, or plain `sci-fi`) on top of `Library`: reading a tag as a
namespace and a value, the two-level list, completion while typing, and the changes that touch many comics at once (merge,
rename a whole namespace). A tag stays one string in the library, so old tags and the export format are unchanged. Pure."""
from __future__ import annotations

import zlib
from collections.abc import Iterable
from dataclasses import dataclass

from .library import Library, normalize_tag

SLOTS = 8                                                      # the palette slots a skin colours a namespace with
DEFAULT_SLOTS = {"artist": 0, "group": 1, "parody": 2, "character": 3, "genre": 4, "language": 5}
SUGGESTED = tuple(DEFAULT_SLOTS)                               # offered when typing a namespace


def split_tag(name: str) -> tuple[str, str]:
    """("artist", "mimo") for "artist:mimo"; ("", "sci-fi") for a plain tag."""
    space, sep, value = name.partition(":")
    return (space, value) if sep else ("", name)


def namespace_slot(namespace: str, chosen: dict[str, int] | None = None) -> int | None:
    """The palette slot of a namespace: the owner's choice, else a fixed one for the usual namespaces, else one taken from a
    stable hash of its name (so it is the same on every run). None for a plain tag: it has no colour."""
    if not namespace:
        return None
    key = namespace.lower()
    if chosen and key in chosen:
        return chosen[key] % SLOTS
    return DEFAULT_SLOTS.get(key, zlib.crc32(key.encode()) % SLOTS)


@dataclass(frozen=True)
class NamespaceRow:
    namespace: str                          # "" for the tags without one
    tags: tuple[tuple[str, int], ...]       # (full tag name, comics) in the namespace, by value
    comics: int                             # comics carrying at least one of its tags

    @property
    def values(self) -> int:
        return len(self.tags)


def namespaces(lib: Library) -> list[NamespaceRow]:
    """The two-level list: the namespaces in alphabetical order (the plain tags last, as "")."""
    groups: dict[str, list[tuple[str, int]]] = {}
    for name, count in lib.all_tags():
        groups.setdefault(split_tag(name)[0], []).append((name, count))
    out = []
    for ns in sorted(groups, key=lambda n: (n == "", n.lower())):
        tags = tuple(sorted(groups[ns], key=lambda t: split_tag(t[0])[1].lower()))
        comics = len({p for name, _ in tags for p in lib.paths_with(name)})
        out.append(NamespaceRow(ns, tags, comics))
    return out


def grouped(names: list[str]) -> list[tuple[str, list[str]]]:
    """The tags of one item grouped by namespace: [("artist", ["mimo"]), ("", ["sci-fi"])], plain tags last."""
    groups: dict[str, list[str]] = {}
    for name in names:
        space, value = split_tag(name)
        groups.setdefault(space, []).append(value)
    return [(ns, sorted(groups[ns], key=str.lower)) for ns in sorted(groups, key=lambda n: (n == "", n.lower()))]


def paths_matching(lib: Library, selector: str) -> set[str]:
    """The comics a filter selects: a tag name, or `artist:*` for any tag of a namespace."""
    if selector.endswith(":*"):
        space = selector[:-2].lower()
        return {p for name, _ in lib.all_tags() if split_tag(name)[0].lower() == space for p in lib.paths_with(name)}
    return set(lib.paths_with(selector))


def look_alikes(tags: Iterable[tuple[str, int]]) -> list[tuple[str, list[str]]]:
    """Tags that differ only by case, underscores or dashes (`artist:mizuryu_kei`, `artist:mizuryu-kei`): for each set, (the one to
    keep, those that would go into it). The most used is kept; on a tie the dashed spelling, the one `normalize_tag` writes."""
    groups: dict[str, list[tuple[str, int]]] = {}
    for name, count in tags:
        groups.setdefault(name.casefold().replace("_", "-"), []).append((name, count))
    out = []
    for members in groups.values():
        if len(members) > 1:
            keep = max(members, key=lambda m: (m[1], "_" not in m[0], m[0]))[0]
            out.append((keep, sorted(n for n, _ in members if n != keep)))
    return sorted(out)


def complete(text: str, lib: Library) -> str:
    """Tab in the tag dialog: finish the last word being typed. Before a colon it completes a namespace (those in use, then the
    suggested ones) or a plain tag; after it, a value already used in that namespace. The longest common start of the matches is
    inserted; when only one matches it is finished: a namespace gets its colon, anything else a space."""
    head, _, word = text.rpartition(" ")
    prefix = "-" if word.startswith("-") else ""
    bare = word[len(prefix):].lstrip("#")
    space, sep, value = bare.partition(":")
    used = [t for t, _ in lib.all_tags()]
    if sep:
        pool = sorted({split_tag(t)[1] for t in used if split_tag(t)[0].lower() == space.lower()}, key=str.lower)
        wanted, finish = value, lambda v, one: f"{prefix}{space}:{v}" + (" " if one else "")
        spaces: set[str] = set()
    else:
        spaces = {split_tag(t)[0] for t in used if split_tag(t)[0]} | set(SUGGESTED)
        pool = sorted(spaces | {t for t in used if ":" not in t}, key=str.lower)
        wanted, finish = bare, lambda v, one: f"{prefix}{v}" + ((":" if v in spaces else " ") if one else "")
    matches = [v for v in pool if v.lower().startswith(wanted.lower())]
    if not matches:
        return text
    return (head + " " if head else "") + finish(_common_start(matches) if len(matches) > 1 else matches[0], len(matches) == 1)


def _common_start(words: list[str]) -> str:
    first = min(words, key=len)
    for i, ch in enumerate(first):
        if any(w[i].lower() != ch.lower() for w in words):
            return first[:i]
    return first


def tag_order(lib: Library, name: str) -> list[str]:
    """The files of a tag in the order the owner gave them (empty until a first reordering)."""
    return [r[0] for r in lib.db.execute("SELECT o.path FROM tag_order o JOIN tags t ON t.id = o.tag_id WHERE t.name = ? "
                                         "ORDER BY o.position, o.path", (normalize_tag(name),))]


def set_tag_order(lib: Library, name: str, paths: list[str]) -> None:
    """Write the whole order of a tag at once (nothing when the tag does not exist)."""
    row = lib.db.execute("SELECT id FROM tags WHERE name = ?", (normalize_tag(name),)).fetchone()
    if row is None:
        return
    with lib.db:
        lib.db.execute("DELETE FROM tag_order WHERE tag_id = ?", (row[0],))
        lib.db.executemany("INSERT INTO tag_order(tag_id, path, position) VALUES (?, ?, ?)",
                           [(row[0], p, i) for i, p in enumerate(dict.fromkeys(paths))])


def merge_tag(lib: Library, old: str, new: str) -> bool:
    """Move every comic of the tag `old` to `new` (which may exist already) and drop `old`. False when either name is not valid."""
    old, new = normalize_tag(old), normalize_tag(new)
    if not old or not new or old.lower() == new.lower():
        return False
    paths = lib.paths_with(old)
    with lib.db:
        lib.tag(paths, [new])
        lib.db.execute("DELETE FROM tags WHERE name = ?", (old,))
    return True


def rename_namespace(lib: Library, old: str, new: str) -> int:
    """`artist:` becomes `author:` on every tag that has it (merging when the new name already exists). Returns the tags changed."""
    old, new = old.strip().lower(), _word_ns(new)
    if not old or not new or old == new:
        return 0
    changed = 0
    for name, _ in lib.all_tags():
        space, value = split_tag(name)
        if space.lower() == old:
            changed += merge_tag(lib, name, f"{new}:{value}")
    colour = lib.colours().get(old)
    if colour is not None and changed:
        lib.set_colour(new, colour)
        lib.set_colour(old, None)
    return changed


def _word_ns(text: str) -> str:
    return normalize_tag(text + ":x").partition(":")[0] if text.strip() else ""
