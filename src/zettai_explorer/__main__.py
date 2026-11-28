"""Run with: PYTHONPATH=src python3 -m zettai_explorer [folder] [--default-keys] [--size WxH]"""
import argparse
import os
import sys

import pygame

from .app import App, open_window


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="zettai-explorer-pi", description="File manager and gallery for the uConsole")
    ap.add_argument("folder", nargs="?", default=os.path.expanduser("~"), help="folder to open (default: home)")
    ap.add_argument("--default-keys", action="store_true",
                    help="ignore the saved shortcuts for this run (recovery if the keymap became unusable)")
    ap.add_argument("--size", metavar="WxH", help="initial window size (default 1280x720)")
    args = ap.parse_args(argv)
    size = None
    if args.size:
        try:
            w, h = args.size.lower().split("x")
            size = (int(w), int(h))
        except ValueError:
            ap.error("--size must look like 1280x720")
    if not os.path.isdir(args.folder):
        ap.error(f"not a folder: {args.folder}")
    screen = open_window(size)
    App(screen, start_dir=args.folder, use_default_keys=args.default_keys).run()
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
