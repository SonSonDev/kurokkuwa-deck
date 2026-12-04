"""Atomic replacement of a file."""
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kurokkuwa_core.atomic import write_atomic


class AtomicTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def mode(self, path):
        return stat.S_IMODE(path.stat().st_mode)

    def test_text_and_bytes_are_written_and_parents_created(self):
        write_atomic(self.dir / "a" / "b" / "t.txt", "été")
        write_atomic(self.dir / "r.bin", b"\x00\x01")
        self.assertEqual((self.dir / "a" / "b" / "t.txt").read_text(encoding="utf-8"), "été")
        self.assertEqual((self.dir / "r.bin").read_bytes(), b"\x00\x01")

    def test_an_existing_file_is_replaced_and_keeps_its_permissions(self):
        path = self.dir / "x.sh"
        path.write_text("old")
        path.chmod(0o755)
        write_atomic(path, "new")
        self.assertEqual((path.read_text(), self.mode(path)), ("new", 0o755))

    def test_a_new_file_is_readable_by_the_user_and_others(self):
        write_atomic(self.dir / "n.txt", "x")
        self.assertEqual(self.mode(self.dir / "n.txt"), 0o644)

    def test_a_private_file_is_only_for_its_owner_even_when_replaced(self):
        path = self.dir / "cookies.json"
        path.write_text("old")
        path.chmod(0o644)
        write_atomic(path, "secret", private=True)
        self.assertEqual(self.mode(path), 0o600)

    def test_a_failure_keeps_the_old_file_and_leaves_nothing_behind(self):
        path = self.dir / "a.txt"
        write_atomic(path, "old")
        with mock.patch("kurokkuwa_core.atomic.os.replace", side_effect=OSError("disk gone")):
            with self.assertRaises(OSError):
                write_atomic(path, "new")
        self.assertEqual(path.read_text(), "old")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.txt"])

    def test_fsync_is_only_asked_for_when_requested(self):
        with mock.patch("kurokkuwa_core.atomic.os.fsync") as sync:
            write_atomic(self.dir / "a", "x")
            sync.assert_not_called()
            write_atomic(self.dir / "b", "x", fsync=True)
            sync.assert_called_once()

    def test_no_temporary_file_is_left_after_a_success(self):
        write_atomic(self.dir / "a.txt", "1")
        write_atomic(self.dir / "a.txt", "2")
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), ["a.txt"])


if __name__ == "__main__":
    unittest.main()
