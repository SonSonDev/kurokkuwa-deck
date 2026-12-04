"""Making a changed copy of a video with ffmpeg: trim, sound, size, speed, GIF export. No window; the command is built from a
plain description (`VideoPlan`), run with progress and cancellation, written under a temporary name and renamed at the end.
The original is never touched. Standard library only (ffmpeg and ffprobe are programs)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .fileops import unique_name
from kurokkuwa_core.log import get as get_logger
log = get_logger(__name__)

SPEEDS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)
HEIGHTS = (0, 1080, 720, 480, 360)         # 0 = as it is
VOLUMES = (0, 50, 100, 150, 200)           # percent; 0 = muted
GIF_FPS = 12
GIF_WIDTH = 480


class VideoError(Exception):
    """`reason`: missing_tool, unreadable, failed (detail = the end of ffmpeg's message), cancelled."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason, self.detail = reason, detail


@dataclass(frozen=True)
class VideoInfo:
    duration: float
    width: int
    height: int
    has_audio: bool
    fps: float = 0.0


@dataclass
class VideoPlan:
    start: float = 0.0
    end: float | None = None       # None = to the end
    volume: int = 100              # 0 muted
    height: int = 0                # 0 = unchanged
    speed: float = 1.0
    gif: bool = False
    encoder: str = "software"      # "software" (libx264) or "hardware" (h264_v4l2m2m)
    precise_trim: bool = False     # False: a trim alone is a copy of the streams (instant, cuts at the nearest keyframe)

    def only_trims(self, info: VideoInfo) -> bool:
        return (not self.gif and self.volume == 100 and self.speed == 1.0 and (self.height in (0, info.height) or self.height > info.height))

    def effective_end(self, info: VideoInfo) -> float:
        return min(info.duration, self.end) if self.end is not None else info.duration

    def result_duration(self, info: VideoInfo) -> float:
        return max(0.0, self.effective_end(info) - self.start) / self.speed

    def changed(self, info: VideoInfo) -> bool:
        return (self.start > 0.05 or self.effective_end(info) < info.duration - 0.05 or self.volume != 100 or self.speed != 1.0
                or self.gif or (0 < self.height < info.height))


def tools_available() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def probe(path: str | Path, run: Callable | None = None) -> VideoInfo:
    run = run or (lambda cmd: subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=60))
    try:
        res = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)])
    except (OSError, subprocess.SubprocessError) as exc:
        raise VideoError("missing_tool", str(exc)) from exc
    if res.returncode != 0:
        raise VideoError("unreadable", res.stderr.decode("utf-8", "replace").strip()[-200:])
    try:
        data = json.loads(res.stdout)
        video = next(s for s in data["streams"] if s.get("codec_type") == "video")
        duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
        num, _, den = (video.get("avg_frame_rate") or "0/1").partition("/")
        fps = float(num) / float(den) if float(den or 1) else 0.0
        return VideoInfo(duration, int(video["width"]), int(video["height"]), any(s.get("codec_type") == "audio" for s in data["streams"]), fps)
    except (ValueError, KeyError, StopIteration, ZeroDivisionError) as exc:
        raise VideoError("unreadable", "no video stream") from exc


def output_name(source: Path, plan: VideoPlan, info: VideoInfo) -> Path:
    words = []
    if plan.start > 0.05 or plan.effective_end(info) < info.duration - 0.05:
        words.append("trimmed")
    if plan.volume == 0:
        words.append("muted")
    elif plan.volume != 100:
        words.append(f"vol{plan.volume}")
    if 0 < plan.height < info.height:
        words.append(f"{plan.height}p")
    if plan.speed != 1.0:
        words.append(f"{plan.speed:g}x")
    ext = ".gif" if plan.gif else ".mp4"
    return unique_name(source.parent, f"{source.stem}-{'-'.join(words[:4]) or 'copy'}{ext}")


def build_command(source: Path, dest: Path, plan: VideoPlan, info: VideoInfo) -> list[str]:
    """The ffmpeg command line. `dest` is the file ffmpeg writes (the caller renames it afterwards); the format is named explicitly."""
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error", "-progress", "pipe:1", "-nostats"]
    if plan.start > 0:
        cmd += ["-ss", f"{plan.start:.3f}"]
    cmd += ["-i", str(source)]
    length = plan.effective_end(info) - plan.start
    if plan.end is not None or plan.start > 0:
        cmd += ["-t", f"{max(0.1, length):.3f}"]
    if plan.gif:
        vf = []
        if plan.speed != 1.0:
            vf.append(f"setpts=PTS/{plan.speed:g}")
        vf += [f"fps={GIF_FPS}", f"scale='min({GIF_WIDTH},iw)':-1:flags=lanczos", "split[s0][s1]", "[s0]palettegen[p]", "[s1][p]paletteuse"]
        vf_text = ",".join(vf[:-3]) + ",split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse"
        return cmd + ["-an", "-vf", vf_text, "-loop", "0", "-f", "gif", str(dest)]
    if plan.only_trims(info) and not plan.precise_trim:
        return cmd + ["-c", "copy", "-avoid_negative_ts", "make_zero", "-f", "mp4", str(dest)]
    vf = []
    if 0 < plan.height < info.height:
        vf.append(f"scale=-2:{plan.height}")
    if plan.speed != 1.0:
        vf.append(f"setpts=PTS/{plan.speed:g}")
    if vf:
        cmd += ["-vf", ",".join(vf)]
    codec = ["-c:v", "h264_v4l2m2m", "-b:v", "4M"] if plan.encoder == "hardware" else ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23"]
    cmd += codec + ["-pix_fmt", "yuv420p"]
    if plan.volume == 0 or not info.has_audio:
        cmd += ["-an"]
    else:
        af = []
        if plan.speed != 1.0:
            af.append(f"atempo={plan.speed:g}")
        if plan.volume != 100:
            af.append(f"volume={plan.volume / 100:g}")
        if af:
            cmd += ["-af", ",".join(af)]
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    return cmd + ["-movflags", "+faststart", "-f", "mp4", str(dest)]


def make_copy(source: str | Path, plan: VideoPlan, *, info: VideoInfo | None = None, dest: Path | None = None,
              progress: Callable[[float], None] = lambda f: None, cancel: threading.Event | None = None) -> Path:
    """Run ffmpeg and return the finished file's path. Raises VideoError; a cancelled or failed run leaves nothing behind."""
    source = Path(source)
    info = info or probe(source)
    cancel = cancel or threading.Event()
    dest = dest or output_name(source, plan, info)
    part = dest.with_name("." + dest.name + ".kurokkuwa-part")
    cmd = build_command(source, part, plan, info)
    total = max(0.1, plan.result_duration(info))
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, text=True)
    except OSError as exc:
        raise VideoError("missing_tool", str(exc)) from exc
    err: list[str] = []
    threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True).start()
    try:
        for line in proc.stdout:
            if cancel.is_set():
                proc.kill()
                raise VideoError("cancelled")
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" or key == "out_time_ms":
                try:
                    progress(min(1.0, max(0.0, int(value) / 1_000_000 / total)))
                except ValueError as err:
                    log.debug("make_copy: ignored %s", err)
        proc.wait()
        if cancel.is_set():
            raise VideoError("cancelled")
        if proc.returncode != 0 or not part.exists():
            raise VideoError("failed", ("".join(err)).strip().splitlines()[-1] if "".join(err).strip() else "ffmpeg failed")
        os.replace(part, dest)
        progress(1.0)
        return dest
    except BaseException:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        try:
            os.unlink(part)
        except OSError as err:
            log.debug("make_copy: ignored %s", err)
        raise


def grab_frame(path: str | Path, at: float, width: int = 640, run: Callable | None = None) -> tuple[tuple[int, int], bytes] | None:
    """One picture of the video at `at` seconds as ((w, h), RGB bytes), or None if it cannot be had."""
    run = run or (lambda cmd: subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=30))
    try:
        res = run(["ffmpeg", "-hide_banner", "-nostdin", "-loglevel", "error", "-ss", f"{max(0.0, at):.3f}", "-i", str(path), "-frames:v", "1",
                   "-vf", f"scale='min({width},iw)':-2", "-f", "image2pipe", "-vcodec", "png", "-"])
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0 or not res.stdout:
        return None
    import io
    from PIL import Image
    try:
        with Image.open(io.BytesIO(res.stdout)) as im:
            im = im.convert("RGB")
            return im.size, im.tobytes()
    except (OSError, ValueError):
        return None


def format_time(seconds: float) -> str:
    s = max(0, round(seconds))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"
