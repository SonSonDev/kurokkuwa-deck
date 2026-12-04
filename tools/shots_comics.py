"""Headless screenshots of the Comics app for every skin and size (SDL dummy driver, a made-up library of coloured covers).

Usage: python3 tools/shots_comics.py OUTDIR [skin ...]
Look at the images (shelf, sheet, tag checklist, Tags view, Collections, carrying a comic, Actions menu, help): add a contract test for what went wrong.
"""
import os
import sys
import tempfile
import time
import zipfile
from io import BytesIO
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import pygame
from PIL import Image, ImageDraw

from kurokkuwa_comics.app import App
from kurokkuwa_media.progress import close_stores
from kurokkuwa_ui.skin import skin_class, skin_keys

SIZES = {"uconsole": (1280, 720, 295), "portrait": (720, 1280, 295), "small": (800, 480, 160), "hdmi": (1920, 1080, 96)}
TITLES = ["Blue Period 01", "Blue Period 02", "Blue Period 03", "Dungeon Meshi 05", "Vinland Saga 06", "Vinland Saga 07", "Monster 09",
          "Monster 10", "Akira 11", "Akira 12", "Planetes 13", "Berserk 14", "Berserk 15", "Pluto 16", "A title that is much too long for a cover caption"]


def cover(i: int) -> bytes:
    im = Image.new("RGB", (600, 900), ((i * 37) % 200 + 40, (i * 71) % 200 + 30, (i * 113) % 200 + 40))
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 560, 860), outline=(255, 255, 255), width=8)
    d.text((270, 430), f"#{i}", fill=(255, 255, 255))
    buf = BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def library(root: Path) -> Path:
    folder = root / "home" / "Comics"
    folder.mkdir(parents=True)
    for i, title in enumerate(TITLES, 1):
        with zipfile.ZipFile(folder / f"{title}.cbz", "w") as z:
            for page in range(1, 9):
                z.writestr(f"p{page}.png", cover(i))
    return folder


def prepare(app: App) -> None:
    """Tags, a favourite, two collections and some reading, so every screen has something to show."""
    e = app.state.entries
    cat = app.catalogue
    cat.tag([e[0].path, e[1].path, e[2].path], ["serie:blue-period", "genre:seinen"])
    cat.tag([e[4].path, e[5].path], ["serie:vinland", "artist:yukimura", "language:french"])
    cat.tag([e[3].path], ["sci-fi", "parody:granblue"])
    cat.toggle_favourite([e[0].path, e[8].path])
    app.store.put(e[3].path, 2, 8)
    app.store.put(e[9].path, 3, 8)
    app.store.put(e[1].path, 7, 8, finished=True)
    a, b = cat.create_collection("To read"), cat.create_collection("Summer 2026")
    cat.add_to_collection(a, [e[9].path, e[2].path, e[5].path, e[11].path, e[6].path])
    cat.add_to_collection(b, [e[1].path])
    app.refresh()


def scenes(app: App):
    """(name, what to set up) — each scene starts from where the previous one left the app."""
    s = app.state
    yield "0-menu", lambda: app.focus_menu()                           # the menu holds the focus; the grid beside it previews « Continue reading »
    yield "1-shelf", lambda: (s.show_view("library"), app.refresh(), s.__setattr__("zone", "grid"), s.__setattr__("cursor", 3),
                              s.selected.update({s.entries[5].path, s.entries[6].path}))
    yield "2-sheet", lambda: (s.selected.clear(), s.__setattr__("zone", "grid"), app.on_chord("enter"))
    yield "3-tag-list", lambda: (app.layers.clear(), s.selected.update({s.entries[0].path, s.entries[1].path}), app.on_chord("t"))
    yield "4-tags-view", lambda: (app.layers.clear(), s.selected.clear(), s.show_view("tags"), app.refresh())
    yield "5-tags-namespace", lambda: (s.browser.__setattr__("cursor", 1), app.on_chord("enter"))
    yield "6-collections", lambda: (s.show_view("collections"), app.refresh())
    yield "7-collection", lambda: (app.on_chord("enter"), s.__setattr__("grab", s.entries[1].path))
    yield "8-menu", lambda: (setattr(s, "grab", None), app.on_chord("tab"))
    yield "9-help", lambda: (app.layers.clear(), app.on_chord("f1"))


def main(outdir: str, only: list[str]) -> None:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for key in only or skin_keys():
            for variant in skin_class(key).variants:
                for label, (w, h, ppi) in SIZES.items():
                    root = Path(tmp) / f"{key}-{variant}-{label}"
                    library(root)
                    screen = pygame.display.set_mode((w, h))
                    app = App(screen, cfg_dir=root / "cfg", shared_dir=root / "shared", data_dir=root / "data", cache_dir=root / "cache",
                              home=root / "home", ppi=ppi, use_default_keys=True)
                    app.appearance.skin, app.appearance.variant = key, variant
                    app._apply_appearance()
                    end = time.time() + 20
                    while time.time() < end and app.jobs.busy:
                        app.tick()
                        time.sleep(0.02)
                    prepare(app)
                    for name, setup in scenes(app):
                        setup()
                        for _ in range(25):                       # let the covers arrive
                            app.draw()
                            if app.layers and hasattr(app.layers.top, "_worker"):
                                app.layers.top._worker.poll()
                            time.sleep(0.01)
                        pygame.image.save(screen, str(out / f"{key}-{variant}-{label}-{name}.png"))
                    app.shutdown()
                    close_stores()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
