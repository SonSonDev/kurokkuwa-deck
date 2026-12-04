"""Run with: PYTHONPATH=src python3 -m kurokkuwa_files [folder] [--default-keys] [--size WxH]"""
import argparse
import os
import sys
from pathlib import Path

import pygame

from kurokkuwa_media.pick import PickRequest

from kurokkuwa_ui.display import open_window

from .app import APP_NAME, App
from kurokkuwa_core.log import setup as setup_log


def window_identity(args) -> tuple[str, str]:
    """The window class and title: its own for the Gallery and for a picker, so that the launcher never takes them for
    the explorer kept in the background (it follows apps by window class)."""
    if args.gallery:
        default = ("kurokkuwa-gallery", "Kurokkuwa Gallery")
    elif args.pick:
        default = ("kurokkuwa-picker", "Kurokkuwa · Choose")
    else:
        default = (APP_NAME, "Files")
    return args.wm_class or default[0], args.title or default[1]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kurokkuwa-files", description="File manager and gallery for the uConsole")
    ap.add_argument("folder", nargs="?", default=os.path.expanduser("~"),
                    help="folder to open (default: home), or a file to open in its viewer over its folder")
    ap.add_argument("--default-keys", action="store_true",
                    help="ignore the saved shortcuts for this run (recovery if the keymap became unusable)")
    ap.add_argument("--size", metavar="WxH", help="initial window size (default 1280x720)")
    ap.add_argument("--gallery", action="store_true",
                    help="open the picture wall of the folder at once; closing it quits (the launcher's Gallery entry)")
    pick = ap.add_argument_group("choosing for another app (see kurokkuwa_media.pick)")
    pick.add_argument("--pick", action="store_true", help="choose files or folders and write them to --result (exit 0 chosen, 1 cancelled)")
    pick.add_argument("--result", metavar="FILE", help="where --pick writes {\"paths\": [...]}")
    pick.add_argument("--kind", metavar="K", default="", help="with --pick: only files of this kind (comic, image, audio, video)")
    pick.add_argument("--multiple", action="store_true", help="with --pick: several choices")
    pick.add_argument("--dirs", action="store_true", help="with --pick: choose folders")
    pick.add_argument("--start", metavar="FOLDER", help="with --pick: the folder to open on")
    ap.add_argument("--select", metavar="PATH", help="open on the folder of PATH with that file under the cursor")
    ap.add_argument("--wm-class", metavar="NAME", help="window class (app_id) when an entry of the launcher starts the explorer for another purpose")
    ap.add_argument("--title", metavar="TEXT", help="window title for that entry")
    args = ap.parse_args(argv)
    setup_log("explorer")
    request = None
    if args.pick:
        if not args.result:
            ap.error("--pick needs --result FILE")
        try:
            request = PickRequest(args.kind, args.multiple, args.dirs, args.start or "")
        except ValueError as exc:
            ap.error(str(exc))
        if args.start and not os.path.isdir(args.start):
            ap.error(f"not a folder: {args.start}")
        args.folder = args.start or args.folder
    size = None
    if args.size:
        try:
            w, h = args.size.lower().split("x")
            size = (int(w), int(h))
        except ValueError:
            ap.error("--size must look like 1280x720")
    if args.select:
        args.folder = args.select
    target = os.path.abspath(args.folder)
    opened = os.path.isfile(target)
    if not opened and not os.path.isdir(target):
        ap.error(f"not a folder or a file: {args.folder}")
    wm_class, caption = window_identity(args)
    screen = open_window(caption, wm_class, size)
    app = App(screen, start_dir=os.path.dirname(target) if opened else args.folder, use_default_keys=args.default_keys,
              pick=request, pick_result=Path(args.result) if request else None)
    if args.gallery:
        app.vault_id = "kurokkuwa-gallery"             # the Gallery of the launcher is put in the vault on its own
    if args.select and opened:
        app.browser.focus_name(os.path.basename(target))     # show it, do not open it
    elif args.gallery and not opened:
        app.open_gallery(standalone=True)
    elif opened and request is None:
        app.open_path(target)
    app.run()
    pygame.quit()
    return app.exit_code


if __name__ == "__main__":
    sys.exit(main())
