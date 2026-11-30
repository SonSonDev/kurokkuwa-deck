#!/usr/bin/env python3
"""Run the whole test suite with one process per test module, several at once.

    python3 tools/runtests.py            # every module, as many processes as cores
    python3 tools/runtests.py -j 2 -v    # fewer processes, list the slowest modules
    python3 tools/runtests.py preview    # only modules whose name contains "preview"

Same tests as `python3 -m unittest discover -s tests`, only faster on a multi-core machine
(the skin contract tests dominate the run). Exit code 0 only when every module passes.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_all(names, env, jobs):
    """Start up to `jobs` test processes at once; each one writes to its own temporary file."""
    pending, running, results = list(names), [], []
    with tempfile.TemporaryDirectory() as tmp:
        while pending or running:
            while pending and len(running) < jobs:
                name = pending.pop(0)
                log = open(Path(tmp) / f"{name}.log", "w+")
                proc = subprocess.Popen([sys.executable, "-m", "unittest", name], cwd=ROOT, env=env,
                                        stdout=subprocess.DEVNULL, stderr=log)
                running.append((name, proc, log, time.monotonic()))
            time.sleep(0.2)
            for item in list(running):
                name, proc, log, began = item
                if proc.poll() is None:
                    continue
                running.remove(item)
                log.seek(0)
                results.append((name, proc.returncode, time.monotonic() - began, log.read()))
                log.close()
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("filters", nargs="*", help="keep modules whose name contains one of these")
    parser.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 1)
    parser.add_argument("-v", "--verbose", action="store_true", help="list the slowest modules")
    args = parser.parse_args()

    names = sorted(p.stem for p in (ROOT / "tests").glob("test_*.py"))
    if args.filters:
        names = [n for n in names if any(f in n for f in args.filters)]
    env = dict(os.environ, PYTHONPATH=f"{ROOT / 'src'}:{ROOT / 'tests'}",
               SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")

    start = time.monotonic()
    # Slowest modules would start last and stretch the run: schedule the biggest files first.
    names.sort(key=lambda n: -(ROOT / "tests" / f"{n}.py").stat().st_size)
    results = run_all(names, env, max(1, args.jobs))

    failed = [r for r in results if r[1] != 0]
    for name, _code, _secs, err in failed:
        print(f"\n=== {name} ===\n{err.strip()}")
    if args.verbose:
        print("\nslowest modules:")
        for name, _code, secs, _err in sorted(results, key=lambda r: -r[2])[:8]:
            print(f"  {secs:6.1f}s  {name}")
    print(f"\n{len(results) - len(failed)}/{len(results)} modules passed in {time.monotonic() - start:.0f}s")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
