"""Reading text for the text viewer: loading a bounded excerpt, wrapping to a width, and a small Markdown renderer.

Pure functions; widths are measured through a callable the viewer supplies, so nothing here needs a window."""
from __future__ import annotations

import os
import re
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from zettai_core.log import get as get_logger
log = get_logger(__name__)

MAX_BYTES = 1024 * 1024


@dataclass(frozen=True)
class TextFile:
    lines: tuple[str, ...]
    truncated: bool = False       # only the first MAX_BYTES were read
    binary: bool = False
    error: str = ""
    encoding: str = "utf-8"
    newline: str = "\n"


def load_text(path: str | Path, limit: int = MAX_BYTES) -> TextFile:
    try:
        with open(path, "rb") as f:
            raw = f.read(limit + 1)
    except OSError as exc:
        return TextFile((), error=exc.strerror or str(exc))
    truncated = len(raw) > limit
    raw = raw[:limit]
    if b"\x00" in raw[:8192]:
        return TextFile((), binary=True)
    encoding = "utf-8"
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        if truncated and exc.start >= len(raw) - 4:            # the cut fell inside a character: not an error
            text = raw[:exc.start].decode("utf-8")
        else:
            text, encoding = raw.decode("latin-1"), "latin-1"
    return TextFile(tuple(text.replace("\r\n", "\n").replace("\r", "\n").split("\n")), truncated, encoding=encoding,
                    newline=newline_of(text))


def save_text(path: str | Path, text: str, *, encoding: str = "utf-8", newline: str = "\n") -> None:
    """Replace the file's content atomically: written beside it under a temporary name, then renamed over it. Keeps the
    permissions. Raises OSError (the original is then untouched) or UnicodeEncodeError if `encoding` cannot hold the text."""
    path = Path(path)
    data = text.replace("\n", newline).encode(encoding)
    fd, tmp = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".zettai-part", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        try:
            shutil.copymode(path, tmp)
        except OSError as exc:
            log.debug("save_text: ignored %s", exc)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError as exc:
            log.debug("save_text: ignored %s", exc)
        raise


def newline_of(lines_text: str) -> str:
    return "\r\n" if "\r\n" in lines_text else "\n"


def wrap_line(line: str, max_w: int, measure: Callable[[str], int]) -> list[str]:
    """Break `line` into pieces no wider than `max_w`, at spaces when possible, inside a long word otherwise."""
    if max_w <= 0 or measure(line) <= max_w:
        return [line]
    out, rest = [], line
    while rest and measure(rest) > max_w:
        lo, hi = 1, len(rest)                    # longest prefix that fits
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if measure(rest[:mid]) <= max_w:
                lo = mid
            else:
                hi = mid - 1
        cut = lo
        space = rest.rfind(" ", 0, cut + 1)
        at_space = space > cut // 3
        if at_space:
            cut = space + 1
        out.append(rest[:cut].rstrip(" ") if at_space else rest[:cut])
        rest = rest[cut:]
    if rest or not out:
        out.append(rest)
    return out


# --- Markdown ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class MdLine:
    kind: str          # h1 h2 h3 bullet number quote code rule text blank
    text: str
    indent: int = 0    # list nesting level
    marker: str = ""   # "•", "3."


_INLINE = [(re.compile(r"!\[([^\]]*)\]\([^)]*\)"), r"\1"), (re.compile(r"\[([^\]]+)\]\([^)]*\)"), r"\1"),
           (re.compile(r"(\*\*|__)(.+?)\1"), r"\2"), (re.compile(r"(?<![\w*])([*_])(?!\s)(.+?)(?<!\s)\1(?![\w*])"), r"\2"),
           (re.compile(r"`([^`]+)`"), r"\1"), (re.compile(r"~~(.+?)~~"), r"\1")]
_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_BULLET = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_NUMBER = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
_RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")


def strip_inline(text: str) -> str:
    for pattern, repl in _INLINE:
        text = pattern.sub(repl, text)
    return text


def render_markdown(lines: tuple[str, ...] | list[str]) -> list[MdLine]:
    out: list[MdLine] = []
    in_code = False
    for raw in lines:
        if raw.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            out.append(MdLine("code", raw))
            continue
        if not raw.strip():
            out.append(MdLine("blank", ""))
        elif m := _HEADING.match(raw):
            out.append(MdLine(f"h{min(3, len(m.group(1)))}", strip_inline(m.group(2))))
        elif _RULE.match(raw):
            out.append(MdLine("rule", ""))
        elif m := _BULLET.match(raw):
            out.append(MdLine("bullet", strip_inline(m.group(2)), len(m.group(1).replace("\t", "  ")) // 2, "•"))
        elif m := _NUMBER.match(raw):
            out.append(MdLine("number", strip_inline(m.group(3)), len(m.group(1).replace("\t", "  ")) // 2, m.group(2) + "."))
        elif raw.lstrip().startswith(">"):
            out.append(MdLine("quote", strip_inline(raw.lstrip()[1:].strip())))
        else:
            out.append(MdLine("text", strip_inline(raw.strip())))
    return out
