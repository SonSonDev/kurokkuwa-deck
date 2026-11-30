"""Quality ratchet: what is clean stays clean and what is not yet can only get better.

Lower a number when you fix some of it (the failure message says when the code is better than the number);
never raise one. Reasons for each rule are in docs/AUDIT.md.
"""
import ast
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
MAX_FILE_LINES = 400
# Files already above the limit when the ratchet was set (2026-11-30): they may not grow, new ones may not join them.
# Re-set to the exact sizes on 2026-11-30 after the logging change (a few lines per file); they only shrink from here.
BIG_FILES = {
    "zettai_explorer/app.py": 662, "zettai_silentfill/app.py": 601, "zettai_ui/skin.py": 579, "zettai_launcher/app.py": 544,
    "zettai_explorer/operations.py": 561, "zettai_explorer/browser.py": 456, "zettai_explorer/archives.py": 454,
    "zettai_explorer/fileops.py": 430, "zettai_media/image_viewer.py": 407,
}
MAX_SWALLOWED = 2         # only the two `queue.Full` flow-control handlers; the rest log what they survive
MAX_BROAD = 28            # `except Exception` / bare `except`


def sources():
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" not in path.parts:
            text = path.read_text(encoding="utf-8")
            yield path, text, ast.parse(text)


def unused_imports(text: str, tree: ast.AST) -> list[tuple[int, str]]:
    lines = text.split("\n")
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                imported[(a.asname or a.name).split(".")[0]] = node.lineno
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                imported[a.asname or a.name] = node.lineno
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    exported = {c.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "__all__" for t in n.targets)
                for c in ast.walk(n.value) if isinstance(c, ast.Constant)}
    return [(line, name) for name, line in imported.items()
            if name not in used and name not in exported and name != "annotations" and "noqa" not in lines[line - 1]]


class QualityRatchetTests(unittest.TestCase):
    def test_no_unused_import(self):
        found = [f"{p.relative_to(SRC)}:{line} {name}" for p, text, tree in sources()
                 if p.name != "__init__.py" for line, name in unused_imports(text, tree)]
        self.assertEqual(found, [], "unused imports (a deliberate one, such as a registration import, takes `# noqa`)")

    def test_files_stay_under_the_size_limit(self):
        for path, text, _ in sources():
            name, lines = str(path.relative_to(SRC)), text.count("\n") + 1
            limit = BIG_FILES.get(name, MAX_FILE_LINES)
            self.assertLessEqual(lines, limit, f"{name} has {lines} lines (limit {limit}): split it, do not raise the limit")

    def test_the_big_file_list_only_shrinks(self):
        for name, limit in BIG_FILES.items():
            lines = (SRC / name).read_text(encoding="utf-8").count("\n") + 1
            if lines <= MAX_FILE_LINES:
                self.fail(f"{name} is now under {MAX_FILE_LINES} lines: remove it from BIG_FILES")
            self.assertLess(limit - lines, 40, f"{name} shrank to {lines}: lower its limit ({limit}) to keep the gain")

    def test_swallowed_errors_do_not_grow(self):
        swallowed = broad = 0
        for _, _, tree in sources():
            for node in ast.walk(tree):
                if not isinstance(node, ast.ExceptHandler):
                    continue
                if len(node.body) == 1 and isinstance(node.body[0], (ast.Pass, ast.Continue)):
                    swallowed += 1
                if node.type is None or (isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException")):
                    broad += 1
        self.assertLessEqual(swallowed, MAX_SWALLOWED, "a new handler swallows an error: log it or narrow it")
        self.assertLessEqual(broad, MAX_BROAD, "a new broad `except Exception`: catch what can really happen")
        for name, count, limit in (("swallowed", swallowed, MAX_SWALLOWED), ("broad", broad, MAX_BROAD)):
            self.assertGreater(count, limit - 5, f"only {count} {name} handlers left: lower the ratchet ({limit}) to keep the gain")


if __name__ == "__main__":
    unittest.main()
