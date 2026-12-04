"""Translation: the English text is the key (like gettext), catalogs are JSON files, English needs no catalog.

    from kurokkuwa_core.i18n import tr, trn, N_
    tr("Move to trash")                          # a message
    tr("{n} selected", n=3)                      # with parameters (str.format)
    trn("{n} item", "{n} items", count)          # plural, `n` is the count
    LABEL = N_("Sort")                           # mark a string now, translate it where it is shown: tr_var(LABEL)

Rules (checked by tests/test_i18n.py, maintained by tools/i18n.py):
- the argument of tr/trn/N_ is a string literal (never an f-string or a variable), so it can be extracted;
- parameters go in `{name}` placeholders, never by concatenation; a translation keeps the same placeholders;
- file names, paths, app names and other data are never translated.

A catalog is `src/<package>/locales/<lang>.json`: `{"msgid": "translation"}` (an empty value means "not translated yet:
fall back to English"), plurals as `{"msgid": {"one": "...", "other": "..."}}` where msgid is the singular.
Every package registers its folder with `add_catalogs`. The language comes from the user's appearance settings
(`language`, "" = automatic), else `$KUROKKUWA_LANG`, else `$LANG`; a language without catalog falls back to English.
"""
from __future__ import annotations

import json
import os
from collections.abc import Callable
from pathlib import Path
from .log import get as get_logger
log = get_logger(__name__)

_dirs: list[Path] = []
_language = "en"
_messages: dict[str, str | dict] = {}

# plural category for a count: "one" or "other" (extend per language as catalogs are added)
_PLURAL: dict[str, Callable[[int], str]] = {
    "en": lambda n: "one" if n == 1 else "other",
    "fr": lambda n: "one" if n in (0, 1) else "other",
}
_DECIMAL = {"fr": ","}


def add_catalogs(folder: Path) -> None:
    """Register a package's `locales` folder (called from the package's __init__)."""
    folder = Path(folder)
    if folder not in _dirs:
        _dirs.append(folder)
        _reload()


def available_languages() -> list[str]:
    """English plus every language that has a catalog in a registered folder."""
    langs = {"en"}
    for d in _dirs:
        langs |= {p.stem for p in d.glob("*.json")}
    return sorted(langs)


def detect_language(setting: str = "") -> str:
    """The user's choice if it is available, else `$KUROKKUWA_LANG`, else `$LANG` ("fr_FR.UTF-8" -> "fr"), else "en"."""
    wanted = [setting, os.environ.get("KUROKKUWA_LANG", ""), os.environ.get("LANG", "").split("_")[0].split(".")[0]]
    avail = available_languages()
    return next((w for w in wanted if w and w in avail), "en")


def use_language(setting: str, fallback: str = "") -> str:
    """Apply the user's choice: `setting` is "auto" or a code (Settings → General), `fallback` the older appearance value."""
    chosen = "" if setting in ("", "auto") else setting
    return set_language(detect_language(chosen or fallback))


def set_language(code: str) -> str:
    """Switch language (an unknown code means English); returns the language now in use."""
    global _language
    _language = code if code in available_languages() else "en"
    _reload()
    return _language


def current_language() -> str:
    return _language


def _reload() -> None:
    _messages.clear()
    for d in _dirs:
        path = d / f"{_language}.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            log.debug("_reload: ignored %s", exc)  # a missing or broken catalog only means English text
            continue
        if isinstance(data, dict):
            _messages.update({k: v for k, v in data.items() if v})


def _fill(text: str, params: dict) -> str:
    if not params:
        return text
    try:
        return text.format(**params)
    except (KeyError, IndexError, ValueError):
        return text  # a wrong translation must never crash the interface


def tr(msgid: str, **params) -> str:
    found = _messages.get(msgid)
    return _fill(found if isinstance(found, str) else msgid, params)


def tr_var(marked: str, **params) -> str:
    """Translate a string that was marked with N_() where it was defined (a variable, so the tool cannot see it here)."""
    return tr(marked, **params)


def trn(singular: str, plural: str, n: int, **params) -> str:
    """Plural form for `n`; `{n}` is available in the text."""
    found = _messages.get(singular)
    if isinstance(found, dict):
        text = found.get(_PLURAL.get(_language, _PLURAL["en"])(n)) or found.get("other") or singular
    else:
        text = singular if n == 1 else plural
    return _fill(text, {"n": n, **params})


def N_(msgid: str) -> str:
    """Mark a string for extraction without translating it yet (translate with tr() where it is shown)."""
    return msgid


def decimal_point() -> str:
    return _DECIMAL.get(_language, ".")
