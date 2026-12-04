"""Start the example: `PYTHONPATH=src:examples python3 -m hello`."""
from kurokkuwa_core.shared import setup_log
from kurokkuwa_ui.shared import open_window

from .app import APP_NAME, App


def main() -> None:
    setup_log("hello")                                          # ~/.cache/kurokkuwa/hello.log
    App(open_window("Hello", APP_NAME)).run()


if __name__ == "__main__":
    main()
