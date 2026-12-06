"""The list of what the other apps may use from the toolbox (`kurokkuwa_*/shared.py`) is frozen here.

Removing or renaming a name breaks `kurokkuwa-eh`, `blackbox-view` or the next app: do it on purpose, update the apps in the same
change and this list. Adding a name is a decision too (is it used by two apps, or generic by nature?), so it is written here."""
import importlib
import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

EXPECTED = {
    "kurokkuwa_core": [
    "Action", "Appearance", "COMMON_ACTIONS", "COMMON_CONTEXTS", "Choice", "Context", "Group", "Keymap", "N_",
    "REGISTRY", "Setting", "SettingsStore", "TextField", "Worker", "action", "add_catalogs", "app_config_dir",
    "downsample", "format_chord", "format_elapsed", "format_size", "load_appearance", "load_keymap", "nice_range",
    "setup_log", "shared_config_dir", "status_text", "ticks", "time_step", "tr", "tr_var", "trn", "use_language",
    ],
    "kurokkuwa_ui": [
    "ActionListLayer", "AppShell", "CLOSE", "ChartSeries", "ChartView", "ChipsView", "Columns", "FooterView", "HeaderView", "LayerStack", "MenuItem",
    "MenuLayer", "MenuRow", "Metrics", "NO_FLAG", "Painter", "PaneSpec", "PreviewView", "RowView", "Skin",
    "StatView", "TextInputLayer", "TrackballInput", "TypeAheadLayer", "TypeAheadModel", "Viewport", "actions_menu", "choice_layer", "columns_for_width",
    "detect_ppi", "dialog_frame", "draw_pane_items", "frame_rate", "held_modifiers", "open_window", "pane_viewport",
    "place_in_groups", "plan_panes", "scroll_to", "skins", "split_widths", "trackball_test_layer",
    ],
    "kurokkuwa_media": [
    "ComicViewerLayer", "Library", "Loaded", "MEDIA_ACTIONS", "MEDIA_CONTEXTS", "PageBrowserLayer", "PageSource", "PickRequest", "PickWaitLayer", "load_picture", "normalize_tag",
    ],
}


class SharedSurfaceTests(unittest.TestCase):
    def shared(self, pkg):
        return importlib.import_module(f"{pkg}.shared")

    def test_the_shared_names_are_exactly_the_frozen_list(self):
        for pkg, expected in EXPECTED.items():
            self.assertEqual(sorted(self.shared(pkg).__all__), sorted(expected),
                             f"{pkg}.shared changed: update the apps that use it and EXPECTED here, on purpose")

    def test_every_shared_name_resolves(self):
        for pkg in EXPECTED:
            module = self.shared(pkg)
            for name in module.__all__:
                self.assertTrue(hasattr(module, name), f"{pkg}.shared.{name}")

    def test_no_private_name_is_shared_and_no_name_is_listed_twice(self):
        for pkg in EXPECTED:
            names = self.shared(pkg).__all__
            self.assertEqual(len(names), len(set(names)), pkg)
            self.assertFalse([n for n in names if n.startswith("_")], f"{pkg}: a private name cannot be shared")

    def test_the_shared_core_still_needs_no_pygame(self):
        import ast
        from pathlib import Path
        tree = ast.parse((Path(__file__).resolve().parent.parent / "src" / "kurokkuwa_core" / "shared.py").read_text(encoding="utf-8"))
        roots = {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and not n.level}
        self.assertNotIn("pygame", roots)


if __name__ == "__main__":
    unittest.main()
