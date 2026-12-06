"""The vault: one code for the device, and whether it is open. Pure: no Pygame, clocks and folders can be injected.

Two files:
  `vault.json` in the shared configuration folder (mode 600): the salted hash of the code and the wrong tries;
  `vault.json` in the runtime folder (memory, gone at reboot): until when the vault is open, read by every app.

Everything fails closed: no state, an unreadable one, a past expiry or a sleep of the device mean locked. See `docs/VAULT.md`.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import hmac
import json
import os
import secrets
import time
from collections.abc import Callable, Sequence
from pathlib import Path

from .atomic import write_atomic
from .jsonstore import read_json
from .log import get as get_logger
from .paths import shared_config_dir, shared_runtime_dir
from .vault_rules import Rules

log = get_logger(__name__)

VERSION = 1
MIN_LENGTH, MAX_LENGTH = 6, 64      # chords in a code
FREE_TRIES = 3                      # wrong codes before a wait is imposed
FIRST_WAIT, LONGEST_WAIT = 1.0, 300.0
SLEEP_SLACK = 2.0                   # the clocks may drift this much apart without the device having slept
WRITE_EVERY = 5.0                   # activity moves the expiry only when it gains this many seconds
_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}


def awake_clock() -> float:
    """Seconds since boot, sleep included."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def slept_clock() -> float:
    """Seconds the device has spent asleep since boot (the boot clock counts them, the monotonic one does not)."""
    return time.clock_gettime(time.CLOCK_BOOTTIME) - time.clock_gettime(time.CLOCK_MONOTONIC)


def wait_after(failures: int) -> float:
    """The wait imposed after this many wrong codes in a row."""
    return 0.0 if failures < FREE_TRIES else min(LONGEST_WAIT, FIRST_WAIT * 2 ** min(failures - FREE_TRIES, 30))


def _digest(chords: Sequence[str], salt: bytes) -> bytes:
    return hashlib.scrypt("\x1f".join(chords).encode("utf-8"), salt=salt, **_SCRYPT)


class Vault:
    def __init__(self, config: str | Path, runtime: str | Path | None, *, clock: Callable[[], float] = awake_clock,
                 slept: Callable[[], float] = slept_clock, wall: Callable[[], float] = time.time):
        """`runtime` None: no folder in memory to share the state through, so it stays in this process."""
        self.config = Path(config)
        self.runtime = Path(runtime) if runtime else None
        self._clock, self._slept, self._wall = clock, slept, wall
        self._own: dict | None = None

    @classmethod
    def for_shared(cls, shared_dir: str | Path) -> "Vault":
        """The vault of the apps that keep their shared settings in `shared_dir`; another folder than the usual one
        (tests, trials) keeps its state inside itself, so it never touches the real vault."""
        shared = Path(shared_dir)
        runtime = shared_runtime_dir() if shared == shared_config_dir() else shared / "runtime"
        return cls(shared / "vault.json", runtime)

    # --- the code
    def _record(self) -> dict | None:
        """The stored code; None when there is none; {} when the file is there but cannot be understood."""
        try:
            data = read_json(self.config)
        except (OSError, ValueError) as exc:
            log.warning("the vault file cannot be read: %s", exc)
            return {}
        if data is None:
            return None
        try:
            bytes.fromhex(data["salt"]), bytes.fromhex(data["hash"])
            int(data.get("failures", 0)), float(data.get("failed_at", 0))
            if not all(isinstance(a, str) for a in _list(data.get("apps", []))):
                raise ValueError("apps")
            Rules.from_data(data.get("rules", {}))
        except (KeyError, TypeError, ValueError, AttributeError):
            log.warning("the vault file is damaged")
            return {}
        return data

    @property
    def has_code(self) -> bool:
        return self._record() is not None

    @property
    def damaged(self) -> bool:
        return self._record() == {}

    def set_code(self, chords: Sequence[str]) -> None:
        """Choose or change the code and open the vault. Allowed with no code yet, or while open. Raises OSError."""
        if not MIN_LENGTH <= len(chords) <= MAX_LENGTH:
            raise ValueError("code length")
        if self.has_code and not self.unlocked():
            raise PermissionError("the vault is locked")
        salt = secrets.token_bytes(16)
        kept = {k: v for k, v in (self._record() or {}).items() if k in ("apps", "rules")}
        self._save({**kept, "version": VERSION, "salt": salt.hex(), "hash": _digest(chords, salt).hex(), "failures": 0, "failed_at": 0})
        self._open(None)

    def wait_left(self) -> float:
        """Seconds before a code may be tried again."""
        record = self._record()
        if not record:
            return 0.0
        wait = wait_after(int(record.get("failures", 0)))
        # a clock set back cannot make the wait longer than it was
        return max(0.0, min(wait, float(record.get("failed_at", 0)) + wait - self._wall()))

    def unlock(self, chords: Sequence[str], idle: float | None) -> bool:
        """Open the vault if the code is right (`idle`: seconds without input before it closes, None for never).
        A wrong code is counted; one tried during the wait is refused unread."""
        with self._exclusive(self.config):
            record = self._record()
            if not record or self.wait_left() > 0:
                return False
            right = hmac.compare_digest(_digest(chords, bytes.fromhex(record["salt"])), bytes.fromhex(record["hash"]))
            failures = 0 if right else int(record.get("failures", 0)) + 1
            if failures != record.get("failures", 0):
                try:
                    self._save({**record, "failures": failures, "failed_at": 0 if right else self._wall()})
                except OSError as exc:
                    log.warning("could not count the tries: %s", exc)
                    return False                      # tries that cannot be counted could be repeated without end
        if right:
            self._open(idle)
        return right

    def _save(self, record: dict) -> None:
        write_atomic(self.config, _json(record), private=True, fsync=True)

    # --- what it holds: whole applications, by the class of their window (or their name when they declare none)
    def protects(self, app: str) -> bool:
        """Whether a rule covers this application. With a damaged file nobody can tell: yes."""
        record = self._record()
        return record is not None and (not record or app in record.get("apps", ()))

    def concealed(self, app: str) -> bool:
        """Covered by a rule, and the vault is closed."""
        return self.protects(app) and not self.unlocked()

    def concealed_apps(self) -> frozenset[str]:
        """The applications to leave out of a list now. Empty with a damaged file: their names are not known then."""
        record = self._record()
        return frozenset(record.get("apps", ())) if record and not self.unlocked() else frozenset()

    def set_protected(self, app: str, protected: bool) -> None:
        """Put an application in the vault or take it out. Only while open. Raises OSError."""
        with self._exclusive(self.config):
            if not self.unlocked():
                raise PermissionError("the vault is locked")
            record = self._record()
            apps = set(record.get("apps", ())) - {app}
            self._save({**record, "apps": sorted(apps | {app} if protected else apps)})

    # --- what it holds among files (see vault_rules)
    def rules(self) -> Rules | None:
        """None with a damaged file: nobody can tell what is held."""
        record = self._record()
        if record is None:
            return Rules()
        return Rules.from_data(record.get("rules", {})) if record else None

    def set_rule(self, kind: str, key: str, on: bool) -> None:
        """Put something in or take it out. Only while open. Raises OSError."""
        self._change_rules(lambda r: r.changed(kind, key, on), open_only=True)

    def rename_rule(self, kind: str, old: str, new: str) -> None:
        """A held tag or collection got another name. Only while open (a closed vault does not show it to rename)."""
        self._change_rules(lambda r: r.renamed(kind, old, new), open_only=True)

    def follow(self, pairs) -> None:
        """Files or folders moved: path rules move along, open or closed."""
        self._change_rules(lambda r: r.moved(pairs), open_only=False)

    def forget(self, deleted, keep=lambda rule: False) -> None:
        """Files or folders were deleted for good: the path rules that pointed at them go, open or closed (this unhides
        nothing: those paths are gone). `keep(rule)`: a copy of it is still somewhere, such as the trash."""
        self._change_rules(lambda r: r.forgotten(deleted, os.path.lexists, keep), open_only=False)

    def _change_rules(self, change, *, open_only: bool) -> None:
        with self._exclusive(self.config):
            if open_only and not self.unlocked():
                raise PermissionError("the vault is locked")
            record = self._record()
            if not record:
                return
            before = Rules.from_data(record.get("rules", {}))
            after = change(before)
            if after != before:
                self._save({**record, "rules": after.to_data()})

    # --- open or closed
    def unlocked(self) -> bool:
        state = self._state()
        if state is None or self._record() in (None, {}):
            return False
        try:
            until = state["until"]
            if abs(self._slept() - float(state["slept"])) > SLEEP_SLACK:
                return False
            return until is None or self._clock() < float(until)
        except (KeyError, TypeError, ValueError):
            return False

    def touch(self, idle: float | None) -> None:
        """Input happened: an open vault closes `idle` seconds from now (None: never). A closed one stays closed."""
        with self._exclusive(self._state_file()):
            if not self.unlocked():
                return
            until = self._state()["until"]
            new = None if idle is None else self._clock() + idle
            if (until is None) != (new is None) or (new is not None and not 0 <= new - until < WRITE_EVERY):
                self._write_state({"until": new, "slept": self._state()["slept"]})

    def lock(self) -> None:
        """Close the vault for every app, now."""
        self._own = None
        path = self._state_file()
        if path is None:
            return
        with self._exclusive(path):
            try:
                path.unlink(missing_ok=True)
            except OSError as exc:
                log.warning("could not remove the vault state: %s", exc)
                self._write_state({"until": 0, "slept": 0})

    def _open(self, idle: float | None) -> None:
        with self._exclusive(self._state_file()):
            self._write_state({"until": None if idle is None else self._clock() + idle, "slept": self._slept()})

    def _state_file(self) -> Path | None:
        return self.runtime / "vault.json" if self.runtime else None

    def _state(self) -> dict | None:
        path = self._state_file()
        if path is None:
            return self._own
        try:
            data = read_json(path)
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def _write_state(self, state: dict) -> None:
        path = self._state_file()
        if path is None:
            self._own = state
            return
        try:
            write_atomic(path, _json(state), private=True)
        except OSError as exc:
            log.warning("could not write the vault state: %s", exc)

    @contextlib.contextmanager
    def _exclusive(self, path: Path | None):
        """One app at a time between reading and writing `path`, so that locking cannot be undone by a late write."""
        handle = None
        if path is not None:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                handle = os.open(path.with_name(f".{path.name}.lock"), os.O_CREAT | os.O_RDWR, 0o600)
                fcntl.flock(handle, fcntl.LOCK_EX)
            except OSError as exc:
                log.debug("no lock file: %s", exc)
        try:
            yield
        finally:
            if handle is not None:
                os.close(handle)


def _list(value) -> list:
    if not isinstance(value, list):
        raise ValueError("not a list")
    return value


def _json(data: dict) -> str:
    return json.dumps(data) + "\n"
