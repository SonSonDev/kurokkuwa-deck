import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from kurokkuwa_silentfill.client import ApiError, Cancelled, SilentFillClient, normalise_origin, safe_filename, unique_path

ITEM = {"id": "a1", "kind": "text", "title": "hello", "body": "hello world", "mime": None, "size": None, "number": 1,
        "preview": None, "thumbnail": False, "tags": ["work"], "card": None, "pinned": True,
        "createdAt": "2026-11-28T10:00:00.000Z", "expiresAt": None}
FILE = {**ITEM, "id": "f1", "kind": "file", "title": "../../evil.txt", "body": None, "mime": "text/plain", "size": 5}


class Handler(BaseHTTPRequestHandler):
    log: list = []
    uploads: dict = {}         # id -> {"size", "data"}
    fail_next_put = 0          # answer the next N chunk uploads with 400 "incomplete_chunk" (a dropped connection)
    chunk_size = 4

    def log_message(self, *args):
        pass

    def _send(self, status, body=b"", ctype="application/json", cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)

    def _blocked(self):
        return (self.headers.get("User-Agent") or "").startswith("Python-urllib")

    def _authed(self):
        return "sf_session=good" in (self.headers.get("Cookie") or "")

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        Handler.log.append((self.command, self.path, body))
        if self.path == "/api/v1/auth/login":
            if body.get("passphrase") == "right":
                self._send(200, b'{"authenticated":true}', cookie="sf_session=good; Path=/; HttpOnly")
            else:
                self._send(401, json.dumps({"error": {"code": "bad_login", "message": "Wrong passphrase.", "retryAfterSeconds": 3}}).encode())
        elif not self._authed():
            self._send(401, b'{"error":{"code":"unauthorized","message":"Sign in."}}')
        elif self.path == "/api/v1/uploads":
            Handler.uploads["u1"] = {"size": body["size"], "data": b"", "meta": body}
            self._send(201, json.dumps({"id": "u1", "offset": 0, "size": body["size"], "chunkSize": Handler.chunk_size}).encode())
        elif self.path == "/api/v1/items":
            self._send(201, json.dumps({"item": ITEM}).encode())
        else:
            self._send(404, b'{"error":{"code":"not_found","message":"Nope."}}')

    def do_GET(self):
        Handler.log.append((self.command, self.path, None))
        if self._blocked():
            return self._send(403, b"error code: 1010\n", "text/plain")
        if self.path == "/api/v1/auth/session":
            self._send(200, json.dumps({"authenticated": self._authed()}).encode())
        elif not self._authed():
            self._send(401, b'{"error":{"code":"unauthorized","message":"Sign in."}}')
        elif self.path.startswith("/api/v1/items/f1/content"):
            self._send(200, b"hello", "application/octet-stream")
        elif self.path.startswith("/api/v1/items/f1/preview"):
            self._send(200, json.dumps({"text": "café\nline 2", "truncated": False}).encode())
        elif self.path == "/api/v1/settings":
            self._send(200, b'{"defaultTtlSeconds":86400}')
        elif self.path == "/api/v1/uploads/u1":
            up = Handler.uploads["u1"]
            self._send(200, json.dumps({"id": "u1", "offset": len(up["data"]), "size": up["size"], "chunkSize": Handler.chunk_size}).encode())
        elif self.path.startswith("/api/v1/items"):
            self._send(200, json.dumps({"items": [ITEM, FILE]}).encode())
        elif self.path == "/api/v1/tags":
            self._send(200, b'{"tags":[{"tag":"work","count":2}]}')
        else:
            self._send(404, b"{}")

    def do_PUT(self):
        length = int(self.headers.get("Content-Length") or 0)
        data = self.rfile.read(length)
        Handler.log.append((self.command, self.path, {"offset": self.headers.get("Upload-Offset"), "length": length}))
        up = Handler.uploads.get("u1")
        if not self._authed() or up is None:
            return self._send(401 if not self._authed() else 404, b"{}")
        if Handler.fail_next_put:
            Handler.fail_next_put -= 1
            up["data"] += data[: len(data) // 2]          # the server kept part of the chunk, then the connection broke
            return self._send(400, b'{"error":{"code":"incomplete_chunk","message":"Cut short."}}')
        if int(self.headers.get("Upload-Offset")) != len(up["data"]):
            return self._send(409, b'{"error":{"code":"offset_mismatch","message":"Elsewhere."}}')
        up["data"] += data
        done = len(up["data"]) >= up["size"]
        self._send(200, json.dumps({"offset": len(up["data"]), "item": {**FILE, "title": up["meta"]["name"]} if done else None}).encode())

    def do_DELETE(self):
        Handler.log.append((self.command, self.path, None))
        self._send(204 if self._authed() else 401)


class ClientTests(unittest.TestCase):
    def setUp(self):
        Handler.log, Handler.uploads, Handler.fail_next_put, Handler.chunk_size = [], {}, 0, 4
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        self.origin = f"http://127.0.0.1:{self.server.server_port}"

    def test_login_keeps_the_session_and_lists_items(self):
        client = SilentFillClient(self.origin)
        with self.assertRaises(ApiError) as ctx:
            client.list_items()
        self.assertTrue(ctx.exception.unauthorized)
        client.login("right")
        self.assertEqual(client.session, "good")
        items = client.list_items(query="a b", tag="work")
        self.assertEqual([i.id for i in items], ["a1", "f1"])
        self.assertTrue(items[0].pinned)
        self.assertEqual(items[0].tags, ("work",))
        self.assertIn("/api/v1/items?q=a+b&tag=work", [path for _, path, _ in Handler.log])

    def test_requests_do_not_use_the_default_python_identity(self):
        """Cloudflare answers 403 (error 1010) to Python-urllib; the stub does the same."""
        self.assertFalse(SilentFillClient(self.origin).is_authenticated())

    def test_wrong_passphrase_reports_the_delay(self):
        with self.assertRaises(ApiError) as ctx:
            SilentFillClient(self.origin).login("nope")
        self.assertEqual((ctx.exception.status, ctx.exception.retry_after), (401, 3))

    def test_a_saved_session_is_reused(self):
        client = SilentFillClient(self.origin, session="good")
        self.assertTrue(client.is_authenticated())
        self.assertEqual(client.tags(), [{"tag": "work", "count": 2}])

    def test_create_and_delete(self):
        client = SilentFillClient(self.origin, session="good")
        self.assertEqual(client.create("hello world").id, "a1")
        client.delete("a1")
        self.assertIn(("POST", "/api/v1/items", {"content": "hello world"}), Handler.log)
        self.assertIn(("DELETE", "/api/v1/items/a1", None), Handler.log)

    def test_download_never_leaves_the_folder_and_never_overwrites(self):
        client = SilentFillClient(self.origin, session="good")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "dl"
            folder.mkdir()
            first = client.download("f1", folder, "../../evil.txt")
            second = client.download("f1", folder, "../../evil.txt")
            self.assertEqual(first.parent, folder)
            self.assertEqual(first.read_bytes(), b"hello")
            self.assertNotEqual(first, second)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), sorted([first.name, second.name]))

    def test_download_reports_progress_and_can_be_cancelled(self):
        client = SilentFillClient(self.origin, session="good")
        seen = []
        with tempfile.TemporaryDirectory() as tmp:
            client.download("f1", Path(tmp), "a.txt", lambda done, total: seen.append((done, total)))
            self.assertEqual(seen[-1], (5, 5))                   # the server's Content-Length is the total
            stop = threading.Event()
            stop.set()
            with self.assertRaises(Cancelled):
                client.download("f1", Path(tmp), "b.txt", cancel=stop)
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["a.txt"])   # no partial file left

    def test_text_preview_and_unreachable_server(self):
        self.assertEqual(SilentFillClient(self.origin, session="good").text_preview("f1"), "café\nline 2")
        with self.assertRaises(ApiError) as ctx:
            SilentFillClient("http://127.0.0.1:9").list_items()
        self.assertEqual(ctx.exception.status, 0)


class UploadTests(unittest.TestCase):
    def setUp(self):
        ClientTests.setUp(self)   # same stub server
        self.client = SilentFillClient(self.origin, session="good")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "photo.jpg"
        self.file.write_bytes(b"0123456789")                    # 10 bytes: chunks of 4, 4 and 2

    def test_sends_full_chunks_then_the_rest_and_reports_progress(self):
        seen = []
        item = self.client.upload(self.file, 86400, lambda sent, total: seen.append((sent, total)))
        self.assertEqual(Handler.uploads["u1"]["data"], b"0123456789")
        self.assertEqual(item.title, "photo.jpg")
        puts = [body for method, _, body in Handler.log if method == "PUT"]
        self.assertEqual([(p["offset"], p["length"]) for p in puts], [("0", 4), ("4", 4), ("8", 2)])
        self.assertEqual(Handler.uploads["u1"]["meta"], {"name": "photo.jpg", "size": 10, "mime": "image/jpeg", "ttlSeconds": 86400})
        self.assertEqual(seen[-1], (10, 10))
        self.assertEqual([a for a, _ in seen], sorted(a for a, _ in seen), "progress never goes back")

    def test_a_broken_chunk_is_resent_from_where_the_server_is(self):
        Handler.fail_next_put = 1
        item = self.client.upload(self.file, sleep=lambda s: None)
        self.assertEqual(Handler.uploads["u1"]["data"], b"0123456789")
        self.assertEqual(item.id, "f1")

    def test_gives_up_after_repeated_failures_and_deletes_the_partial_upload(self):
        Handler.fail_next_put = 99
        with self.assertRaises(ApiError):
            self.client.upload(self.file, sleep=lambda s: None)
        self.assertIn(("DELETE", "/api/v1/uploads/u1", None), Handler.log)

    def test_cancel_stops_and_deletes_what_the_server_has(self):
        import threading
        from kurokkuwa_silentfill.client import Cancelled
        stop = threading.Event()
        stop.set()
        with self.assertRaises(Cancelled):
            self.client.upload(self.file, cancel=stop)
        self.assertIn(("DELETE", "/api/v1/uploads/u1", None), Handler.log)

    def test_an_empty_file_is_refused_before_anything_is_sent(self):
        empty = self.file.with_name("empty.txt")
        empty.write_bytes(b"")
        with self.assertRaises(ApiError):
            self.client.upload(empty)
        self.assertEqual(Handler.log, [])

    def test_default_lifetime(self):
        self.assertEqual(self.client.default_ttl(), 86400)


class HelpersTests(unittest.TestCase):
    def test_origin_keeps_only_scheme_and_host(self):
        self.assertEqual(normalise_origin("drive.example.com/secret-path/#/x"), "https://drive.example.com")
        self.assertEqual(normalise_origin(" http://localhost:8787/dev/ "), "http://localhost:8787")
        for bad in ("", "ftp://x.org", "https://"):
            with self.assertRaises(ValueError):
                normalise_origin(bad)

    def test_safe_filename(self):
        self.assertEqual(safe_filename("../a/b.txt"), "_a_b.txt")
        self.assertEqual(safe_filename("..."), "file")
        self.assertEqual(safe_filename(""), "file")

    def test_unique_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "a.txt").write_text("x")
            (folder / "a (2).txt").write_text("x")
            self.assertEqual(unique_path(folder, "a.txt").name, "a (3).txt")


if __name__ == "__main__":
    unittest.main()
