"""The background worker shared by the network apps."""
import threading
import time
import unittest

from kurokkuwa_core.worker import Worker


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.worker = Worker("test-worker")
        self.addCleanup(self.worker.stop, True)

    def drain(self, timeout=2.0):
        end = time.monotonic() + timeout
        while self.worker.pending and time.monotonic() < end:
            self.worker.poll()
            time.sleep(0.005)

    def test_a_result_comes_back_through_poll_on_the_calling_thread(self):
        got = []
        self.worker.submit(lambda: threading.current_thread().name, lambda v, e: got.append((v, e, threading.current_thread().name)))
        self.drain()
        self.assertEqual(got, [("test-worker", None, threading.current_thread().name)])

    def test_nothing_runs_until_poll_is_called(self):
        got = []
        self.worker.submit(lambda: 1, lambda v, e: got.append(v))
        time.sleep(0.1)
        self.assertEqual(got, [])
        self.assertEqual(self.worker.pending, 1)
        self.drain()
        self.assertEqual((got, self.worker.pending), ([1], 0))

    def test_poll_says_whether_a_callback_ran(self):
        self.assertFalse(self.worker.poll())
        self.worker.submit(lambda: 1, lambda v, e: None)
        end = time.monotonic() + 2
        ran = False
        while not ran and time.monotonic() < end:
            ran = self.worker.poll()
            time.sleep(0.005)
        self.assertTrue(ran)

    def test_an_error_goes_to_the_callback_and_the_worker_keeps_going(self):
        got = []

        def boom():
            raise ValueError("bad")
        self.worker.submit(boom, lambda v, e: got.append(("first", v, repr(e))))
        self.worker.submit(lambda: "fine", lambda v, e: got.append(("second", v, e)))
        self.drain()
        self.assertEqual(got, [("first", None, "ValueError('bad')"), ("second", "fine", None)])

    def test_jobs_run_in_the_order_they_were_submitted(self):
        got = []
        for i in range(20):
            self.worker.submit(lambda i=i: i, lambda v, e: got.append(v))
        self.drain()
        self.assertEqual(got, list(range(20)))

    def test_stop_with_join_waits_for_the_running_job(self):
        started, finished = threading.Event(), []

        def slow():
            started.set()
            time.sleep(0.2)
            finished.append(True)
        self.worker.submit(slow, lambda v, e: None)
        started.wait(2)
        self.worker.stop(join=True)
        self.assertEqual(finished, [True])


if __name__ == "__main__":
    unittest.main()
