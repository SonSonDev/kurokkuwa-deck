"""The pick protocol shared by the media apps and the explorer: request, command line, result file, child state."""
import json
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media.pick import EXIT_CANCELLED, EXIT_CHOSEN, PickProcess, PickRequest, command, read_result, write_result


class FakeChild:
    def __init__(self, code=None):
        self.code, self.terminated = code, False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True


class RequestTests(unittest.TestCase):
    def test_what_may_be_chosen(self):
        files = PickRequest(kind="comic")
        self.assertTrue(files.accepts("comic", False))
        self.assertFalse(files.accepts("image", False))
        self.assertFalse(files.accepts("comic", True))              # a folder is not a comic
        self.assertTrue(PickRequest().accepts("anything", False))   # no kind: any file
        folders = PickRequest(dirs=True)
        self.assertTrue(folders.accepts("other", True))
        self.assertFalse(folders.accepts("comic", False))

    def test_an_unknown_kind_is_refused(self):
        with self.assertRaises(ValueError):
            PickRequest(kind="books")

    def test_the_command_line(self):
        self.assertEqual(command(PickRequest(), "/r.json", ["kurokkuwa"]), ["kurokkuwa", "--pick", "--result", "/r.json"])
        full = command(PickRequest("image", True, True, "/start"), "/r.json", ["kurokkuwa"])
        self.assertEqual(full, ["kurokkuwa", "--pick", "--result", "/r.json", "--kind", "image", "--multiple", "--dirs", "--start", "/start"])
        self.assertIn("kurokkuwa_explorer", command(PickRequest(), "/r.json"))                  # by default: this interpreter, the explorer


class ResultFileTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name)

    def test_round_trip_with_accents_and_no_leftovers(self):
        f = self.r / "deep" / "result.json"
        write_result(f, ["/a/é.cbz", "/b/c d.cbz"])
        self.assertEqual(read_result(f), ["/a/é.cbz", "/b/c d.cbz"])
        self.assertEqual([p.name for p in f.parent.iterdir()], ["result.json"])                # the temporary file is gone

    def test_a_missing_or_damaged_result_is_none(self):
        self.assertIsNone(read_result(self.r / "none.json"))
        for text in ("{oops", "[]", '{"paths": 3}', '{"other": []}'):
            (self.r / "bad.json").write_text(text)
            self.assertIsNone(read_result(self.r / "bad.json"), text)
        (self.r / "mixed.json").write_text(json.dumps({"paths": ["/a", 3, None, "/b"]}))
        self.assertEqual(read_result(self.r / "mixed.json"), ["/a", "/b"])                    # odd entries are dropped


class ProcessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name)
        self.child = FakeChild()
        self.started = []

    def start(self, **kw):
        def popen(cmd, **k):
            self.started.append(cmd)
            return self.child
        return PickProcess(PickRequest("comic"), self.r / "result.json", popen=popen, executable=["kurokkuwa"], **kw)

    def test_waiting_then_chosen_with_the_paths(self):
        p = self.start()
        self.assertEqual(p.poll(), "waiting")
        self.assertEqual(self.started[0][:4], ["kurokkuwa", "--pick", "--result", str(self.r / "result.json")])
        write_result(self.r / "result.json", ["/a.cbz"])
        self.child.code = EXIT_CHOSEN
        self.assertEqual((p.poll(), p.paths), ("chosen", ["/a.cbz"]))
        self.assertEqual(p.poll(), "chosen")                                                  # stays settled

    def test_cancelled(self):
        p = self.start()
        self.child.code = EXIT_CANCELLED
        self.assertEqual((p.poll(), p.paths), ("cancelled", []))

    def test_a_crash_or_a_chosen_exit_without_a_result_is_a_failure(self):
        p = self.start()
        self.child.code = -11
        self.assertEqual(p.poll(), "failed")
        self.child = FakeChild(EXIT_CHOSEN)
        self.assertEqual(self.start().poll(), "failed")                                       # said "chosen" but wrote nothing

    def test_closing_the_app_closes_the_explorer(self):
        p = self.start()
        p.cancel()
        self.assertTrue(self.child.terminated)
        self.assertEqual(p.poll(), "cancelled")

    def test_an_owned_result_folder_is_removed_afterwards(self):
        p = PickProcess(PickRequest(), popen=lambda cmd, **k: self.child, executable=["kurokkuwa"])
        folder = p.result.parent
        write_result(p.result, ["/a"])
        self.child.code = EXIT_CHOSEN
        p.poll()
        self.assertFalse(folder.exists())


if __name__ == "__main__":
    unittest.main()
