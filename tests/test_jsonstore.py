"""The atomic JSON files every setting and state file relies on."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kurokkuwa_core.jsonstore import read_json, write_json


class JsonStoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_what_is_written_is_read_back_with_accents_kept(self):
        path = self.dir / "a.json"
        write_json(path, {"nom": "été", "n": [1, 2]})
        self.assertEqual(read_json(path), {"nom": "été", "n": [1, 2]})
        self.assertIn("été", path.read_text(encoding="utf-8"))        # not escaped

    def test_missing_parent_folders_are_created(self):
        path = self.dir / "x" / "y" / "a.json"
        write_json(path, [1])
        self.assertEqual(read_json(path), [1])

    def test_a_missing_file_reads_as_none(self):
        self.assertIsNone(read_json(self.dir / "absent.json"))

    def test_an_unreadable_file_raises_instead_of_looking_empty(self):
        path = self.dir / "bad.json"
        path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(ValueError):
            read_json(path)

    def test_a_crash_while_writing_keeps_the_old_file_whole(self):
        path = self.dir / "a.json"
        write_json(path, {"v": 1})
        with mock.patch("kurokkuwa_core.atomic.os.replace", side_effect=OSError("disk gone")):
            with self.assertRaises(OSError):
                write_json(path, {"v": 2})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"v": 1})
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.json"])        # the temporary file did not survive

    def test_a_replaced_file_has_no_temporary_left_behind(self):
        path = self.dir / "a.json"
        write_json(path, {"v": 1})
        write_json(path, {"v": 2})
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.json"])


if __name__ == "__main__":
    unittest.main()
