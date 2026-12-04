"""The shared log file: where it goes, how it rotates, and that a crash leaves a trace."""
import logging
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from kurokkuwa_core import log


class LogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        env = mock.patch.dict(os.environ, {"XDG_CACHE_HOME": str(self.cache)})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(log.shutdown)
        quiet = mock.patch.object(logging, "lastResort", None)      # no stderr fallback in the test output
        quiet.start()
        self.addCleanup(quiet.stop)
        os.environ.pop("KUROKKUWA_LOG", None)

    def text(self, app="demo"):
        for h in logging.getLogger(log.ROOT).handlers:
            h.flush()
        return (self.cache / "kurokkuwa" / f"{app}.log").read_text(encoding="utf-8")

    def test_a_module_can_log_before_the_app_started_without_error(self):
        log.get("kurokkuwa_x.mod").warning("nobody listens yet")

    def test_the_file_is_named_after_the_app_and_records_the_start(self):
        path = log.setup("demo")
        self.assertEqual(path, self.cache / "kurokkuwa" / "demo.log")
        self.assertIn("demo started", self.text())

    def test_a_survived_error_is_written_with_its_module(self):
        log.setup("demo")
        log.get("kurokkuwa_explorer.fileops").warning("could not remove %s", "/tmp/x")
        self.assertIn("kurokkuwa.kurokkuwa_explorer.fileops: could not remove /tmp/x", self.text())

    def test_debug_is_hidden_by_default_and_shown_on_request(self):
        log.setup("demo")
        log.get("m").debug("detail-one")
        self.assertNotIn("detail-one", self.text())
        log.setup("demo", "DEBUG")
        log.get("m").debug("detail-two")
        self.assertIn("detail-two", self.text())

    def test_the_level_comes_from_the_environment_and_a_bad_name_falls_back(self):
        os.environ["KUROKKUWA_LOG"] = "debug"
        log.setup("demo")
        self.assertEqual(logging.getLogger(log.ROOT).level, logging.DEBUG)
        os.environ["KUROKKUWA_LOG"] = "nonsense"
        log.setup("demo")
        self.assertEqual(logging.getLogger(log.ROOT).level, logging.INFO)

    def test_starting_twice_does_not_write_every_line_twice(self):
        log.setup("demo")
        log.setup("demo")
        log.get("m").warning("once-only")
        self.assertEqual(self.text().count("once-only"), 1)

    def test_an_unwritable_folder_never_stops_the_app(self):
        (self.cache / "kurokkuwa").write_text("a file where the folder should be")
        self.assertIsNone(log.setup("demo"))
        log.get("m").warning("still fine")

    def test_the_file_rotates_and_keeps_three_older_ones(self):
        log.setup("demo")
        handler = next(h for h in logging.getLogger(log.ROOT).handlers if getattr(h, "_kurokkuwa_handler", False))
        self.assertEqual((handler.maxBytes, handler.backupCount), (log.MAX_BYTES, log.BACKUPS))

    def test_an_uncaught_exception_in_a_worker_thread_is_logged(self):
        log.setup("demo")

        def boom():
            raise RuntimeError("worker went down")
        with mock.patch("threading.__excepthook__"):                  # keep the test output clean
            t = threading.Thread(target=boom, name="demo-worker")
            t.start()
            t.join()
        self.assertIn("uncaught exception in thread demo-worker", self.text())
        self.assertIn("RuntimeError: worker went down", self.text())

    def test_an_uncaught_exception_in_the_main_thread_is_logged_then_shown(self):
        log.setup("demo")
        with mock.patch("sys.__excepthook__") as shown:
            try:
                raise ValueError("main went down")
            except ValueError:
                sys.excepthook(*sys.exc_info())
        self.assertIn("ValueError: main went down", self.text())
        shown.assert_called_once()

    def test_shutdown_restores_the_default_hooks(self):
        log.setup("demo")
        log.shutdown()
        self.assertIs(sys.excepthook, sys.__excepthook__)
        self.assertIs(threading.excepthook, threading.__excepthook__)


if __name__ == "__main__":
    unittest.main()
