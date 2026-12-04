"""Headless screenshots of the app for every skin at several window sizes (SDL dummy driver).

Usage: python3 tools/shots.py OUTDIR [skin ...]     e.g.  python3 tools/shots.py /tmp/shots silkscreen swiss
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import pygame

from kurokkuwa_explorer.app import App
from kurokkuwa_ui.skin import skin_class, skin_keys

SIZES = {"uconsole": (1280, 720, 295), "portrait": (720, 1280, 295), "small": (800, 480, 160), "hdmi": (1920, 1080, 96)}
SCENES = {"1-list": [], "2-selected": ["space", "space", "shift+down", "shift+down"], "3-help": ["shift+/"],
          "4-actions": ["escape", "tab"], "5-look": ["escape", "ctrl+t"], "6-keymap": ["escape", "ctrl+k", "pagedown"],
          "7-grid": ["escape", "v"], "8-rename": ["escape", "escape", "f2"], "9-trash": ["escape", "escape", "delete"],
          "a-properties": ["escape", "escape", "alt+enter"], "b-new-folder": ["escape", "escape", "ctrl+shift+n"]}


def make_tree(root: Path) -> None:
    for d in ("Août 2026", "Camping", "Montagne", "very-long-folder-name-that-needs-to-be-shortened"):
        (root / d).mkdir()
    files = {"IMG_4201.jpg": 3_400_000, "IMG_4202.jpg": 2_900_000, "plan-trajet.pdf": 820_000, "video-lac.mp4": 214_000_000,
             "notes.md": 1200, "trace-gps.zip": 4_000_000,
             "a-very-long-file-name-with-many-words-in-it-so-it-must-be-cut.txt": 10, ".hidden-config": 5}
    for i, (n, size) in enumerate(files.items()):
        p = root / n
        p.write_bytes(b"0")
        os.truncate(p, size)
        os.utime(p, (1_780_000_000 + i * 86400 * 9,) * 2)


def main(outdir: str, only: list[str]) -> None:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "home" / "Images" / "Vacances-2026"
        root.mkdir(parents=True)
        make_tree(root)
        for key in only or skin_keys():
            for variant in skin_class(key).variants:
                for label, (w, h, ppi) in SIZES.items():
                    screen = pygame.display.set_mode((w, h))
                    cfg = Path(tmp) / f"cfg-{key}-{variant}-{label}"
                    app = App(screen, start_dir=str(root), cfg_dir=cfg, shared_dir=cfg / "shared", ppi=ppi)
                    app.appearance.skin, app.appearance.variant = key, variant
                    app._apply_appearance()
                    for scene, chords in SCENES.items():
                        for chord in chords:
                            app.on_chord(chord)
                        app.draw()
                        pygame.image.save(screen, str(out / f"{key}-{variant}-{label}-{scene}.png"))
                        app.layers.clear()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
