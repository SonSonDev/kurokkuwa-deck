"""Headless screenshots of the Silent Fill client for every skin and size (SDL dummy driver, fake server data).

Usage: python3 tools/shots_silentfill.py OUTDIR [skin ...]
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
import pygame

from test_silentfill_app import FakeClient, item
from kurokkuwa_silentfill.app import App
from kurokkuwa_silentfill.connection import Connection
from kurokkuwa_ui.skin import skin_class, skin_keys

SIZES = {"uconsole": (1280, 720, 295), "portrait": (720, 1280, 295), "small": (800, 480, 160), "hdmi": (1920, 1080, 96)}
SCENES = {"1-list": [], "2-file": ["down", "down"], "3-help": ["shift+/"], "4-actions": ["escape", "tab"],
          "5-search": ["escape", "escape", "ctrl+f"], "6-delete": ["escape", "escape", "delete"]}


def main(outdir: str, only: list[str]) -> None:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    FakeClient.items = [
        item(1, "text", title="Shopping list", body="milk\neggs\ncoffee", pinned=True, tags=("home",)),
        item(2, "link", title="How a skin works", body="https://example.org/skins", site="example.org"),
        item(3, "file", title="IMG_4201.jpg", size=3_400_000, mime="image/jpeg", preview="image"),
        item(4, "file", title="plan-trajet.pdf", size=820_000, mime="application/pdf", preview="pdf"),
        item(5, "text", title="A much longer note whose title has to be cut by the skin because it never fits", body="x"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        for key in only or skin_keys():
            for variant in skin_class(key).variants:
                for label, (w, h, ppi) in SIZES.items():
                    screen = pygame.display.set_mode((w, h))
                    cfg = Path(tmp) / f"cfg-{key}-{variant}-{label}"
                    Connection("https://drive.example.org", "good").save(cfg / "connection.json")
                    app = App(screen, cfg_dir=cfg, shared_dir=cfg / "shared", ppi=ppi, client_factory=FakeClient)
                    app.appearance.skin, app.appearance.variant = key, variant
                    app._apply_appearance()
                    app.start()
                    for _ in range(30):
                        app.tick()
                    for scene, chords in SCENES.items():
                        for chord in chords:
                            app.on_chord(chord)
                        app.draw()
                        pygame.image.save(screen, str(out / f"{key}-{variant}-{label}-{scene}.png"))
                        app.layers.clear()
                    app.worker.stop()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
