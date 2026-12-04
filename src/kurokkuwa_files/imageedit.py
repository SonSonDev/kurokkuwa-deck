"""Editing a picture without touching the file: a list of operations applied to the original, with undo and redo, and a save
that always makes a copy. Pillow only; no window. Operations use fractions of the picture (0..1), so the same list gives the
same result on a small working copy (for the live view) and on the full-size picture (for the saved file).

Operations: rotate (quarter turns), flip, crop (box), resize (scale), adjust (brightness / contrast / colour), filter, hide (box)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from .fileops import unique_name
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

Box = tuple[float, float, float, float]     # left, top, right, bottom as fractions of the current picture

FILTERS = ("mono", "sepia", "blur", "sharpen", "invert")
HIDE_MODES = ("pixelate", "black", "blur")
ASPECTS = {"free": None, "square": 1.0, "3:2": 3 / 2, "4:3": 4 / 3, "16:9": 16 / 9, "2:3": 2 / 3, "3:4": 3 / 4, "9:16": 9 / 16}
MAX_SIDE = 12000


@dataclass(frozen=True)
class Op:
    kind: str                  # rotate flip crop resize adjust filter hide
    value: object = None       # rotate: quarter turns · flip: "h"/"v" · crop/hide: Box · resize: scale · filter: name
    amount: tuple = ()         # adjust: (brightness, contrast, colour) steps, each -100..100
    mode: str = ""             # hide: pixelate/black/blur


def apply_op(im: Image.Image, op: Op) -> Image.Image:
    w, h = im.size
    if op.kind == "rotate":
        return im.rotate(-90 * (op.value % 4), expand=True) if op.value % 4 else im
    if op.kind == "flip":
        return ImageOps.mirror(im) if op.value == "h" else ImageOps.flip(im)
    if op.kind == "crop":
        box = _px(op.value, w, h)
        return im.crop(box) if box[2] - box[0] >= 1 and box[3] - box[1] >= 1 else im
    if op.kind == "resize":
        scale = float(op.value)
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        return im.resize(size, Image.LANCZOS) if size != (w, h) else im
    if op.kind == "adjust":
        b, c, s = (list(op.amount) + [0, 0, 0])[:3]
        if b:
            im = ImageEnhance.Brightness(im).enhance(1 + b / 100)
        if c:
            im = ImageEnhance.Contrast(im).enhance(1 + c / 100)
        if s:
            im = ImageEnhance.Color(im).enhance(1 + s / 100)
        return im
    if op.kind == "filter":
        return _filter(im, str(op.value))
    if op.kind == "hide":
        return _hide(im, op.value, op.mode)
    raise ValueError(f"unknown operation {op.kind!r}")


def _px(box: Box, w: int, h: int) -> tuple[int, int, int, int]:
    l, t, r, b = box
    return (max(0, round(l * w)), max(0, round(t * h)), min(w, round(r * w)), min(h, round(b * h)))


def _filter(im: Image.Image, name: str) -> Image.Image:
    if name == "mono":
        return ImageOps.grayscale(im).convert("RGB")
    if name == "sepia":
        g = ImageOps.grayscale(im)
        return ImageOps.colorize(g, "#2b1a0a", "#f3e2c0", mid="#9c7a52").convert("RGB")
    if name == "blur":
        return im.filter(ImageFilter.GaussianBlur(max(1, max(im.size) / 300)))
    if name == "sharpen":
        return im.filter(ImageFilter.UnsharpMask(radius=max(1, max(im.size) / 400), percent=140, threshold=2))
    if name == "invert":
        return ImageOps.invert(im)
    raise ValueError(f"unknown filter {name!r}")


def _hide(im: Image.Image, box: Box, mode: str) -> Image.Image:
    l, t, r, b = _px(box, *im.size)
    if r - l < 1 or b - t < 1:
        return im
    region = im.crop((l, t, r, b))
    if mode == "black":
        region = Image.new("RGB", region.size, (0, 0, 0))
    elif mode == "blur":
        region = region.filter(ImageFilter.GaussianBlur(max(4, max(region.size) / 6)))
    else:                                                              # pixelate: big blocks, nothing recoverable
        block = max(8, max(region.size) // 10)
        small = region.resize((max(1, region.width // block), max(1, region.height // block)), Image.BILINEAR)
        region = small.resize(region.size, Image.NEAREST)
    out = im.copy()
    out.paste(region, (l, t))
    return out


def render(original: Image.Image, ops: list[Op]) -> Image.Image:
    im = original.convert("RGB")
    for op in ops:
        im = apply_op(im, op)
    return im


def window(aspect: float | None, size: float, cx: float, cy: float, picture: tuple[int, int]) -> Box:
    """A box as fractions of the picture: `size` (0.05..1) is its share of the largest box of that aspect that fits, (cx, cy) its
    centre. The box is kept inside the picture. `aspect` None = the picture's own proportions."""
    pw, ph = picture
    a = aspect if aspect else pw / ph
    if pw / ph >= a:                         # the picture is wider than the box shape: height-limited
        bh, bw = 1.0, a * ph / pw
    else:
        bw, bh = 1.0, pw / (a * ph)
    bw, bh = bw * size, bh * size
    cx = min(max(cx, bw / 2), 1 - bw / 2)
    cy = min(max(cy, bh / 2), 1 - bh / 2)
    return (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)


class EditSession:
    """The operations so far, a pointer for undo/redo, and the rendering of the result."""

    def __init__(self, original: Image.Image, working_side: int = 1280):
        self.original = ImageOps.exif_transpose(original).convert("RGB")
        self.ops: list[Op] = []
        self._pos = 0                       # ops[:_pos] are applied; the rest can be redone
        self.strip_location = False
        self._work = self.original.copy()
        self._work.thumbnail((working_side, working_side))

    # --- operations
    def add(self, op: Op, merge: bool = False) -> None:
        """Add an operation (dropping what could be redone). `merge`: replace the last one if it has the same kind, so a burst of
        small adjustments undoes in one step."""
        del self.ops[self._pos:]
        if merge and self.ops and self.ops[-1].kind == op.kind:
            self.ops[-1] = op
        else:
            self.ops.append(op)
        self._pos = len(self.ops)

    @property
    def applied(self) -> list[Op]:
        return self.ops[:self._pos]

    @property
    def can_undo(self) -> bool:
        return self._pos > 0

    @property
    def can_redo(self) -> bool:
        return self._pos < len(self.ops)

    def undo(self) -> bool:
        if self._pos == 0:
            return False
        self._pos -= 1
        return True

    def redo(self) -> bool:
        if self._pos >= len(self.ops):
            return False
        self._pos += 1
        return True

    @property
    def changed(self) -> bool:
        return bool(self.applied) or self.strip_location

    def adjustment(self) -> tuple[int, int, int]:
        """The brightness, contrast and colour currently set (the last adjust operation)."""
        for op in reversed(self.applied):
            if op.kind == "adjust":
                return tuple((list(op.amount) + [0, 0, 0])[:3])
        return (0, 0, 0)

    def adjust(self, index: int, delta: int) -> None:
        cur = list(self.adjustment())
        cur[index] = min(100, max(-100, cur[index] + delta))
        self.add(Op("adjust", amount=tuple(cur)), merge=True)

    def current_filter(self) -> str:
        for op in reversed(self.applied):
            if op.kind == "filter":
                return str(op.value)
        return ""

    # --- results
    def preview(self) -> Image.Image:
        return render(self._work, self.applied)

    def size_now(self) -> tuple[int, int]:
        """The size the saved picture will have."""
        w, h = self.original.size
        for op in self.applied:
            if op.kind == "rotate" and op.value % 2:
                w, h = h, w
            elif op.kind == "crop":
                l, t, r, b = _px(op.value, w, h)
                w, h = max(1, r - l), max(1, b - t)
            elif op.kind == "resize":
                w, h = max(1, round(w * float(op.value))), max(1, round(h * float(op.value)))
        return w, h

    def descriptive_suffix(self) -> str:
        words = []
        names = {"rotate": "rotated", "flip": "flipped", "crop": "cropped", "resize": "resized", "adjust": "adjusted", "filter": None, "hide": "hidden"}
        for op in self.applied:
            word = str(op.value) if op.kind == "filter" else names[op.kind]
            if word and word not in words:
                words.append(word)
        if self.strip_location:
            words.append("no-location")
        return "-".join(words[:4]) or "edited"


def too_big(session: EditSession) -> bool:
    w, h = session.size_now()
    return max(w, h) > MAX_SIDE


# --- saving ------------------------------------------------------------------------------------------------------------------

def output_path(source: Path, session: EditSession) -> Path:
    """A free name next to the source: `photo-cropped-mono.jpg` (never the source's own name, never over a file)."""
    ext = source.suffix.lower() if source.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else ".png"
    return unique_name(source.parent, f"{source.stem}-{session.descriptive_suffix()}{ext}")


def strip_gps(exif: Image.Exif) -> Image.Exif:
    """The EXIF block without the location and without the orientation (the pixels are already turned)."""
    exif = Image.Exif() if exif is None else exif
    for tag in (0x8825, 0x0112):                         # GPS info, orientation
        if tag in exif:
            del exif[tag]
    return exif


def save_copy(source: Path, session: EditSession, dest: Path | None = None) -> Path:
    """Render at full size and write the copy atomically; the original is not touched. Returns the new path.
    EXIF is kept (camera, date) unless "remove the location" is on, in which case the GPS part goes; orientation is always reset."""
    dest = dest or output_path(source, session)
    with Image.open(source) as im:
        exif = im.getexif()
    out = render(session.original, session.applied)
    exif = strip_gps(exif) if session.strip_location else _without_orientation(exif)
    tmp = dest.with_name("." + dest.name + ".kurokkuwa-part")
    params: dict = {}
    fmt = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}[dest.suffix.lower()]
    if fmt == "JPEG":
        params = {"quality": 92, "optimize": True}
    if fmt in ("JPEG", "WEBP", "PNG") and len(exif):
        params["exif"] = exif
    try:
        out.save(tmp, fmt, **params)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError as exc:
            log.debug("save_copy: ignored %s", exc)
        raise
    return dest


def _without_orientation(exif: Image.Exif) -> Image.Exif:
    if 0x0112 in exif:
        del exif[0x0112]
    return exif
