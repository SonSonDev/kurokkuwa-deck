"""Headless screenshots of the app at several window sizes (SDL dummy driver). Usage: python3 tools/shots.py OUTDIR"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import pygame

from zettai_explorer.app import App

SIZES = {"uconsole": (1280, 720, 295), "portrait": (720, 1280, 295), "small": (800, 480, 160), "hdmi": (1920, 1080, 96)}


def make_tree(root: Path) -> None:
    for d in ("Documents", "Music", "Pictures", "Videos", "Downloads", "very-long-folder-name-that-needs-to-be-shortened"):
        (root / d).mkdir()
    files = {"holiday-2026-08-12-beach.jpg": 3_400_000, "notes.md": 1200, "report-final-v2.pdf": 820_000,
             "backup.tar.gz": 250_000_000, "movie.mkv": 1_900_000_000, "song.flac": 31_000_000, "script.py": 900,
             "archive.zip": 4_000_000, "a-very-long-file-name-with-many-words-in-it-so-it-must-be-cut.txt": 10,
             ".hidden-config": 5, "data.csv": 56_000}
    for i, (n, size) in enumerate(files.items()):
        p = root / n
        p.write_bytes(b"0")
        os.truncate(p, size)
        os.utime(p, (1_780_000_000 + i * 86400 * 9, 1_780_000_000 + i * 86400 * 9))


def shoot(app: App, out: Path, name: str, keys=()) -> None:
    for chord in keys:
        app.on_chord(chord)
    app.draw()
    pygame.image.save(app.screen, str(out / f"{name}.png"))


def main(outdir: str) -> None:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "home"
        root.mkdir()
        make_tree(root)
        for label, (w, h, ppi) in SIZES.items():
            screen = pygame.display.set_mode((w, h))
            cfg = Path(tmp) / f"cfg-{label}"
            app = App(screen, start_dir=str(root), cfg_dir=cfg, ppi=ppi)
            shoot(app, out, f"{label}-1-list")
            shoot(app, out, f"{label}-2-selected", ["space", "space", "shift+down", "shift+down"])
            shoot(app, out, f"{label}-3-help", ["shift+/"])
            shoot(app, out, f"{label}-4-menu", ["shift+/", "tab"])
            shoot(app, out, f"{label}-5-keymap", ["escape", "ctrl+k", "pagedown"])
            shoot(app, out, f"{label}-6-grid", ["escape", "v", "ctrl+t"])
            if label == "uconsole":
                shoot(app, out, "uconsole-7-capture", ["ctrl+k", "a", "pagedown"])


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "shots")
