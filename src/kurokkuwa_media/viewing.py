"""What a picture viewer needs, without any window: zoom and pan geometry, and sources of pages (a folder's pictures, the
pages of a PDF) with a background loader. Pillow and the standard library only; the viewer layer turns the bytes into Surfaces.

Geometry: the picture is rotated first, then scaled by `scale`; (ox, oy) is where its centre sits relative to the centre of the
viewport, in screen pixels. Panning is limited so the picture never leaves the screen."""
from __future__ import annotations

import io
import subprocess
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

from kurokkuwa_core.i18n import N_

from .filekinds import kind_of
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

MIN_SCALE, MAX_SCALE = 0.05, 16.0
MODES = ("fit", "width", "actual", "custom")


@dataclass
class ViewState:
    mode: str = "fit"
    scale: float = 1.0          # used when mode == "custom"
    ox: float = 0.0
    oy: float = 0.0
    rotation: int = 0           # degrees clockwise: 0, 90, 180, 270

    def dims(self, iw: int, ih: int) -> tuple[int, int]:
        return (ih, iw) if self.rotation % 180 else (iw, ih)

    def effective(self, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> float:
        w, h = self.dims(iw, ih)
        if self.mode == "fit":
            s = min(vw / w, vh / h)
            return s if enlarge else min(s, 1.0)
        if self.mode == "width":
            return vw / w
        if self.mode == "actual":
            return 1.0
        return self.scale

    def scaled(self, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> tuple[int, int]:
        w, h = self.dims(iw, ih)
        s = self.effective(iw, ih, vw, vh, enlarge)
        return max(1, round(w * s)), max(1, round(h * s))

    def limits(self, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> tuple[float, float]:
        sw, sh = self.scaled(iw, ih, vw, vh, enlarge)
        return max(0.0, (sw - vw) / 2), max(0.0, (sh - vh) / 2)

    def clamp(self, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> None:
        lx, ly = self.limits(iw, ih, vw, vh, enlarge)
        self.ox = min(max(self.ox, -lx), lx)
        self.oy = min(max(self.oy, -ly), ly)
        if self.mode == "width":                         # a page fitted to the width starts at its top
            pass

    def zoomed(self, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> bool:
        lx, ly = self.limits(iw, ih, vw, vh, enlarge)
        return lx > 0.5 or ly > 0.5

    def zoom_by(self, factor: float, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> None:
        current = self.effective(iw, ih, vw, vh, enlarge)
        new = min(max(current * factor, MIN_SCALE), MAX_SCALE)
        ratio = new / current
        self.mode, self.scale = "custom", new
        self.ox, self.oy = self.ox * ratio, self.oy * ratio
        self.clamp(iw, ih, vw, vh, enlarge)

    def set_mode(self, mode: str) -> None:
        self.mode, self.ox, self.oy = mode, 0.0, 0.0

    def pan(self, dx: float, dy: float, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> bool:
        """Move the picture by (dx, dy) pixels; True if it actually moved."""
        before = (self.ox, self.oy)
        self.ox -= dx
        self.oy -= dy
        self.clamp(iw, ih, vw, vh, enlarge)
        return (self.ox, self.oy) != before

    def at_edge(self, axis: str, direction: int, iw: int, ih: int, vw: int, vh: int, enlarge: bool = True) -> bool:
        """True if the picture cannot be moved further in that direction (direction +1 = to see more of the right/bottom)."""
        lx, ly = self.limits(iw, ih, vw, vh, enlarge)
        if axis == "x":
            return (-self.ox if direction > 0 else self.ox) >= lx - 0.5
        return (-self.oy if direction > 0 else self.oy) >= ly - 0.5

    def rotate(self, quarter_turns: int = 1) -> None:
        self.rotation = (self.rotation + 90 * quarter_turns) % 360
        self.ox = self.oy = 0.0


# --- pages -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Loaded:
    size: tuple[int, int]
    frames: tuple[bytes, ...]                 # RGB bytes; several for an animation
    durations: tuple[float, ...] = ()         # seconds per frame (animations)
    info: tuple[tuple[str, str], ...] = ()    # facts for the details panel
    error: str = ""


class PageSource:
    """A numbered set of pages. Subclasses implement `load`."""
    count = 0
    default_mode = "fit"
    pages_of_one_file = False
    comic = False               # a comic book: the reading-direction setting applies

    def name(self, i: int) -> str: ...
    def load(self, i: int, max_side: int) -> Loaded: ...
    def key(self, i: int):
        return (id(self), i)


class FolderSource(PageSource):
    def __init__(self, paths: list[Path]):
        self.paths = paths
        self.count = len(paths)

    def name(self, i: int) -> str:
        return self.paths[i].name

    def key(self, i: int):
        p = self.paths[i]
        try:
            st = p.stat()
            return (str(p), st.st_mtime_ns, st.st_size)
        except OSError:
            return (str(p), 0, 0)

    def load(self, i: int, max_side: int) -> Loaded:
        return load_picture(self.paths[i], max_side)


def pictures_of(folder_entries, current_path: str) -> tuple[list[Path], int]:
    """The pictures among a folder's entries, in the list's order, and the index of `current_path` among them."""
    paths = [Path(e.path) for e in folder_entries if not e.is_dir and kind_of(e.name) == "image"]
    names = [str(p) for p in paths]
    return paths, names.index(current_path) if current_path in names else 0


def load_picture(path: "Path | io.BytesIO", max_side: int = 4096, max_frames: int = 80) -> Loaded:
    try:
        with Image.open(path) as im:
            fmt = (im.format or "").upper()
            size = im.size
            info = [(N_("Dimensions"), f"{size[0]} × {size[1]}"), (N_("Format"), fmt)]
            animated = getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1
            if not animated and fmt == "JPEG":
                im.draft("RGB", (max_side, max_side))
            frames, durations = [], []
            count = min(getattr(im, "n_frames", 1), max_frames) if animated else 1
            for n in range(count):
                if animated:
                    im.seek(n)
                    durations.append(max(0.02, (im.info.get("duration") or 100) / 1000))
                frame = ImageOps.exif_transpose(im.convert("RGBA")).convert("RGB") if not animated else im.convert("RGB")
                if max(frame.size) > max_side:
                    frame.thumbnail((max_side, max_side))
                frames.append(frame.tobytes())
                out_size = frame.size
            if animated:
                info.append((N_("Frames"), str(count)))
            return Loaded(out_size, tuple(frames), tuple(durations), tuple(info))
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        return Loaded((1, 1), (), error=str(exc) or type(exc).__name__)


class PdfSource(PageSource):
    """The pages of a PDF, rendered one at a time by `pdftoppm` (poppler)."""
    default_mode = "width"
    pages_of_one_file = True

    def __init__(self, path: Path, dpi: int = 130, run: Callable[..., "subprocess.CompletedProcess"] | None = None):
        self.path, self.dpi = path, dpi
        self._run = run or (lambda cmd: subprocess.run(cmd, capture_output=True, timeout=60))
        self.count = self._page_count()

    def _page_count(self) -> int:
        try:
            out = self._run(["pdfinfo", str(self.path)]).stdout.decode("utf-8", "replace")
        except (OSError, subprocess.SubprocessError):
            return 0
        for line in out.splitlines():
            if line.startswith("Pages:"):
                try:
                    return int(line.split(":", 1)[1])
                except ValueError:
                    return 0
        return 0

    def name(self, i: int) -> str:
        return f"{self.path.name} — {i + 1}/{self.count}"

    def key(self, i: int):
        return (str(self.path), i, self.dpi)

    def load(self, i: int, max_side: int) -> Loaded:
        try:
            res = self._run(["pdftoppm", "-f", str(i + 1), "-l", str(i + 1), "-r", str(self.dpi), "-png", str(self.path)])
            if res.returncode != 0 or not res.stdout:
                return Loaded((1, 1), (), error=(res.stderr or b"").decode("utf-8", "replace").strip() or "pdftoppm failed")
            with Image.open(io.BytesIO(res.stdout)) as im:
                im = im.convert("RGB")
                if max(im.size) > max_side:
                    im.thumbnail((max_side, max_side))
                return Loaded(im.size, (im.tobytes(),), info=((N_("Page"), f"{i + 1} / {self.count}"), (N_("Dimensions"), f"{im.size[0]} × {im.size[1]}")))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            return Loaded((1, 1), (), error=str(exc) or type(exc).__name__)


# --- loader -------------------------------------------------------------------------------------------------------

class PageLoader:
    """Workers that decode the wanted page first, then its neighbours; results are kept in a small LRU cache.

    One worker suits pages read from a file; a source that waits on a network (EH) asks for two or more, so pages come in
    parallel. A page being loaded is never started twice."""

    def __init__(self, source: PageSource, max_side: int = 4096, capacity: int = 5, workers: int = 1):
        self.source, self.max_side, self.capacity = source, max_side, max(1, capacity)
        self._cache: OrderedDict = OrderedDict()
        self._wanted: list[int] = []
        self._inflight: set = set()                  # keys being loaded right now
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = False
        self.builds = 0
        self._threads = [threading.Thread(target=self._work, daemon=True, name=f"pages-{n}") for n in range(max(1, workers))]
        self._thread = self._threads[0]
        for t in self._threads:
            t.start()

    def want(self, order: list[int]) -> None:
        """The pages to have, most wanted first; the cache keeps as many as its capacity."""
        with self._lock:
            self._wanted = [i for i in order if 0 <= i < self.source.count]
        self._wake.set()

    def get(self, i: int) -> Loaded | None:
        with self._lock:
            k = self.source.key(i)
            if k in self._cache:
                self._cache.move_to_end(k)
                return self._cache[k]
        return None

    def busy(self) -> bool:
        with self._lock:
            return any(self.source.key(i) not in self._cache for i in self._wanted[: self.capacity])

    def forget(self, i: int) -> None:
        """Drop the loaded page (a failed one, to try again): it is loaded again if it is still wanted."""
        with self._lock:
            self._cache.pop(self.source.key(i), None)
        self._wake.set()

    def _claim(self):
        """The most wanted page nobody has or is loading, marked as being loaded; None when there is nothing to do."""
        with self._lock:
            for i in self._wanted[: self.capacity]:
                k = self.source.key(i)
                if k not in self._cache and k not in self._inflight:
                    self._inflight.add(k)
                    return i, k
        return None

    def _work(self) -> None:
        while not self._stop:
            claimed = self._claim()
            if claimed is None:
                self._wake.wait(0.5)
                self._wake.clear()
                continue
            i, k = claimed
            self._wake.set()                              # another worker may take the next page while this one loads
            try:
                result = self.source.load(i, self.max_side)
            except Exception as exc:                  # noqa: BLE001 - a source that raises must not end the worker
                log.debug("load of page %s failed: %r", i, exc)
                result = Loaded((1, 1), (), error=str(exc) or type(exc).__name__)
            self.builds += 1
            with self._lock:
                self._inflight.discard(k)
                self._cache[k] = result
                keep = {self.source.key(j) for j in self._wanted[: self.capacity]}
                while len(self._cache) > self.capacity:
                    victim = next((k for k in self._cache if k not in keep), next(iter(self._cache)))
                    del self._cache[victim]

    def wait_idle(self, timeout: float = 5.0) -> bool:
        import time
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if not self.busy():
                return True
            time.sleep(0.005)
        return False

    def stop(self, wait: bool = True) -> None:
        """`wait=False` leaves a load in progress to end on its own (a source waiting on a network must not hold the screen)."""
        self._stop = True
        self._wake.set()
        if wait:
            for t in self._threads:
                t.join(2)
