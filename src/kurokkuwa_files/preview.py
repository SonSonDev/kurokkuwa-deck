"""What the preview pane shows, computed off the UI thread. Pure: no Pygame (pictures come out as raw RGBA bytes).

`build_preview(path, limits)` makes the data for one item: a text excerpt, a picture thumbnail with its dimensions, the
names inside a folder, or the facts about a file we cannot show yet. `PreviewManager` runs it on one worker thread, keeps
the latest requests' results in a cache and always works on the newest request, so rolling through a list never queues work.
"""
from __future__ import annotations

import os
import stat
import threading
from collections import OrderedDict
from dataclasses import dataclass, field, replace
from pathlib import Path

from kurokkuwa_core.formatting import format_date, format_size
from kurokkuwa_core.i18n import N_, tr, tr_var, trn

from kurokkuwa_media import media_preview
from kurokkuwa_media.filekinds import kind_of
from kurokkuwa_core.sorting import natural_key
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

TEXT_KINDS = {"text", "markdown", "html"}
_KIND_NAMES = {"image": N_("Picture"), "video": N_("Video"), "audio": N_("Audio"), "pdf": N_("PDF document"), "comic": N_("Comic book"),
               "archive": N_("Archive"), "markdown": N_("Markdown text"), "html": N_("Web page"), "text": N_("Text"),
               "other": N_("File")}


@dataclass(frozen=True)
class PreviewLimits:
    images: bool = True
    max_image_bytes: int = 30 * 1024 * 1024
    thumb_px: int = 512
    max_media_bytes: int = 8 * 1024 ** 3  # beyond this, only the plain facts (reading a huge file's index can be slow)
    text_bytes: int = 24_000
    text_lines: int = 80
    folder_entries: int = 200
    shown: object = None        # (path, is_link) -> may appear (the vault); None: everything


@dataclass
class PreviewData:
    kind: str                                  # text, image, folder, info, error
    title: str = ""
    subtitle: str = ""
    info: list[tuple[str, str]] = field(default_factory=list)
    text: list[str] = field(default_factory=list)
    image: tuple[int, int, bytes] | None = None  # (width, height, RGBA bytes)
    note: str = ""


def _facts(path: Path, st: os.stat_result) -> list[tuple[str, str]]:
    return [(tr("Modified"), format_date(st.st_mtime)), (tr("Permissions"), f"{stat.filemode(st.st_mode)}")]


def build_preview(path: str | Path, limits: PreviewLimits = PreviewLimits()) -> PreviewData:
    path = Path(path)
    try:
        st = path.lstat()
    except FileNotFoundError:
        return PreviewData("error", path.name, note=tr("This item no longer exists"))
    except OSError as exc:
        return PreviewData("error", path.name, note=exc.strerror or str(exc))
    if stat.S_ISLNK(st.st_mode):
        try:
            target = os.readlink(path)
        except OSError:
            target = "?"
        return PreviewData("info", path.name, tr("Link"), [(tr("Points to"), target), *_facts(path, st)])
    if stat.S_ISDIR(st.st_mode):
        return _folder(path, st, limits)
    if not stat.S_ISREG(st.st_mode):
        return PreviewData("info", path.name, tr("Special file"), _facts(path, st))
    kind = kind_of(path.name)
    sub = f"{format_size(st.st_size)}  ·  {format_date(st.st_mtime)}"
    if kind == "image":
        return _image(path, st, sub, limits)
    if kind == "comic":
        return _comic(path, st, sub, limits)
    if kind in media_preview.PREVIEWS and media_preview.tools_for(kind):
        data = _media(path, st, sub, kind, limits)
        if data is not None:
            return data
    data = _text(path, st, sub, limits, force=kind in TEXT_KINDS)
    if data is not None:
        return data
    info = [(tr("Type"), tr_var(_KIND_NAMES.get(kind, _KIND_NAMES["other"]))), (tr("Size"), format_size(st.st_size)), *_facts(path, st)]
    return PreviewData("info", path.name, sub, info, note=tr("No preview for this type yet"))


def _media(path: Path, st: os.stat_result, sub: str, kind: str, limits: PreviewLimits) -> PreviewData | None:
    """A PDF, video or audio file: its facts and a picture (first page, a frame, the cover); None when the tools cannot read it."""
    if st.st_size > limits.max_media_bytes:
        return None
    made = media_preview.PREVIEWS[kind](path, limits.thumb_px, limits.images)
    if made is None:
        return None
    info = [(tr("Type"), tr_var(_KIND_NAMES[kind])), (tr("Size"), format_size(st.st_size)), *made.info, *_facts(path, st)[:1]]
    if made.image is not None:
        return PreviewData("image", path.name, sub, info, [], made.image)
    return PreviewData("info", path.name, sub, info)


def _text(path: Path, st: os.stat_result, sub: str, limits: PreviewLimits, force: bool) -> PreviewData | None:
    if st.st_size > 50 * 1024 * 1024 and not force:
        return None
    try:
        with open(path, "rb") as f:
            raw = f.read(limits.text_bytes + 1)
    except OSError as exc:
        return PreviewData("error", path.name, note=exc.strerror or str(exc))
    if b"\0" in raw[:4096]:
        return None                                    # binary
    truncated = len(raw) > limits.text_bytes or st.st_size > len(raw)
    text = raw[:limits.text_bytes].decode("utf-8", errors="replace")
    lines = [ln.replace("\t", "    ").rstrip("\r") for ln in text.split("\n")]
    if len(lines) > limits.text_lines:
        lines, truncated = lines[:limits.text_lines], True
    if not any(lines):
        return PreviewData("info", path.name, sub, [(tr("Size"), format_size(st.st_size)), *_facts(path, st)], note=tr("Empty file"))
    note = trn("Showing the first {n} line", "Showing the first {n} lines", len(lines)) if truncated else ""
    return PreviewData("text", path.name, sub, [], lines, None, note)


def _image(path: Path, st: os.stat_result, sub: str, limits: PreviewLimits) -> PreviewData:
    info = [(tr("Size"), format_size(st.st_size)), *_facts(path, st)]
    if not limits.images:
        return PreviewData("info", path.name, sub, info, note=tr("Picture previews are turned off"))
    if st.st_size > limits.max_image_bytes:
        return PreviewData("info", path.name, sub, info, note=tr("Too large to preview (see Settings → Browsing)"))
    try:
        from PIL import Image, ImageOps
        with Image.open(path) as im:
            width, height = im.size
            fmt = im.format or ""
            if fmt == "JPEG":
                im.draft("RGB", (limits.thumb_px * 2, limits.thumb_px * 2))   # decode a smaller version: much faster
            im = ImageOps.exif_transpose(im)
            im.thumbnail((limits.thumb_px, limits.thumb_px))
            rgba = im.convert("RGBA")
            data = (rgba.width, rgba.height, rgba.tobytes())
    except Exception as exc:  # noqa: BLE001 - an unreadable or unsupported picture (or a missing Pillow) is no error of ours: no thumbnail
        log.debug("_image: %s: %r", path, exc)
        return PreviewData("info", path.name, sub, info, note=tr("This picture cannot be previewed"))
    info.insert(0, (tr("Dimensions"), f"{width} × {height}"))
    if fmt:
        info.insert(1, (tr("Format"), fmt))
    return PreviewData("image", path.name, sub, info, [], data)


def _comic(path: Path, st: os.stat_result, sub: str, limits: PreviewLimits) -> PreviewData:
    """A comic book: its first page (the cover) and the facts of the book."""
    from PIL import Image

    from kurokkuwa_media.comics import CbzSource
    src = CbzSource(path)
    if not src.count:
        info = [(tr("Type"), tr_var(_KIND_NAMES["comic"])), (tr("Size"), format_size(st.st_size))]
        return PreviewData("info", path.name, sub, info, note=tr("This comic book cannot be opened"))
    info = [(tr("Pages"), str(src.count)), *((tr_var(k), v) for k, v in src.facts),   # the pane is small: what matters first
            (tr("Size"), format_size(st.st_size)), *_facts(path, st)[:1]]
    if not limits.images:
        return PreviewData("info", path.name, sub, info, note=tr("Picture previews are turned off"))
    page = src.load(0, limits.thumb_px)
    if page.error or not page.frames:
        return PreviewData("info", path.name, sub, info, note=tr("This comic book cannot be opened"))
    rgba = Image.frombytes("RGB", page.size, page.frames[0]).convert("RGBA")
    return PreviewData("image", path.name, sub, info, [], (rgba.width, rgba.height, rgba.tobytes()))


def _folder(path: Path, st: os.stat_result, limits: PreviewLimits) -> PreviewData:
    names, dirs, files, size, truncated = [], 0, 0, 0, False
    try:
        with os.scandir(path) as it:
            seen = (de for de in it if limits.shown is None or limits.shown(de.path, de.is_symlink()))
            for i, de in enumerate(seen):
                if i >= 2000:
                    truncated = True
                    break
                try:
                    is_dir = de.is_dir()
                    if not is_dir:
                        size += de.stat().st_size
                except OSError:
                    is_dir = False
                dirs += is_dir
                files += not is_dir
                names.append((is_dir, de.name))
    except PermissionError:
        return PreviewData("error", path.name, note=tr("Permission denied"))
    except OSError as exc:
        return PreviewData("error", path.name, note=exc.strerror or str(exc))
    names.sort(key=lambda t: (not t[0], natural_key(t[1])))
    shown = names[:limits.folder_entries]
    info = [(tr("Folders"), str(dirs)), (tr("Files"), str(files)), (tr("Size of the files"), format_size(size)), *_facts(path, st)[:1]]
    note = trn("Showing the first {n} item", "Showing the first {n} items", len(shown)) if truncated or len(names) > len(shown) else ""
    if not names:
        note = tr("This folder is empty")
    return PreviewData("folder", path.name, trn("{n} item", "{n} items", dirs + files) + ("+" if truncated else ""), info,
                       [n + ("/" if d else "") for d, n in shown], None, note)


class PreviewManager:
    """One worker thread; `request(path)` is cheap and always replaces the previous request; `get(path)` reads the cache."""
    shown = None                                # see `PreviewLimits.shown` (the application sets it)

    def __init__(self, limits=lambda: PreviewLimits(), cache_size: int = 48):
        self._limits = limits
        self._cache: OrderedDict[tuple, PreviewData] = OrderedDict()
        self._cache_size = cache_size
        self._lock = threading.Lock()
        self._want: Path | None = None
        self._wake = threading.Event()
        self._busy = False
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.builds = 0

    def _key(self, path: Path, limits: PreviewLimits) -> tuple | None:
        try:
            st = path.lstat()
        except OSError:
            return (str(path), 0, 0, limits)
        return (str(path), st.st_mtime_ns, st.st_size, limits)

    def limits(self) -> PreviewLimits:
        return replace(self._limits(), shown=self.shown)

    def get(self, path: str | Path) -> PreviewData | None:
        path = Path(path)
        key = self._key(path, self.limits())
        with self._lock:
            data = self._cache.get(key)
            if data is not None:
                self._cache.move_to_end(key)
            return data

    def request(self, path: str | Path) -> None:
        path = Path(path)
        if self.get(path) is not None:
            return
        with self._lock:
            self._want = path
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="preview")
            self._thread.start()
        self._wake.set()

    def clear(self) -> None:
        """Forget every preview (what may be shown has changed)."""
        with self._lock:
            self._cache.clear()
            self._want = None

    @property
    def pending(self) -> bool:
        with self._lock:
            return self._want is not None

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.wait()
            self._wake.clear()
            while not self._stop.is_set():
                with self._lock:
                    path, self._want = self._want, None
                    self._busy = path is not None
                if path is None:
                    break
                limits = self.limits()
                key = self._key(path, limits)
                try:
                    data = build_preview(path, limits)
                except Exception as exc:  # noqa: BLE001 - a bug must show as "no preview", never kill the thread
                    log.warning("preview of %s failed", path, exc_info=True)
                    data = PreviewData("error", path.name, note=f"{type(exc).__name__}: {exc}")
                with self._lock:
                    self._cache[key] = data
                    self._busy = False
                    self.builds += 1
                    while len(self._cache) > self._cache_size:
                        self._cache.popitem(last=False)

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=1.0)

    def wait_idle(self, timeout: float = 5.0) -> bool:
        """For tests: block until the worker has nothing left to do."""
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.pending and not self._busy and not self._wake.is_set():
                return True
            time.sleep(0.005)
        return False
