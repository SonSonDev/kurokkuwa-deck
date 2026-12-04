"""Run with: PYTHONPATH=src python3 -m kurokkuwa_comics [--default-keys] [--size WxH]"""
import argparse
import os
import sys

import pygame

from kurokkuwa_core.log import setup as setup_log
from kurokkuwa_ui.display import open_window

from .app import APP_NAME, App


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kurokkuwa-comics", description="The comics library for the uConsole")
    ap.add_argument("path", nargs="?", help="a comic to read at once (the app ends when it is closed)")
    ap.add_argument("--default-keys", action="store_true", help="ignore the saved shortcuts for this run")
    ap.add_argument("--size", metavar="WxH", help="initial window size (default 1280x720)")
    args = ap.parse_args(argv)
    setup_log("comics")
    size = None
    if args.size:
        try:
            w, h = args.size.lower().split("x")
            size = (int(w), int(h))
        except ValueError:
            ap.error("--size must look like 1280x720")
    app = App(open_window("Kurokkuwa Comics", APP_NAME, size), use_default_keys=args.default_keys)
    if args.path:
        app.open_path(os.path.abspath(os.path.expanduser(args.path)))
    app.run()
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
