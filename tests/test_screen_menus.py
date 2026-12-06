"""Every screen says what the Actions menu offers over it, and offers only its own actions. A new screen with a shortcut
context must declare `menu_sections`, or be listed here as one where the menu button does nothing."""
import ast
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
# dialogs, menus and helpers: nothing to offer
NO_MENU = {"ComicSheetLayer", "JobLayer", "TextEditorLayer", "PickWaitLayer", "TextInputLayer", "TypeAheadLayer", "MenuLayer", "HelpLayer",
           "KeymapLayer", "SettingsLayer", "CodeLayer"}


def classes():
    found = {}
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef):
                found[node.name] = node
    return found


class EveryScreen(unittest.TestCase):
    def test_declares_its_menu_or_is_listed_as_having_none(self):
        every = classes()

        def declares(name):
            node = every.get(name)
            if node is None:
                return False
            if any(isinstance(s, ast.FunctionDef) and s.name == "menu_sections" for s in node.body):
                return True
            return any(declares(b.id) for b in node.bases if isinstance(b, ast.Name))

        def is_screen(node):
            return any(isinstance(s, ast.Assign) and any(getattr(t, "id", "") == "context" for t in s.targets) for s in node.body)

        forgotten = sorted(n for n, node in every.items() if is_screen(node) and n not in NO_MENU and not declares(n))
        self.assertEqual(forgotten, [])


if __name__ == "__main__":
    unittest.main()
