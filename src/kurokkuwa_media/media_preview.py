"""Facts and a picture for the preview pane of PDF, video and audio files, read with poppler and ffmpeg.

Pure: no Pygame (the picture comes out as raw RGBA bytes) and no dependency beyond the standard library and Pillow. The
programs are called through `run` so tests can replace them; a missing program or an unreadable file gives `None`, and the
preview falls back to the plain facts. Every call is short-lived (a timeout) and runs on the preview worker thread.
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from kurokkuwa_core.i18n import tr
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

TIMEOUT = 10  # seconds per program call: a damaged file must not hold the preview worker


@dataclass
class MediaPreview:
    info: list[tuple[str, str]] = field(default_factory=list)
    image: tuple[int, int, bytes] | None = None  # (width, height, RGBA bytes)


def _default_run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=TIMEOUT)


def format_duration(seconds: float) -> str:
    total = int(round(seconds))
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _picture(png: bytes, thumb_px: int) -> tuple[int, int, bytes] | None:
    if not png:
        return None
    try:
        from PIL import Image
        with Image.open(io.BytesIO(png)) as im:
            im.thumbnail((thumb_px, thumb_px))
            rgba = im.convert("RGBA")
            return rgba.width, rgba.height, rgba.tobytes()
    except Exception as exc:  # noqa: BLE001 - not a picture after all
        log.debug("_picture: %r", exc)
        return None


def _call(run: Callable, cmd: list[str]) -> subprocess.CompletedProcess | None:
    try:
        res = run(cmd)
    except (OSError, subprocess.SubprocessError):
        return None
    return res if res.returncode == 0 else None


# --- PDF ------------------------------------------------------------------------------------------------------------

def pdf_preview(path: Path, thumb_px: int, images: bool = True, run: Callable | None = None) -> MediaPreview | None:
    run = run or _default_run
    res = _call(run, ["pdfinfo", str(path)])
    if res is None:
        return None
    fields = {}
    for line in res.stdout.decode("utf-8", "replace").splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    info = []
    if fields.get("Title"):
        info.append((tr("Title"), fields["Title"]))
    if fields.get("Author"):
        info.append((tr("Author"), fields["Author"]))
    if fields.get("Pages"):
        info.append((tr("Pages"), fields["Pages"]))
    if fields.get("Page size"):
        info.append((tr("Page size"), fields["Page size"].split(" (")[0]))
    image = None
    if images:
        page = _call(run, ["pdftoppm", "-f", "1", "-l", "1", "-scale-to", str(thumb_px), "-png", str(path)])
        image = _picture(page.stdout, thumb_px) if page else None
    return MediaPreview(info, image)


# --- video and audio ------------------------------------------------------------------------------------------------

def _probe(path: Path, run: Callable) -> dict | None:
    res = _call(run, ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    if res is None:
        return None
    try:
        data = json.loads(res.stdout)
    except ValueError:
        return None
    return data if isinstance(data, dict) and data.get("streams") else None


def probe_streams(path: Path, run: Callable | None = None) -> dict | None:
    """ffprobe's streams and format as a dict, or None when the file cannot be read."""
    return _probe(path, run or _default_run)


def _number(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _tags(data: dict) -> dict[str, str]:
    """Tag names are lower-cased: containers disagree (TITLE, Title, title)."""
    tags = {}
    for source in (data.get("format", {}), *data["streams"]):
        for key, value in (source.get("tags") or {}).items():
            tags.setdefault(key.lower(), str(value))
    return tags


def _bitrate(data: dict) -> str:
    rate = _number(data.get("format", {}).get("bit_rate"))
    return f"{round(rate / 1000)} kb/s" if rate else ""


def video_preview(path: Path, thumb_px: int, images: bool = True, run: Callable | None = None) -> MediaPreview | None:
    run = run or _default_run
    data = _probe(path, run)
    video = next((s for s in (data or {}).get("streams", []) if s.get("codec_type") == "video"), None)
    if data is None or video is None:
        return None
    audio = next((s for s in data["streams"] if s.get("codec_type") == "audio"), None)
    duration = _number(data.get("format", {}).get("duration") or video.get("duration"))
    info = []
    if duration:
        info.append((tr("Duration"), format_duration(duration)))
    if video.get("width") and video.get("height"):
        info.append((tr("Dimensions"), f"{video['width']} × {video['height']}"))
    num, _, den = str(video.get("avg_frame_rate") or "0/1").partition("/")
    if _number(den or 1) and _number(num):
        info.append((tr("Frame rate"), f"{_number(num) / _number(den or 1):.3g} fps"))
    info.append((tr("Video codec"), str(video.get("codec_name", "?"))))
    info.append((tr("Audio codec"), str(audio.get("codec_name", "?")) if audio else tr("None")))
    if _bitrate(data):
        info.append((tr("Bitrate"), _bitrate(data)))
    image = None
    if images:
        at = min(duration * 0.1, 10.0)  # a little way in: the first frame is often black
        frame = _call(run, ["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{at:.2f}", "-i", str(path), "-frames:v", "1",
                            "-vf", f"scale='min({thumb_px},iw)':-2", "-f", "image2pipe", "-vcodec", "png", "-"])
        image = _picture(frame.stdout, thumb_px) if frame else None
    return MediaPreview(info, image)


def audio_preview(path: Path, thumb_px: int, images: bool = True, run: Callable | None = None) -> MediaPreview | None:
    run = run or _default_run
    data = _probe(path, run)
    audio = next((s for s in (data or {}).get("streams", []) if s.get("codec_type") == "audio"), None)
    if data is None or audio is None:
        return None
    tags = _tags(data)
    info = []
    for label, key in ((tr("Title"), "title"), (tr("Artist"), "artist"), (tr("Album"), "album")):
        if tags.get(key):
            info.append((label, tags[key]))
    duration = _number(data.get("format", {}).get("duration") or audio.get("duration"))
    if duration:
        info.append((tr("Duration"), format_duration(duration)))
    info.append((tr("Audio codec"), str(audio.get("codec_name", "?"))))
    if audio.get("sample_rate"):
        info.append((tr("Sample rate"), f"{_number(audio['sample_rate']) / 1000:g} kHz"))
    if _bitrate(data):
        info.append((tr("Bitrate"), _bitrate(data)))
    image = None
    if images and any(s.get("codec_type") == "video" for s in data["streams"]):  # an embedded cover is a video stream
        cover = _call(run, ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-an", "-frames:v", "1", "-f", "image2pipe",
                            "-vcodec", "png", "-"])
        image = _picture(cover.stdout, thumb_px) if cover else None
    return MediaPreview(info, image)


def tools_for(kind: str) -> bool:
    needed = {"pdf": ("pdfinfo",), "video": ("ffprobe", "ffmpeg"), "audio": ("ffprobe", "ffmpeg")}.get(kind, ())
    return bool(needed) and all(shutil.which(t) for t in needed)


PREVIEWS = {"pdf": pdf_preview, "video": video_preview, "audio": audio_preview}
