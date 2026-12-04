"""Values of the registered settings, stored in one JSON file (atomic). Only values that differ from the default are written."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from .i18n import tr
from .jsonstore import read_json, write_json
from .settings_schema import REGISTRY, Registry, Setting

FILE_VERSION = 1


class SettingsStore:
    def __init__(self, path: Path | None = None, registry: Registry = REGISTRY):
        self.path, self.registry = Path(path) if path else None, registry
        self._values: dict[str, object] = {}
        self._unknown: dict[str, object] = {}  # keys of other versions: written back untouched
        self._listeners: list[Callable[[str], None]] = []
        self.problems: list[str] = []
        if self.path:
            self._load()

    # --- reading
    def get(self, key: str):
        s = self.registry.settings[key]
        return self._values.get(key, s.default)

    def is_default(self, key: str) -> bool:
        return key not in self._values

    def changed_count(self, group: str) -> int:
        return sum(1 for s in self.registry.in_group(group) if not self.is_default(s.key))

    def snapshot(self) -> dict[str, object]:
        """Every value (defaults included): handy for building a config object."""
        return {k: self.get(k) for k, s in self.registry.settings.items() if s.kind != "action"}

    # --- changing
    def subscribe(self, callback: Callable[[str], None]) -> None:
        self._listeners.append(callback)

    def set(self, key: str, raw) -> object:
        s: Setting = self.registry.settings[key]
        value = s.coerce(raw)
        if value == s.default:
            self._values.pop(key, None)
        else:
            self._values[key] = value
        self._changed(key)
        return value

    def reset(self, key: str) -> None:
        if self._values.pop(key, None) is not None:
            self._changed(key)

    def reset_group(self, group: str) -> None:
        for s in self.registry.in_group(group):
            self.reset(s.key)

    def _changed(self, key: str) -> None:
        if self.path:
            try:
                self.save()
            except OSError as exc:
                self.problems.append(tr("Could not save the settings: {error}", error=exc))
        for cb in self._listeners:
            cb(key)

    # --- files
    def save(self) -> None:
        write_json(self.path, {"version": FILE_VERSION, "values": dict(sorted({**self._unknown, **self._values}.items()))})

    def _load(self) -> None:
        try:
            data = read_json(self.path)
        except (OSError, ValueError) as exc:
            self.problems.append(tr("{path}: unreadable ({error}); defaults used", path=self.path, error=exc))
            return
        values = data.get("values") if isinstance(data, dict) else None
        if not isinstance(values, dict):
            if data is not None:
                self.problems.append(tr("{path}: not a JSON object; defaults used", path=self.path))
            return
        values, migrated = self._migrated(values)
        for key, raw in values.items():
            s = self.registry.settings.get(key)
            if s is None or s.kind == "action":
                self._unknown[key] = raw
                continue
            try:
                value = s.coerce(raw)
            except ValueError as exc:
                self.problems.append(str(exc))
                continue
            if value != s.default:
                self._values[key] = value
        if migrated and self.path:
            try:
                self.save()          # write the new keys now, so the old ones do not linger in the file
            except OSError as exc:
                self.problems.append(tr("Could not save the settings: {error}", error=exc))

    def _migrated(self, values: dict) -> tuple[dict, bool]:
        """Move values stored under keys that were renamed (or split) to their new keys. A value already stored under the
        new key wins: it was chosen after the reorganisation."""
        out, moved = dict(values), False
        for old, targets in self.registry.renames.items():
            if old in out:
                raw = out.pop(old)
                for target in targets:
                    out.setdefault(target, raw)
                moved = True
        return out, moved
