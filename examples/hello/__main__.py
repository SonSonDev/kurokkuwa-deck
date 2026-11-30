"""Start the example: `PYTHONPATH=src:examples python3 -m hello`."""
from zettai_core.shared import setup_log
from zettai_ui.shared import open_window

from .app import APP_NAME, App


def main() -> None:
    setup_log("hello")                                          # ~/.cache/zettai/hello.log
    App(open_window("Hello", APP_NAME)).run()


if __name__ == "__main__":
    main()
