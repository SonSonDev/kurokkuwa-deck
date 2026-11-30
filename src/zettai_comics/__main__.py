"""Run with: PYTHONPATH=src python3 -m zettai_comics [--default-keys] [--size WxH]"""
import argparse
import sys

import pygame

from zettai_core.log import setup as setup_log
from zettai_ui.display import open_window

from .app import APP_NAME, App


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="zettai-comics", description="The comics library for the uConsole")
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
    App(open_window("Zettai Comics", APP_NAME, size), use_default_keys=args.default_keys).run()
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
