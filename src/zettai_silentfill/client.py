"""Client of the Silent Fill API (`/api/v1`). Standard library only, no Pygame: it runs in a worker thread.

The server hides the app under a secret path but the API lives at `/api/v1` of the same host, so only the origin
(scheme + host) is needed. The session is a cookie (30-day sliding expiry); the passphrase is sent once, never kept.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from http.cookiejar import Cookie, CookieJar
from pathlib import Path

SESSION_COOKIE = "sf_session"
# Cloudflare (in front of the server) refuses the default "Python-urllib" identity with a 403 (error 1010).
USER_AGENT = "zettai-silentfill/0.1"
TIMEOUT_S = 20
CHUNK = 256 * 1024


class ApiError(Exception):
    """A request that failed: `status` is the HTTP status (0 when the server could not be reached)."""

    def __init__(self, status: int, message: str, code: str = "", retry_after: int = 0):
        super().__init__(message)
        self.status, self.code, self.retry_after = status, code, retry_after

    @property
    def unauthorized(self) -> bool:
        return self.status == 401


@dataclass(frozen=True)
class Item:
    id: str
    kind: str                  # "file", "text" or "link"
    title: str
    body: str | None
    mime: str | None
    size: int | None
    number: int | None
    preview: str | None        # "image", "pdf", "text", "video" or None
    thumbnail: bool
    tags: tuple[str, ...]
    pinned: bool
    created_at: str
    expires_at: str | None
    site: str | None = None    # link cards: the site name

    @staticmethod
    def parse(raw: dict) -> "Item":
        card = raw.get("card") or {}
        return Item(
            id=str(raw["id"]), kind=str(raw["kind"]), title=str(raw.get("title") or ""), body=raw.get("body"),
            mime=raw.get("mime"), size=raw.get("size"), number=raw.get("number"), preview=raw.get("preview"),
            thumbnail=bool(raw.get("thumbnail")), tags=tuple(raw.get("tags") or ()), pinned=bool(raw.get("pinned")),
            created_at=str(raw.get("createdAt") or ""), expires_at=raw.get("expiresAt"), site=card.get("site"),
        )


def normalise_origin(text: str) -> str:
    """`https://host` from whatever was typed (a bare host, a full address with the secret path, a trailing slash)."""
    text = text.strip()
    if not text:
        raise ValueError("empty address")
    if "://" not in text:
        text = "https://" + text
    parts = urllib.parse.urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("not a web address")
    return f"{parts.scheme}://{parts.netloc}"


def safe_filename(name: str) -> str:
    """A file name that cannot leave its folder or hide: no separators, no leading dots, never empty."""
    cleaned = re.sub(r"[\x00-\x1f/\\]", "_", name).strip().lstrip(".")
    return cleaned[:200] or "file"


def unique_path(folder: Path, name: str) -> Path:
    """`folder/name`, or `folder/name (2)`… so that nothing is overwritten."""
    target = folder / safe_filename(name)
    stem, suffix, n = target.stem, target.suffix, 2
    while target.exists():
        target = folder / f"{stem} ({n}){suffix}"
        n += 1
    return target


class SilentFillClient:
    def __init__(self, origin: str, session: str = ""):
        self.origin = normalise_origin(origin)
        self._jar = CookieJar()
        self._opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self._jar))
        if session:
            self._set_session(session)

    # --- session
    @property
    def session(self) -> str:
        """The session token (what to keep between runs), or ""."""
        return next((c.value or "" for c in self._jar if c.name == SESSION_COOKIE), "")

    def _set_session(self, value: str) -> None:
        host = urllib.parse.urlsplit(self.origin).hostname or ""
        self._jar.set_cookie(Cookie(0, SESSION_COOKIE, value, None, False, host, True, False, "/", True,
                                    self.origin.startswith("https"), None, True, None, None, {}))

    def login(self, passphrase: str) -> None:
        self._json("POST", "/auth/login", {"passphrase": passphrase})

    def logout(self) -> None:
        self._json("POST", "/auth/logout", {})

    def is_authenticated(self) -> bool:
        return bool(self._json("GET", "/auth/session").get("authenticated"))

    # --- items
    def list_items(self, query: str = "", tag: str = "") -> list[Item]:
        params = {k: v for k, v in (("q", query), ("tag", tag)) if v}
        suffix = "?" + urllib.parse.urlencode(params) if params else ""
        data = self._json("GET", "/items" + suffix)
        return [Item.parse(raw) for raw in data.get("items", [])]

    def create(self, content: str, ttl_seconds: int | None = None) -> Item:
        body: dict = {"content": content}
        if ttl_seconds is not None:
            body["ttlSeconds"] = ttl_seconds
        return Item.parse(self._json("POST", "/items", body)["item"])

    def delete(self, item_id: str) -> None:
        self._json("DELETE", f"/items/{urllib.parse.quote(item_id, safe='')}")

    def tags(self) -> list[dict]:
        return list(self._json("GET", "/tags").get("tags", []))

    def text_preview(self, item_id: str) -> str:
        return self._bytes(f"/items/{urllib.parse.quote(item_id, safe='')}/preview", limit=64 * 1024).decode("utf-8", "replace")

    def thumbnail(self, item_id: str) -> bytes:
        return self._bytes(f"/items/{urllib.parse.quote(item_id, safe='')}/thumbnail", limit=4 * 1024 * 1024)

    def download(self, item_id: str, folder: Path, name: str) -> Path:
        """Stream a file into `folder` under a name that never overwrites; the partial file is removed on failure."""
        target = unique_path(folder, name)
        tmp = target.with_name(target.name + ".part")
        try:
            with self._open("GET", f"/items/{urllib.parse.quote(item_id, safe='')}/content") as resp, tmp.open("wb") as out:
                while chunk := resp.read(CHUNK):
                    out.write(chunk)
            tmp.replace(target)
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            raise ApiError(0, str(exc)) from exc
        except ApiError:
            tmp.unlink(missing_ok=True)
            raise
        return target

    # --- plumbing
    def _open(self, method: str, path: str, data: bytes | None = None):
        req = urllib.request.Request(f"{self.origin}/api/v1{path}", data=data, method=method)
        req.add_header("User-Agent", USER_AGENT)
        if data is not None:
            req.add_header("Content-Type", "application/json")
        try:
            return self._opener.open(req, timeout=TIMEOUT_S)
        except urllib.error.HTTPError as exc:
            message, code, retry = _problem(exc)
            raise ApiError(exc.code, message, code, retry) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(0, str(getattr(exc, "reason", exc))) from exc

    def _json(self, method: str, path: str, body: dict | None = None) -> dict:
        with self._open(method, path, json.dumps(body).encode() if body is not None else None) as resp:
            raw = resp.read()
        return json.loads(raw) if raw else {}

    def _bytes(self, path: str, limit: int) -> bytes:
        with self._open("GET", path) as resp:
            return resp.read(limit)


def _problem(exc: urllib.error.HTTPError) -> tuple[str, str, int]:
    try:
        err = json.loads(exc.read() or b"{}").get("error", {})
        return str(err.get("message") or exc.reason), str(err.get("code") or ""), int(err.get("retryAfterSeconds") or 0)
    except (ValueError, AttributeError, TypeError):
        return str(exc.reason), "", 0
