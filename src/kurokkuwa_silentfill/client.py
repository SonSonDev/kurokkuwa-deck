"""Client of the Silent Fill API (`/api/v1`). Standard library only, no Pygame: it runs in a worker thread.

The server hides the app under a secret path but the API lives at `/api/v1` of the same host, so only the origin
(scheme + host) is needed. The session is a cookie (30-day sliding expiry); the passphrase is sent once, never kept.
"""
from __future__ import annotations

import json
import mimetypes
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from http.cookiejar import Cookie, CookieJar
from collections.abc import Callable
from pathlib import Path
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

SESSION_COOKIE = "sf_session"
# Cloudflare (in front of the server) refuses the default "Python-urllib" identity with a 403 (error 1010).
USER_AGENT = "kurokkuwa-silentfill/0.1"
TIMEOUT_S = 20
CHUNK = 256 * 1024
UPLOAD_ATTEMPTS = 6          # tries per chunk before giving up (the wait grows: 1, 2, 4… seconds)
Progress = Callable[[int, int], None]   # (bytes sent, total bytes)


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


class Cancelled(Exception):
    """The user stopped an upload; what the server had received was deleted."""


class _ChunkBody:
    """The bytes of one upload chunk, read piece by piece so progress and cancel work inside a 20 MiB request."""

    def __init__(self, handle, length: int, base: int, total: int, progress: Progress | None, cancel: threading.Event | None):
        self._handle, self._left, self._sent, self._total = handle, length, base, total
        self._progress, self._cancel = progress, cancel

    def read(self, size: int = -1) -> bytes:
        if self._cancel is not None and self._cancel.is_set():
            raise Cancelled()
        size = self._left if size is None or size < 0 else min(size, self._left)
        data = self._handle.read(min(size, CHUNK))
        self._left -= len(data)
        self._sent += len(data)
        if self._progress:
            self._progress(self._sent, self._total)
        return data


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

    def default_ttl(self) -> int | None:
        """The lifetime new items get unless told otherwise (shared setting of the server; None = never expires)."""
        value = self._json("GET", "/settings").get("defaultTtlSeconds")
        return value if isinstance(value, int) and not isinstance(value, bool) else None

    def delete(self, item_id: str) -> None:
        self._json("DELETE", f"/items/{urllib.parse.quote(item_id, safe='')}")

    def tags(self) -> list[dict]:
        return list(self._json("GET", "/tags").get("tags", []))

    def text_preview(self, item_id: str) -> str:
        """The first lines of a text file (the server answers `{"text": …, "truncated": …}`)."""
        data = self._json("GET", f"/items/{urllib.parse.quote(item_id, safe='')}/preview")
        return str(data.get("text") or "")

    def thumbnail(self, item_id: str) -> bytes:
        return self._bytes(f"/items/{urllib.parse.quote(item_id, safe='')}/thumbnail", limit=4 * 1024 * 1024)

    def download(self, item_id: str, folder: Path, name: str, progress: Progress | None = None,
                 cancel: threading.Event | None = None, size: int = 0) -> Path:
        """Stream a file into `folder` under a name that never overwrites; the partial file is removed on failure or cancel.
        `progress(done, total)` is called after each piece (total from the server's Content-Length, else `size`, else 0)."""
        target = unique_path(folder, name)
        tmp = target.with_name(target.name + ".part")
        try:
            with self._open("GET", f"/items/{urllib.parse.quote(item_id, safe='')}/content") as resp, tmp.open("wb") as out:
                total = _int(resp.headers.get("Content-Length")) or size
                done = 0
                while chunk := resp.read(CHUNK):
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    out.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
            tmp.replace(target)
        except OSError as exc:
            tmp.unlink(missing_ok=True)
            raise ApiError(0, str(exc)) from exc
        except (ApiError, Cancelled):
            tmp.unlink(missing_ok=True)
            raise
        return target

    def upload(self, path: Path, ttl_seconds: int | None = None, progress: Progress | None = None,
               cancel: threading.Event | None = None, sleep: Callable[[float], None] | None = None) -> Item:
        """Send a file in the server's chunks (resumable). A chunk that fails is retried from where the server stopped;
        cancelling deletes the partial upload on the server. Returns the new item."""
        size = path.stat().st_size
        if size == 0:
            raise ApiError(0, "the file is empty")
        wait = sleep or (cancel.wait if cancel is not None else time.sleep)
        body: dict = {"name": path.name, "size": size, "mime": mimetypes.guess_type(path.name)[0] or "application/octet-stream"}
        if ttl_seconds is not None:
            body["ttlSeconds"] = ttl_seconds
        info = self._json("POST", "/uploads", body)
        upload_id, chunk, offset = str(info["id"]), int(info["chunkSize"]), int(info.get("offset", 0))
        base = f"/uploads/{urllib.parse.quote(upload_id, safe='')}"
        try:
            with path.open("rb") as handle:
                failures = 0
                while True:
                    handle.seek(offset)
                    length = min(chunk, size - offset)
                    try:
                        answer = self._put_chunk(base, handle, offset, length, size, progress, cancel)
                    except ApiError as exc:
                        if exc.status in (400, 409) or exc.status == 0:
                            failures += 1
                            if failures >= UPLOAD_ATTEMPTS:
                                raise
                            wait(2 ** (failures - 1))
                            if cancel is not None and cancel.is_set():
                                raise Cancelled() from exc
                            offset = int(self._json("GET", base)["offset"])      # where the server really is
                            continue
                        raise
                    failures = 0
                    offset = int(answer["offset"])
                    if answer.get("item"):
                        return Item.parse(answer["item"])
        except (Cancelled, ApiError, OSError):
            try:
                self._json("DELETE", base)
            except ApiError as err:
                log.debug("upload: ignored %s", err)
            raise

    def _put_chunk(self, base: str, handle, offset: int, length: int, total: int, progress, cancel) -> dict:
        req = urllib.request.Request(f"{self.origin}/api/v1{base}", data=_ChunkBody(handle, length, offset, total, progress, cancel),
                                     method="PUT")
        req.add_header("User-Agent", USER_AGENT)
        req.add_header("Content-Type", "application/octet-stream")
        req.add_header("Content-Length", str(length))
        req.add_header("Upload-Offset", str(offset))
        try:
            with self._opener.open(req, timeout=TIMEOUT_S * 3) as resp:
                return json.loads(resp.read() or b"{}")
        except urllib.error.HTTPError as exc:
            message, code, retry = _problem(exc)
            raise ApiError(exc.code, message, code, retry) from exc
        except Cancelled:
            raise
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, Cancelled):
                raise exc.reason from None
            raise ApiError(0, str(exc.reason)) from exc
        except (TimeoutError, OSError) as exc:
            raise ApiError(0, str(exc)) from exc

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


def _int(value) -> int:
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0
