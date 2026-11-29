"""Comic books (CBZ, and CBR/CB7 through the `7z` program): the pages of the archive as a `PageSource`, and the place where
each book was left. Nothing is extracted to disk: a page is read into memory, decoded, and forgotten.

Safety: a page larger than `MAX_PAGE_BYTES` (declared or, for a lying header, actually read) is refused, so a booby-trapped
archive cannot fill the memory; names inside the archive are only labels, never paths."""
from __future__ import annotations

import html
import io
import re
import subprocess
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from zettai_core.i18n import N_
from zettai_core.jsonstore import read_json, write_json
from zettai_core.paths import shared_config_dir

from .listing import natural_key
from zettai_media.viewing import Loaded, PageSource, load_picture

COMIC_EXTENSIONS = (".cbz", ".cbr", ".cb7")
PAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff")
MAX_PAGE_BYTES = 80 * 1024 * 1024
MAX_PAGES = 5000
PROGRESS_KEEP = 400            # books remembered
FLUSH_SECONDS = 10.0           # at most one write of the progress file per this time while reading
_INFO_TAGS = (N_("Series"), N_("Number"), N_("Title"), N_("Writer"), N_("Year"))   # also the names of the XML elements
_Run = Callable[..., "subprocess.CompletedProcess"]


def is_comic(name: str) -> bool:
    return name.lower().endswith(COMIC_EXTENSIONS)


def page_names(names) -> list[str]:
    """The pages among an archive's member names, in reading order (digits compared as numbers); hidden files and the
    `__MACOSX` folders of macOS are not pages."""
    keep = []
    for n in names:
        p = PurePosixPath(n.replace("\\", "/"))
        if n.endswith("/") or p.name.startswith(".") or "__MACOSX" in p.parts or not p.name.lower().endswith(PAGE_EXTENSIONS):
            continue
        keep.append(n)
    return sorted(keep, key=lambda n: natural_key(n.replace("\\", "/")))


def comic_info(xml: str) -> tuple[tuple[str, str], ...]:
    """Facts from a `ComicInfo.xml` (read with plain patterns: no XML entity expansion on untrusted data)."""
    out = []
    for tag in _INFO_TAGS:
        m = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", xml, re.S)
        if m and m.group(1):
            out.append((tag, html.unescape(m.group(1))[:200]))
    return tuple(out)


class CbzSource(PageSource):
    """The pages of a comic archive. Zip archives (CBZ) are read in Python; RAR and 7z ones (CBR, CB7) through `7z`."""
    default_mode = "width"
    pages_of_one_file = True
    comic = True

    def __init__(self, path: Path, run: _Run | None = None):
        self.path = Path(path)
        self._run = run or (lambda cmd: subprocess.run(cmd, capture_output=True, timeout=60))
        self._lock = threading.Lock()
        self._zip = False
        self.error = ""
        self.facts: tuple[tuple[str, str], ...] = ()
        try:
            st = self.path.stat()
            self._stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            self._stamp = (0, 0)
        self.pages = self._list()[:MAX_PAGES]
        self.count = len(self.pages)

    # --- reading the archive
    def _list(self) -> list[str]:
        try:
            if zipfile.is_zipfile(self.path):
                self._zip = True
                with zipfile.ZipFile(self.path) as z:
                    infos = z.infolist()
                    if any(i.flag_bits & 0x1 for i in infos):
                        self.error = "encrypted"
                        return []
                    names = [i.filename for i in infos]
                    pages = page_names(names)
                    self.facts = self._facts_zip(z, names)
                    return pages
            return self._list_7z()
        except (OSError, zipfile.BadZipFile, subprocess.SubprocessError, ValueError) as exc:
            self.error = str(exc) or type(exc).__name__
            return []

    def _facts_zip(self, z: zipfile.ZipFile, names: list[str]) -> tuple[tuple[str, str], ...]:
        info = next((n for n in names if PurePosixPath(n).name.lower() == "comicinfo.xml"), None)
        if info is None or z.getinfo(info).file_size > 256 * 1024:
            return ()
        return comic_info(z.read(info).decode("utf-8", "replace"))

    def _list_7z(self) -> list[str]:
        out = self._run(["7z", "l", "-slt", "-spd", str(self.path)]).stdout.decode("utf-8", "replace")
        names, current = [], {}
        for line in [*out.splitlines(), ""]:
            if line.startswith("Path = ") or not line.strip():
                if current.get("Path") and current.get("Folder", "-") != "+":
                    names.append(current["Path"])
                current = {"Path": line[7:]} if line.startswith("Path = ") else {}
            elif " = " in line:
                key, _, value = line.partition(" = ")
                current[key] = value
        if not names:
            self.error = "unreadable"
        return page_names(names)

    def _read(self, member: str) -> bytes:
        if self._zip:
            with zipfile.ZipFile(self.path) as z:
                if z.getinfo(member).file_size > MAX_PAGE_BYTES:
                    raise ValueError("page too large")
                with z.open(member) as f:
                    data = f.read(MAX_PAGE_BYTES + 1)
        else:
            data = self._run(["7z", "e", "-so", "-spd", str(self.path), member]).stdout
        if len(data) > MAX_PAGE_BYTES:
            raise ValueError("page too large")
        return data

    # --- PageSource
    def name(self, i: int) -> str:
        return self.path.stem

    def key(self, i: int):
        return (str(self.path), *self._stamp, i)

    def load(self, i: int, max_side: int) -> Loaded:
        try:
            with self._lock:
                data = self._read(self.pages[i])
            page = load_picture(io.BytesIO(data), max_side)
        except (OSError, KeyError, IndexError, ValueError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
            return Loaded((1, 1), (), error=str(exc) or type(exc).__name__)
        if page.error:
            return page
        info = ((N_("Page"), f"{i + 1} / {self.count}"), *self.facts, *page.info)
        return Loaded(page.size, page.frames, page.durations, info)


class SpreadSource(PageSource):
    """The same book two pages at a time: each "page" of this source is a spread. Spreads are paired by position, never by
    looking at the pictures: with `cover_alone` the first page is alone and the pairs are (2,3), (4,5)…; otherwise (1,2), (3,4)…
    Right-to-left books put the first page of a pair on the right."""
    default_mode = "fit"
    comic = True

    def __init__(self, book: CbzSource, cover_alone: bool = True, rtl: bool = False):
        self.book, self.cover_alone, self.rtl = book, cover_alone, rtl
        pages = list(range(book.count))
        head = [(0,)] if cover_alone and pages else []
        rest = pages[1:] if head else pages
        self.spreads = head + [tuple(rest[i:i + 2]) for i in range(0, len(rest), 2)]
        self.count = len(self.spreads)

    def pages_of(self, i: int) -> tuple[int, ...]:
        return self.spreads[i]

    def index_of_page(self, page: int) -> int:
        return next((i for i, sp in enumerate(self.spreads) if page in sp), 0)

    def name(self, i: int) -> str:
        return self.book.name(0)

    def key(self, i: int):
        return (*self.book.key(0)[:-1], "spread", self.cover_alone, self.rtl, i)

    def load(self, i: int, max_side: int) -> Loaded:
        from PIL import Image
        pages = [self.book.load(n, max_side) for n in self.spreads[i]]
        bad = next((pg for pg in pages if pg.error or not pg.frames), None)
        if bad is not None:
            return bad
        label = "–".join(str(n + 1) for n in self.spreads[i])
        if len(pages) == 1:
            return Loaded(pages[0].size, pages[0].frames[:1], (), ((N_("Page"), f"{label} / {self.book.count}"), *pages[0].info[1:]))
        imgs = [Image.frombytes("RGB", pg.size, pg.frames[0]) for pg in pages]
        height = max(im.height for im in imgs)
        imgs = [im if im.height == height else im.resize((max(1, round(im.width * height / im.height)), height)) for im in imgs]
        if self.rtl:
            imgs.reverse()                                  # first page on the right
        canvas = Image.new("RGB", (sum(im.width for im in imgs), height))
        x = 0
        for im in imgs:
            canvas.paste(im, (x, 0))
            x += im.width
        if max(canvas.size) > max_side:
            canvas.thumbnail((max_side, max_side))
        return Loaded(canvas.size, (canvas.tobytes(),), (), ((N_("Page"), f"{label} / {self.book.count}"), *self.book.facts))


class ReadingProgress:
    """Where each book was left: {path: {"page", "count", "at"}} in one small JSON file; unreadable or odd content is ignored."""

    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time):
        self.path = path or shared_config_dir() / "reading-progress.json"
        self._clock = clock
        self._data: dict = {}
        self._dirty, self._last_flush = False, 0.0
        try:
            raw = read_json(self.path)
            if isinstance(raw, dict):
                self._data = {k: v for k, v in raw.items() if isinstance(v, dict) and isinstance(v.get("page"), int)}
        except (OSError, ValueError):
            pass

    def page_for(self, book: str, count: int) -> int:
        """Where to open: the saved page, or the first one for a new book, a finished one or a book that changed."""
        e = self._data.get(book)
        if not e or e.get("count") != count or not 0 <= e["page"] < count - 1:
            return 0
        return e["page"]

    def record(self, book: str, page: int, count: int) -> None:
        self._data[book] = {"page": page, "count": count, "at": self._clock()}
        self._dirty = True
        if self._clock() - self._last_flush >= FLUSH_SECONDS:
            self.flush()

    def flush(self) -> None:
        if not self._dirty:
            return
        if len(self._data) > PROGRESS_KEEP:
            newest = sorted(self._data.items(), key=lambda kv: kv[1].get("at", 0), reverse=True)[:PROGRESS_KEEP]
            self._data = dict(newest)
        try:
            write_json(self.path, self._data)
            self._dirty, self._last_flush = False, self._clock()
        except OSError:
            pass                                        # reading goes on; the place is simply not remembered this time
