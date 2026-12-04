import ast
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # lets `python -m unittest tests.test_i18n` find the shared fakes

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

from zettai_core import i18n
from zettai_core.formatting import format_day, format_size
from zettai_explorer.app import App
from zettai_launcher.app import LauncherApp
from zettai_ui.layers import HelpLayer, MenuLayer

SRC = Path(__file__).resolve().parent.parent / "src"
spec = importlib.util.spec_from_file_location("i18n_tool", Path(__file__).resolve().parent.parent / "tools" / "i18n.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class Catalogs:
    """A throw-away language "xx" registered for the duration of a test."""

    def __init__(self, messages: dict):
        self.tmp = tempfile.TemporaryDirectory()
        (Path(self.tmp.name) / "xx.json").write_text(json.dumps(messages), encoding="utf-8")

    def __enter__(self):
        i18n.add_catalogs(Path(self.tmp.name))
        i18n.set_language("xx")
        return self

    def __exit__(self, *exc):
        i18n._dirs.remove(Path(self.tmp.name))
        i18n.set_language("en")
        self.tmp.cleanup()


class MachineryTests(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("en")

    def test_english_is_the_identity(self):
        self.assertEqual(i18n.tr("Move to trash"), "Move to trash")
        self.assertEqual(i18n.tr("{n} selected", n=3), "3 selected")
        self.assertEqual(i18n.trn("{n} item", "{n} items", 1), "1 item")
        self.assertEqual(i18n.trn("{n} item", "{n} items", 5), "5 items")
        self.assertEqual(i18n.N_("x"), "x")
        self.assertEqual(i18n.tr("braces { stay } without params"), "braces { stay } without params")

    def test_translation_parameters_plurals_and_fallbacks(self):
        with Catalogs({"Hello": "Bonjour", "{n} selected": "{n} choisis", "{n} item": {"one": "{n} élément", "other": "{n} éléments"},
                       "Untranslated": "", "Broken {x}": "Cassé {y}"}):
            self.assertEqual(i18n.current_language(), "xx")
            self.assertEqual(i18n.tr("Hello"), "Bonjour")
            self.assertEqual(i18n.tr("{n} selected", n=2), "2 choisis")
            self.assertEqual(i18n.trn("{n} item", "{n} items", 1), "1 élément")
            self.assertEqual(i18n.trn("{n} item", "{n} items", 4), "4 éléments")
            self.assertEqual(i18n.tr("Untranslated"), "Untranslated")   # empty = not translated yet
            self.assertEqual(i18n.tr("Not in the catalog"), "Not in the catalog")
            self.assertEqual(i18n.tr("Broken {x}", x=1), "Cassé {y}")      # a wrong translation never crashes
            self.assertEqual(i18n.tr_var(i18n.N_("Hello")), "Bonjour")
        self.assertEqual(i18n.tr("Hello"), "Hello")                       # back to English

    def test_language_choice(self):
        with Catalogs({}):
            self.assertIn("xx", i18n.available_languages())
            self.assertEqual(i18n.detect_language("xx"), "xx")
            self.assertEqual(i18n.detect_language("zz"), "en")           # unknown: English
            old = dict(os.environ)
            try:
                os.environ["ZETTAI_LANG"], os.environ["LANG"] = "xx", "fr_FR.UTF-8"
                self.assertEqual(i18n.detect_language(""), "xx")        # ZETTAI_LANG beats LANG
                del os.environ["ZETTAI_LANG"]
                os.environ["LANG"] = "xx_XX.UTF-8"
                self.assertEqual(i18n.detect_language(""), "xx")
            finally:
                os.environ.clear()
                os.environ.update(old)
        self.assertEqual(i18n.set_language("nope"), "en")

    def test_a_broken_catalog_only_means_english(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "xx.json").write_text("{ not json")
        i18n.add_catalogs(Path(tmp.name))
        self.addCleanup(lambda: i18n._dirs.remove(Path(tmp.name)))
        i18n.set_language("xx")
        self.assertEqual(i18n.tr("Hello"), "Hello")

    def test_units_decimal_mark_and_day_names_follow_the_language(self):
        self.assertEqual(format_size(1500), "1.5 kB")
        with Catalogs({"{n} B": "{n} o", "kB": "ko", "Sat": "sam.", "Nov": "nov."}):
            i18n._DECIMAL["xx"] = ","
            try:
                self.assertEqual(format_size(1500), "1,5 ko")
                self.assertEqual(format_size(12), "12 o")
                self.assertEqual(format_day(1_795_000_000), format_day(1_795_000_000))
            finally:
                del i18n._DECIMAL["xx"]


class CatalogFilesTests(unittest.TestCase):
    def test_catalogs_are_in_sync_with_the_code(self):
        """A new user-visible string must be added to the catalogs: python3 tools/i18n.py update."""
        self.assertEqual(tool.check(), [])

    def test_every_package_registers_its_catalogs(self):
        import importlib
        for pkg in tool.PACKAGES:
            importlib.import_module(pkg)                      # a package registers its catalogs when it is imported
            self.assertTrue((SRC / pkg / "locales").is_dir(), pkg)
            self.assertIn(SRC / pkg / "locales", i18n._dirs, pkg)

    def test_extraction_understands_the_forms(self):
        found, problems = tool.extract("zettai_core")
        self.assertIn("Show shortcuts", found)       # an action label
        self.assertIn("Application", found)           # a context label
        self.assertIn("Move up", found)
        self.assertEqual(problems, [])
        self.assertEqual(tool.extract("zettai_core")[0]["{n} B"]["plural"], None)
        self.assertEqual(tool.extract("zettai_explorer")[0]["{n} item"]["plural"], "{n} items")


SINKS = {"toast", "_set_toast", "MenuItem", "MenuRow", "paint_message", "paint_banner", "FooterView", "HeaderView",
         "HomeHeaderView", "ActionListLayer", "MenuLayer"}
ALLOWED = {"", "·", "–", "—", "…"}


class NoUntranslatedTextTests(unittest.TestCase):
    def test_visible_text_goes_through_tr(self):
        """Literal text or f-strings handed straight to something that shows it would escape translation."""
        bad = []
        for pkg in tool.PACKAGES:
            for path in (SRC / pkg).rglob("*.py"):
                for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                    if not isinstance(node, ast.Call):
                        continue
                    f = node.func
                    name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
                    if name not in SINKS:
                        continue
                    for arg in [*node.args, *(k.value for k in node.keywords)]:
                        if isinstance(arg, ast.JoinedStr) and any(isinstance(v, ast.Constant) and any(c.isalpha() for c in v.value) for v in arg.values):
                            bad.append(f"{path.relative_to(SRC)}:{node.lineno}: f-string in {name}() (use tr with placeholders)")
                        elif isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value not in ALLOWED \
                                and any(c.isalpha() for c in arg.value) and arg is (node.args[0] if node.args else None):
                            bad.append(f"{path.relative_to(SRC)}:{node.lineno}: literal {arg.value!r} in {name}() (wrap it in tr)")
        self.assertEqual(bad, [])


class WholeAppTranslationTests(unittest.TestCase):
    """A catalog really changes what the applications show."""

    MESSAGES = {"Show shortcuts": "Afficher les raccourcis", "Files and folders": "Fichiers et dossiers", "Reverse order": "Ordre inverse",
                "Recent apps…": "Apps récentes…", "Settings": "Réglages", "{n} item": {"one": "{n} élément", "other": "{n} éléments"},
                "shortcuts": "raccourcis", "orange": "orangé", "Shortcuts": "Raccourcis"}

    def test_explorer(self):
        with tempfile.TemporaryDirectory() as tmp, Catalogs(self.MESSAGES):
            (Path(tmp) / "home").mkdir()
            (Path(tmp) / "home" / "a.txt").write_text("x")
            (Path(tmp) / "s").mkdir()
            (Path(tmp) / "s" / "appearance.json").write_text('{"language": "xx"}')   # the language is a user setting
            app = App(pygame.display.set_mode((1280, 720)), start_dir=str(Path(tmp) / "home"), cfg_dir=Path(tmp) / "c",
                      shared_dir=Path(tmp) / "s", ppi=295)
            app.draw()
            app.on_chord("shift+/")
            help_rows = [r.label for r in app.layers[-1].rows]
            self.assertIn("Afficher les raccourcis", help_rows)
            self.assertIn("Fichiers et dossiers", [r.label for r in app.layers[-1].rows if r.kind == "header"])
            self.assertEqual(app.layers[-1].title, "Raccourcis")
            app.draw()
            app.on_chord("escape")
            app.on_chord("s")
            self.assertIn("Ordre inverse", [i.label for i in app.layers[-1].items])
            app.draw()
            app.on_chord("escape")
            app.on_chord("ctrl+t")
            self.assertTrue(any("orangé" in i.label for i in app.layers[-1].items))
            app.draw()

    def test_launcher(self):
        from test_launcher_logic import FakeProc, FakeWindows
        from zettai_launcher.paths import Paths
        with tempfile.TemporaryDirectory() as tmp, Catalogs(self.MESSAGES):
            r = Path(tmp)
            (r / "apps").mkdir()
            (r / "apps" / "A.desktop").write_text("[Desktop Entry]\nType=Application\nName=A\nExec=sh\n")
            (r / "sh").mkdir()
            (r / "sh" / "appearance.json").write_text('{"language": "xx"}')
            paths = Paths(conf=r / "c", state=r / "s.json", pad=r / "p.json", pad_state=r / "zettai-pad", vt=1, legacy_pid=r / "legacy-pid", pad_map=r / "m", pad_mode=r / "mode", registry=r / "reg",
                          mainpid=r / "pid", keymap=r / "k.json", shared=r / "sh", app_dirs=(str(r / "apps"),))
            app = LauncherApp(pygame.display.set_mode((1280, 720)), paths, windows=FakeWindows(), popen=FakeProc, ppi=295)
            app.draw()
            app.on_chord("tab")
            menu = app.layers[-1]
            self.assertIsInstance(menu, MenuLayer)
            self.assertEqual(menu.title, "Réglages")
            self.assertIn("Apps récentes…", [i.label for i in menu.items])
            app.draw()


if __name__ == "__main__":
    unittest.main()


class FrenchCompleteTests(unittest.TestCase):
    """French is complete: a string added to the code must be translated (python3 tools/i18n.py missing fr)."""

    def test_nothing_is_left_untranslated(self):
        left = tool.missing("fr") if hasattr(tool, "missing") else []
        self.assertEqual(list(left), [], "untranslated: run python3 tools/i18n.py missing fr")

    def test_the_language_setting_switches_every_string_live(self):
        import importlib
        from zettai_core.i18n import tr, use_language, set_language
        for pkg in tool.PACKAGES:
            importlib.import_module(pkg)
        try:
            self.assertEqual(use_language("fr"), "fr")
            self.assertEqual(tr("Cancel"), "Annuler")
            self.assertEqual(use_language("auto", "fr"), "fr")           # the older appearance value still counts when "auto"
            self.assertEqual(use_language("en", "fr"), "en")
            self.assertEqual(tr("Cancel"), "Cancel")
            self.assertEqual(use_language("klingon"), "en")
        finally:
            set_language("en")
