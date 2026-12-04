"""Run with: PYTHONPATH=src python3 -m kurokkuwa_silentfill [--default-keys] [--size WxH] [--server ADDRESS]"""
import argparse
import sys

import pygame

from kurokkuwa_ui.display import open_window

from .app import APP_NAME, App
from kurokkuwa_core.log import setup as setup_log


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kurokkuwa-silentfill", description="Client of the Silent Fill drive for the uConsole")
    ap.add_argument("--server", help="address of your Silent Fill server (kept for the next runs)")
    ap.add_argument("--default-keys", action="store_true", help="ignore the saved shortcuts for this run")
    ap.add_argument("--size", metavar="WxH", help="initial window size (default 1280x720)")
    args = ap.parse_args(argv)
    setup_log("silentfill")
    size = None
    if args.size:
        try:
            w, h = args.size.lower().split("x")
            size = (int(w), int(h))
        except ValueError:
            ap.error("--size must look like 1280x720")
    screen = open_window("Kurokkuwa Silent Fill", APP_NAME, size)
    App(screen, server=args.server, use_default_keys=args.default_keys).run()
    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
