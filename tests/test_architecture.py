"""The dependency rules of the packages, enforced: core ← ui ← media ← apps. Pure logic never imports Pygame."""
import ast
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
# package -> top-level modules it may import (besides the standard library)
ALLOWED = {
    "kurokkuwa_core": {"kurokkuwa_core"},
    "kurokkuwa_ui": {"kurokkuwa_core", "kurokkuwa_ui", "pygame", "evdev", "PIL"},
    "kurokkuwa_media": {"kurokkuwa_core", "kurokkuwa_ui", "kurokkuwa_media", "pygame", "PIL"},
    "kurokkuwa_files": {"kurokkuwa_core", "kurokkuwa_ui", "kurokkuwa_media", "kurokkuwa_files", "pygame", "PIL"},
    "kurokkuwa_launcher": {"kurokkuwa_core", "kurokkuwa_ui", "kurokkuwa_launcher", "pygame"},
    "kurokkuwa_comics": {"kurokkuwa_core", "kurokkuwa_ui", "kurokkuwa_media", "kurokkuwa_comics", "pygame", "PIL"},
    "kurokkuwa_silentfill": {"kurokkuwa_core", "kurokkuwa_ui", "kurokkuwa_silentfill", "pygame"},
}
# modules of the app that must stay free of Pygame (pure logic: unit-tested without a display)
PURE_APP_MODULES = {"browser.py", "listing.py", "picking.py", "settings.py", "actions.py", "fileops.py", "trash.py", "jobs.py", "preview.py", "availability.py"}
PURE_LAUNCHER_MODULES = {"desktop.py", "state.py", "home.py", "pad.py", "pad_editor.py", "pad_migrate.py", "programs.py", "running.py", "windows.py",
                         "actions.py", "paths.py"}
PURE_SILENTFILL_MODULES = {"client.py", "connection.py", "state.py", "rows.py", "system.py", "actions.py", "localfiles.py", "transfer.py", "menu.py"}
PURE_MEDIA_MODULES = {"filekinds.py", "file_icons.py", "viewer_menu.py", "viewing.py", "thumbs.py", "comics.py", "comic_strip.py", "gallery.py",
                      "media_preview.py", "player_engine.py", "playback_progress.py", "index.py", "library.py", "progress.py", "scanner.py", "enrich.py", "pick.py", "folders.py"}   # grows as the pure media modules move into kurokkuwa_media
PURE_UI_MODULES = {"metrics.py", "views.py", "turn.py"}  # no Pygame either, apps' pure logic imports them


def imports_of(path: Path) -> set[str]:
    out = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.add(node.module.split(".")[0])
    return out


def relative_escapes(path: Path, package: str) -> list[str]:
    """Relative imports that climb out of the package (they would hide a dependency)."""
    bad = []
    depth = len(path.relative_to(SRC / package).parts)  # 1 for a module at the package root
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.level > depth:
            bad.append(f"{path.name}: {'.' * node.level}{node.module or ''}")
    return bad


class ArchitectureTests(unittest.TestCase):
    def test_dependency_direction(self):
        stdlib = set(__import__("sys").stdlib_module_names) | {"__future__"}
        for package, allowed in ALLOWED.items():
            for path in (SRC / package).rglob("*.py"):
                bad = {m for m in imports_of(path) if m not in stdlib and m not in allowed}
                self.assertEqual(bad, set(), f"{path.relative_to(SRC)} imports {bad}")
                self.assertEqual(relative_escapes(path, package), [])

    def test_core_never_imports_pygame(self):
        for path in (SRC / "kurokkuwa_core").rglob("*.py"):
            self.assertNotIn("pygame", imports_of(path), str(path))

    def test_pure_modules_never_import_pygame(self):
        for name in PURE_APP_MODULES:
            self.assertNotIn("pygame", imports_of(SRC / "kurokkuwa_files" / name), name)
        for name in PURE_LAUNCHER_MODULES:
            self.assertNotIn("pygame", imports_of(SRC / "kurokkuwa_launcher" / name), name)
        for name in PURE_SILENTFILL_MODULES:
            self.assertNotIn("pygame", imports_of(SRC / "kurokkuwa_silentfill" / name), name)
        for name in PURE_MEDIA_MODULES:
            self.assertNotIn("pygame", imports_of(SRC / "kurokkuwa_media" / name), name)
        for name in PURE_UI_MODULES:
            self.assertNotIn("pygame", imports_of(SRC / "kurokkuwa_ui" / name), name)

    def test_screens_do_not_draw_primitives_themselves(self):
        """Drawing belongs to skins: the explorer's screen code must not call pygame.draw or load fonts."""
        for path in [*(SRC / "kurokkuwa_files").rglob("*.py"), *(SRC / "kurokkuwa_media").rglob("*.py"), *(SRC / "kurokkuwa_launcher").rglob("*.py"),
                     *(SRC / "kurokkuwa_silentfill").rglob("*.py")]:
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("pygame.draw", text, path.name)
            self.assertNotIn("font.Font", text, path.name)


if __name__ == "__main__":
    unittest.main()
