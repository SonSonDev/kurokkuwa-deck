"""Run with: PYTHONPATH=src python3 -m zettai_explorer [folder] [--default-keys] [--size WxH]"""
import argparse
import os
import sys

import pygame

from .app import App, open_window


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="zettai-explorer", description="File manager and gallery for the uConsole")
    ap.add_argument("folder", nargs="?", default=os.path.expanduser("~"),
                    help="folder to open (default: home), or a file to open in its viewer over its folder")
    ap.add_argument("--default-keys", action="store_true",
                    help="ignore the saved shortcuts for this run (recovery if the keymap became unusable)")
    ap.add_argument("--size", metavar="WxH", help="initial window size (default 1280x720)")
    ap.add_argument("--gallery", action="store_true",
                    help="open the picture wall of the folder at once; closing it quits (the launcher's Gallery entry)")
    args = ap.parse_args(argv)
    size = None
    if args.size:
        try:
            w, h = args.size.lower().split("x")
            size = (int(w), int(h))
        except ValueError:
            ap.error("--size must look like 1280x720")
    target = os.path.abspath(args.folder)
    opened = os.path.isfile(target)
    if not opened and not os.path.isdir(target):
        ap.error(f"not a folder or a file: {args.folder}")
    screen = open_window(size)
    app = App(screen, start_dir=os.path.dirname(target) if opened else args.folder, use_default_keys=args.default_keys)
    if args.gallery and not opened:
        app.open_gallery(standalone=True)
    elif opened:
        app.open_path(target)
    app.run()
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
