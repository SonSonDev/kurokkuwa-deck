"""The gate of the comics when there is a vault: what its rules hold does not exist while it is closed. Pure: no Pygame.

`reload` computes what is held (rules on paths, tags and collections, turned into a set of paths); the questions are then
cheap, and `covered` may be asked from the cover threads."""
from __future__ import annotations

from collections.abc import Callable

from kurokkuwa_core.vault import Vault
from kurokkuwa_core.vault_rules import Rules
from kurokkuwa_media import collections as col
from kurokkuwa_media import tagging
from kurokkuwa_media.library import Library

from .catalogue import OpenGate


class VaultGate(OpenGate):
    def __init__(self, vault: Vault, library: Library | None, mark: Callable[[], bool] = lambda: True):
        self.vault, self.library, self._mark = vault, library, mark
        self.rules: Rules | None = Rules()
        self.open = False
        self._paths: frozenset[str] = frozenset()
        self.grew: Callable[[], None] = lambda: None      # more is held than before (cached pictures must go)
        self.reload()

    def reload(self) -> None:
        before = (self.rules, self._paths)
        self.rules, self.open = self.vault.rules(), self.vault.unlocked()
        paths: set[str] = set()
        if self.rules and self.library is not None:
            for tag in self.rules.tags:
                paths.update(self.library.paths_with(tag))
            for c in col.all_collections(self.library):
                if self.rules.has("collections", c.name):
                    paths.update(col.paths(self.library, c.id))
        self._paths = frozenset(paths)
        old_rules, old_paths = before
        if self._paths - old_paths or (self.rules and old_rules is not None and self.rules.paths - old_rules.paths):
            self.grew()

    @property
    def holds_something(self) -> bool:
        return self.rules is None or bool(self.rules)

    def covered(self, path: str) -> bool:
        """Held by a rule, whether the vault is open or not. With damaged rules: everything."""
        rules = self.rules
        return rules is None or bool(rules.folder_of(path)) or path in self._paths

    def visible(self, path: str) -> bool:
        return self.open or not self.covered(path)

    def visible_tag(self, name: str) -> bool:
        return self.open or (self.rules is not None and not self.rules.has("tags", name))

    def visible_collection(self, name: str) -> bool:
        return self.open or (self.rules is not None and not self.rules.has("collections", name))

    def marked(self, path: str) -> bool:
        return self.open and self.covered(path) and self._mark()

    def namespace_free(self, namespace: str) -> bool:
        if self.open:
            return True
        space = namespace.strip().casefold()
        return self.rules is not None and not any(tagging.split_tag(t)[0] == space for t in self.rules.tags)

    # --- keeping the rules true
    def renamed(self, kind: str, old: str, new: str) -> None:
        if self.open:
            self.vault.rename_rule(kind, old, new)

    def removed(self, kind: str, key: str) -> None:
        if self.open and self.rules and self.rules.has(kind, key):
            self.vault.set_rule(kind, key, False)

    def moved(self, pairs) -> None:
        self.vault.follow(pairs)
        self.reload()

    def put(self, kind: str, key: str, inside: bool) -> None:
        """Only while open. Raises OSError or PermissionError."""
        self.vault.set_rule(kind, key, inside)
        self.reload()
