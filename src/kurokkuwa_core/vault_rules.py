"""What the vault holds among files: paths (a file, or a folder with all below it), tags and collections (by name, whatever
the case). Pure values; `Vault` stores them."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

KINDS = ("paths", "tags", "collections")


def _key(kind: str, key: str) -> str:
    if kind not in KINDS:
        raise ValueError(f"unknown kind of rule {kind!r}")
    return (key.rstrip("/") or "/") if kind == "paths" else key.casefold()


def _under(path: str, folder: str) -> bool:
    return path == folder or path.startswith(folder.rstrip("/") + "/")


@dataclass(frozen=True)
class Rules:
    paths: frozenset[str] = frozenset()
    tags: frozenset[str] = frozenset()
    collections: frozenset[str] = frozenset()

    def __bool__(self) -> bool:
        return bool(self.paths or self.tags or self.collections)

    @classmethod
    def from_data(cls, data) -> "Rules":
        """ValueError when the stored value cannot be understood."""
        if not isinstance(data, dict):
            raise ValueError("rules")
        out = {}
        for kind in KINDS:
            values = data.get(kind, [])
            if not isinstance(values, list) or not all(isinstance(v, str) for v in values):
                raise ValueError(kind)
            out[kind] = frozenset(_key(kind, v) for v in values)
        return cls(**out)

    def to_data(self) -> dict:
        return {kind: sorted(getattr(self, kind)) for kind in KINDS}

    def has(self, kind: str, key: str) -> bool:
        return _key(kind, key) in getattr(self, kind)

    def folder_of(self, path: str) -> str:
        """The path rule that covers `path`, the closest one; empty when none does."""
        return max((r for r in self.paths if _under(path, r)), key=len, default="")

    def changed(self, kind: str, key: str, on: bool) -> "Rules":
        key = _key(kind, key)
        values = getattr(self, kind) - {key}
        return replace(self, **{kind: values | {key} if on else values})

    def renamed(self, kind: str, old: str, new: str) -> "Rules":
        return self.changed(kind, old, False).changed(kind, new, True) if self.has(kind, old) else self

    def moved(self, pairs: Iterable[tuple[str, str]]) -> "Rules":
        """The path rules follow files and folders that moved."""
        paths = set(self.paths)
        for old, new in pairs:
            old = _key("paths", old)
            for rule in [r for r in paths if _under(r, old)]:
                paths.remove(rule)
                paths.add(_key("paths", new.rstrip("/") + rule[len(old):]))
        return replace(self, paths=frozenset(paths))
