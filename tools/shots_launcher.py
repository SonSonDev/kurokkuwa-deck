"""Headless screenshots of the launcher for every skin at several window sizes (fake apps, no compositor).

Usage: python3 tools/shots_launcher.py OUTDIR [skin ...]
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
import pygame

from test_launcher_logic import FakeProc, FakeWindows
from kurokkuwa_launcher.app import LauncherApp
from kurokkuwa_launcher.paths import Paths
from kurokkuwa_ui.skin import skin_class, skin_keys

SIZES = {"uconsole": (1280, 720, 295), "portrait": (720, 1280, 295), "small": (800, 480, 160), "hdmi": (1920, 1080, 96)}
NAMES = ["Files", "Notes", "Obsidian", "Browser", "Terminal", "Genji", "Music", "Images", "Settings", "Calculator",
         "Video player", "Text editor", "Archive manager", "Disk usage monitor", "PulseAudio Volume Control"]
SCENES = {"1-home": [], "2-running": ["enter", "right", "enter"], "3-settings": ["tab"], "4-recents": ["escape", "r"],
          "5-pad": ["escape", "escape", "g"], "6-help": ["escape", "shift+/"], "7-moving": ["escape", "m"]}


def main(outdir: str, only: list[str]) -> None:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "apps").mkdir()
        for n in NAMES:
            (root / "apps" / f"{n}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={n}\nExec=sh\n")
        (root / "apps" / "Hidden one.desktop").write_text("[Desktop Entry]\nType=Application\nName=Hidden one\nExec=sh\n")
        (root / "launcher.conf").write_text("hide = Hidden one\n")
        for key in only or skin_keys():
            for variant in skin_class(key).variants:
                for label, (w, h, ppi) in SIZES.items():
                    screen = pygame.display.set_mode((w, h))
                    case = root / f"{key}-{variant}-{label}"
                    paths = Paths(conf=root / "launcher.conf", state=case / "state.json", pad=case / "pad.json",
                                  pad_state=case / "kurokkuwa-pad", vt=1, legacy_pid=case / "legacy-pid", pad_map=case / "map", pad_mode=case / "mode", registry=case / "reg", mainpid=case / "pid",
                                  keymap=case / "keymap.json", shared=case / "shared", app_dirs=(str(root / "apps"),))
                    case.mkdir()
                    win = FakeWindows()
                    app = LauncherApp(screen, paths, windows=win, popen=FakeProc, ppi=ppi)
                    app._set_look(key, variant)
                    for scene, chords in SCENES.items():
                        for chord in chords:
                            app.on_chord(chord)
                            if scene == "2-running":
                                win.wins.append((f"app{len(win.wins)}", f"win {len(win.wins)}"))
                                app.running.refresh()
                        app.draw()
                        pygame.image.save(screen, str(out / f"{key}-{variant}-{label}-{scene}.png"))
                        app.layers.clear()
                        app.home.stop_moving()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
