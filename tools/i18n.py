"""Translation catalogs: extract the strings of the code, keep `src/<package>/locales/<lang>.json` in sync, check them.

    python3 tools/i18n.py update [--prune]   # add new strings (empty = untranslated), --prune removes stale ones
    python3 tools/i18n.py check              # what tests/test_i18n.py checks: exit 1 on any problem
    python3 tools/i18n.py missing fr         # strings still to translate

What counts as a translatable string: the literal argument of tr(), trn() (singular and plural) and N_(), the label
(2nd argument) of action()/_a()/Action() and of Context(). Anything else (f-strings, variables) cannot be extracted
and is reported.
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
PACKAGES = ("kurokkuwa_core", "kurokkuwa_ui", "kurokkuwa_media", "kurokkuwa_explorer", "kurokkuwa_launcher", "kurokkuwa_silentfill", "kurokkuwa_comics")
LANGUAGES = ("fr",)  # languages that must have a catalog in every package
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


def _literal(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def extract(package: str) -> tuple[dict[str, dict], list[str]]:
    """({msgid: {"plural": str | None, "where": [file:line]}}, problems) for one package."""
    found: dict[str, dict] = {}
    problems: list[str] = []
    for path in sorted((SRC / package).rglob("*.py")):
        rel = path.relative_to(SRC)
        if path.name == "i18n.py":  # the API itself
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            f = node.func
            name = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""
            index = {"tr": 0, "N_": 0, "trn": 0, "action": 1, "_a": 1, "Action": 1, "Context": 1}.get(name)
            if index is None or len(node.args) <= index:
                continue
            msgid = _literal(node.args[index])
            where = f"{rel}:{node.lineno}"
            if msgid is None:
                if name in ("tr", "N_", "trn"):
                    problems.append(f"{where}: {name}() needs a string literal (use {{placeholders}} for data)")
                continue
            plural = None
            if name == "trn":
                plural = _literal(node.args[1]) if len(node.args) > 1 else None
                if plural is None:
                    problems.append(f"{where}: trn() needs literal singular and plural texts")
                    continue
            entry = found.setdefault(msgid, {"plural": plural, "where": []})
            entry["where"].append(where)
            if plural and entry["plural"] not in (None, plural):
                problems.append(f"{where}: {msgid!r} used with two different plurals")
            entry["plural"] = entry["plural"] or plural
    return found, problems


def catalog_path(package: str, lang: str) -> Path:
    return SRC / package / "locales" / f"{lang}.json"


def load_catalog(package: str, lang: str) -> dict:
    try:
        data = json.loads(catalog_path(package, lang).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    return data if isinstance(data, dict) else {}


def _empty(entry: dict):
    return {"one": "", "other": ""} if entry["plural"] else ""


def check(packages=PACKAGES, languages=LANGUAGES) -> list[str]:
    problems: list[str] = []
    for package in packages:
        found, errs = extract(package)
        problems += errs
        for lang in languages:
            path = catalog_path(package, lang)
            if not path.exists():
                problems.append(f"{path.relative_to(SRC)}: missing (run tools/i18n.py update)")
                continue
            try:
                cat = json.loads(path.read_text(encoding="utf-8"))
            except ValueError as exc:
                problems.append(f"{path.relative_to(SRC)}: not valid JSON ({exc})")
                continue
            where = path.relative_to(SRC)
            for msgid in sorted(set(found) - set(cat)):
                problems.append(f"{where}: missing {msgid!r} (run tools/i18n.py update)")
            for msgid in sorted(set(cat) - set(found)):
                problems.append(f"{where}: stale {msgid!r} (run tools/i18n.py update --prune)")
            for msgid, value in cat.items():
                if msgid not in found:
                    continue
                want = set(_PLACEHOLDER.findall(msgid)) | (set(_PLACEHOLDER.findall(found[msgid]["plural"] or "")))
                texts = list(value.values()) if isinstance(value, dict) else [value]
                if isinstance(value, dict) != bool(found[msgid]["plural"]):
                    problems.append(f"{where}: {msgid!r} must be {'a plural {one, other}' if found[msgid]['plural'] else 'a string'}")
                    continue
                for text in texts:
                    if text and set(_PLACEHOLDER.findall(text)) != want:
                        problems.append(f"{where}: {msgid!r} translation must keep the placeholders {sorted(want)}")
    return problems


def update(prune: bool = False, packages=PACKAGES, languages=LANGUAGES) -> list[str]:
    """Create or complete the catalogs; returns what it did."""
    done: list[str] = []
    for package in packages:
        found, _ = extract(package)
        for lang in languages:
            cat = load_catalog(package, lang)
            added = [m for m in found if m not in cat]
            stale = [m for m in cat if m not in found]
            for m in added:
                cat[m] = _empty(found[m])
            if prune:
                for m in stale:
                    del cat[m]
            path = catalog_path(package, lang)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(dict(sorted(cat.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            done.append(f"{path.relative_to(SRC)}: +{len(added)} new, {len(stale)} stale{' (removed)' if prune else ''}")
    return done


def missing(lang: str) -> list[str]:
    out = []
    for package in PACKAGES:
        for msgid, value in load_catalog(package, lang).items():
            if not (any(value.values()) if isinstance(value, dict) else value):
                out.append(f"{package}: {msgid}")
    return out


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "check"
    if cmd == "update":
        print("\n".join(update(prune="--prune" in argv)))
        return 0
    if cmd == "missing":
        todo = missing(argv[1] if len(argv) > 1 else "fr")
        print("\n".join(todo) or "nothing left to translate")
        return 0
    problems = check()
    print("\n".join(problems) or "catalogs are in sync")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
