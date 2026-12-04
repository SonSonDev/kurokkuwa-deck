"""Tests never touch the owner's real configuration: every app they build is given its own folders.

An app built without ``shared_dir`` reads (and, when a setting was reorganised, rewrites) the real
``~/.config/kurokkuwa/settings.json`` and ``appearance.json``; a test that does so also depends on what the owner chose."""
import ast
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
# constructor -> the keyword that must be given so the shared files are not the real ones
NEEDS = {"App": "shared_dir", "LauncherApp": None, "Paths": "shared"}


def calls_missing_isolation() -> list[str]:
    found = []
    for path in sorted(TESTS.glob("test_*.py")):
        if path.name == Path(__file__).name:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in NEEDS):
                continue
            keyword = NEEDS[node.func.id]
            if keyword and keyword not in {k.arg for k in node.keywords} and not any(k.arg is None for k in node.keywords):
                found.append(f"{path.name}:{node.lineno}: {node.func.id}(...) without {keyword}=")
    return found


class IsolationTest(unittest.TestCase):
    def test_every_app_and_path_set_a_test_builds_has_its_own_shared_folder(self):
        self.assertEqual(calls_missing_isolation(), [])


if __name__ == "__main__":
    unittest.main()
