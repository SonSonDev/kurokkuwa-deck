"""The tags chosen in the Tags view to find comics: which are wanted, which are excluded, and how they combine. Pure: no Pygame.

A selector is a tag name, `artist:*` (any tag of a namespace; `:*`: any tag without one), or either of them behind a minus
(`-artist:*`: no tag of that namespace; `-sci-fi`: not that tag). The wanted ones combine as « all of them » (the default) or
« any of them »; the excluded ones always apply."""
from __future__ import annotations

from collections.abc import Iterable

from kurokkuwa_media import tagging


def holds(selector: str, names: set[str], spaces: set[str]) -> bool:
    """Whether a comic carrying the tags `names` (lower case; `spaces` their namespaces) satisfies one selector."""
    want = not selector.startswith("-") or selector == "-"
    body = selector[1:] if selector.startswith("-") and selector != "-" else selector
    found = (body[:-2].lower() in spaces) if body.endswith(":*") else body.lower() in names
    return found == want


def _sets(tags: Iterable[str]) -> tuple[set[str], set[str]]:
    names = {t.lower() for t in tags}
    return names, {tagging.split_tag(t)[0].lower() for t in names}


class TagSelection:
    def __init__(self) -> None:
        self.picked: dict[str, bool] = {}                 # selector -> excluded?, in the order chosen
        self.mode = "all"                                 # "all" or "any" of the wanted tags

    def __bool__(self) -> bool:
        return bool(self.picked)

    def state(self, selector: str) -> str:
        """"+" when wanted, "-" when excluded, "" when not chosen."""
        return "" if selector not in self.picked else "-" if self.picked[selector] else "+"

    def toggle(self, selector: str, exclude: bool = False) -> None:
        """Choose the tag, or take it back when it is chosen in that very way; chosen the other way it changes sides."""
        if selector in self.picked and self.picked[selector] == exclude:
            del self.picked[selector]
        else:
            self.picked[selector] = exclude

    def clear(self) -> None:
        self.picked.clear()

    def keep(self, known: set[str]) -> None:
        """Forget what no longer exists (a tag deleted or renamed meanwhile); `known` is every tag name, lower case."""
        for selector in list(self.picked):
            body = selector.lstrip("-")
            if not body.endswith(":*") and body.lower() not in known:
                del self.picked[selector]

    @property
    def wanted(self) -> list[str]:
        return [s for s, out in self.picked.items() if not out]

    @property
    def excluded(self) -> list[str]:
        return [s for s, out in self.picked.items() if out]

    def matches(self, tags: Iterable[str]) -> bool:
        names, spaces = _sets(tags)
        if any(holds(s, names, spaces) for s in self.excluded):
            return False
        wanted = [holds(s, names, spaces) for s in self.wanted]
        return all(wanted) if self.mode == "all" else any(wanted) if wanted else True

    def labels(self) -> tuple[str, ...]:
        """What the crumbs show: `#artist:bob`, and `-#sci-fi` for an excluded tag."""
        return tuple(("-#" if out else "#") + s for s, out in self.picked.items())
