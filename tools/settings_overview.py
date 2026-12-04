#!/usr/bin/env python3
"""Print how the settings are organised (category > group > section > setting), straight from the registry.

    PYTHONPATH=src python3 tools/settings_overview.py [--check]

``--check`` prints the organisation problems (``REGISTRY.problems()``) and exits with 1 when there are any.
"""
import sys

from kurokkuwa_core import settings_defs  # noqa: F401 - registers the settings of the toolkit
from kurokkuwa_core.settings_schema import REGISTRY


def main(argv: list[str]) -> int:
    problems = REGISTRY.problems()
    if "--check" in argv:
        print("\n".join(problems) or "organisation: no problem")
        return 1 if problems else 0
    for _, label, groups in REGISTRY.categories():
        print(f"\n{label.upper()}")
        for g in groups:
            items = REGISTRY.in_group(g.key)
            print(f"  {g.label}  ({len(items)} settings, {sum(s.advanced for s in items)} advanced)  - {g.intro}")
            for advanced in (False, True):
                for section, settings in REGISTRY.sections(g.key, advanced=advanced):
                    head = " · ".join(x for x in (("advanced" if advanced else ""), section) if x)
                    if head:
                        print(f"      [{head}]")
                    for s in settings:
                        print(f"        {s.key:30} {s.label}")
    if problems:
        print("\nPROBLEMS\n  " + "\n  ".join(problems))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
