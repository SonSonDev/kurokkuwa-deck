"""Where the server is and the session to reuse: `~/.config/kurokkuwa-silentfill/connection.json` (mode 0600).

Only the address and the session token are kept. The passphrase is asked at every login and never written.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from kurokkuwa_core.jsonstore import read_json, write_json


@dataclass
class Connection:
    origin: str = ""
    session: str = ""

    def save(self, path: Path) -> None:
        write_json(path, {"origin": self.origin, "session": self.session})
        os.chmod(path, 0o600)  # the session token is a credential


def load_connection(path: Path) -> Connection:
    try:
        data = read_json(path)
    except (OSError, ValueError):
        return Connection()
    if not isinstance(data, dict):
        return Connection()
    origin, session = data.get("origin"), data.get("session")
    return Connection(origin if isinstance(origin, str) else "", session if isinstance(session, str) else "")
