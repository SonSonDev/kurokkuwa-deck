"""File operations and trash on temporary folders only (never on real user data)."""
import errno
import os
import stat
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from kurokkuwa_explorer import fileops
from kurokkuwa_explorer.fileops import (Answer, Conflict, Decision, OpResult, Progress, Transfer, delete_permanently, is_inside,
                                     make_dir, make_file, measure, rename, split_ext, unique_name, validate_name)
from kurokkuwa_explorer.trash import Trash

ASK_KEEP = lambda c: Answer(Decision.KEEP_BOTH)
FAIL_ASK = lambda c: (_ for _ in ()).throw(AssertionError(f"unexpected conflict on {c.dst.name}"))


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()
        self.src, self.dst = self.root / "src", self.root / "dst"
        self.src.mkdir()
        self.dst.mkdir()

    def write(self, path, data=b"data", mtime=None):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        if mtime:
            os.utime(path, (mtime, mtime))
        return path

    def tree(self, base):
        return sorted(str(p.relative_to(base)) for p in Path(base).rglob("*"))


class NameTests(unittest.TestCase):
    def test_validate_name(self):
        for ok in ("a", "my file.txt", ".hidden", "é à", "x" * 255):
            self.assertIsNone(validate_name(ok), ok)
        for bad in ("", "  ", ".", "..", "a/b", "a\0b", "x" * 256, "é" * 128):
            self.assertIsNotNone(validate_name(bad), repr(bad))

    def test_split_ext(self):
        self.assertEqual(split_ext("photo.jpg"), ("photo", ".jpg"))
        self.assertEqual(split_ext("backup.tar.gz"), ("backup", ".tar.gz"))
        self.assertEqual(split_ext(".bashrc"), (".bashrc", ""))
        self.assertEqual(split_ext("noext"), ("noext", ""))

    def test_unique_name(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            self.assertEqual(unique_name(d, "a.txt"), d / "a.txt")
            (d / "a.txt").write_text("x")
            self.assertEqual(unique_name(d, "a.txt"), d / "a (1).txt")
            (d / "a (1).txt").write_text("x")
            self.assertEqual(unique_name(d, "a.txt"), d / "a (2).txt")
            (d / "b.tar.gz").write_text("x")
            self.assertEqual(unique_name(d, "b.tar.gz"), d / "b (1).tar.gz")
            os.symlink(d / "nowhere", d / "link")          # a dangling link still holds the name
            self.assertEqual(unique_name(d, "link"), d / "link (1)")


class SimpleOpsTests(Tmp):
    def test_rename_make_and_refuse_to_overwrite(self):
        f = self.write(self.src / "a.txt")
        self.write(self.src / "b.txt")
        self.assertEqual(rename(f, "c.txt"), self.src / "c.txt")
        self.assertEqual(rename(self.src / "c.txt", "c.txt"), self.src / "c.txt")
        with self.assertRaises(FileExistsError):
            rename(self.src / "c.txt", "b.txt")
        self.assertTrue((self.src / "c.txt").exists() and (self.src / "b.txt").exists())
        for bad in ("a/b", "", ".."):
            with self.assertRaises(ValueError):
                rename(self.src / "c.txt", bad)
        d = make_dir(self.src, "new")
        self.assertTrue(d.is_dir())
        with self.assertRaises(FileExistsError):
            make_dir(self.src, "new")
        self.assertEqual(make_file(self.src, "empty.txt").stat().st_size, 0)
        with self.assertRaises(FileExistsError):
            make_file(self.src, "empty.txt")
        with self.assertRaises(ValueError):
            make_file(self.src, "a/b")

    def test_rename_only_the_case_of_a_name(self):
        f = self.write(self.src / "photo.jpg")
        self.assertEqual(rename(f, "Photo.jpg"), self.src / "Photo.jpg")
        self.assertIn("Photo.jpg", os.listdir(self.src))

    def test_measure_and_inside(self):
        self.write(self.src / "a", b"12345")
        self.write(self.src / "sub" / "b", b"123")
        os.symlink(self.src / "a", self.src / "link")
        self.assertEqual(measure([self.src]), (8, 3))
        self.assertTrue(is_inside(self.src / "sub", self.src))
        self.assertTrue(is_inside(self.src, self.src))
        self.assertFalse(is_inside(self.dst, self.src))
        os.symlink(self.src, self.dst / "alias")
        self.assertTrue(is_inside(self.dst / "alias" / "sub", self.src))   # through a link

    def test_delete_permanently(self):
        self.write(self.src / "a")
        self.write(self.src / "d" / "x")
        os.symlink(self.dst, self.src / "link")
        res = delete_permanently([self.src / "a", self.src / "d", self.src / "link", self.src / "ghost"])
        self.assertEqual(len(res.done), 3)
        self.assertEqual(len(res.failed), 1)
        self.assertEqual(os.listdir(self.src), [])
        self.assertTrue(self.dst.exists())                  # the target of a link is never touched

    def test_delete_can_be_cancelled(self):
        self.write(self.src / "a")
        ev = threading.Event()
        ev.set()
        res = delete_permanently([self.src / "a"], ev)
        self.assertTrue(res.cancelled)
        self.assertTrue((self.src / "a").exists())


class CopyTests(Tmp):
    def run_copy(self, sources, ask=FAIL_ASK, **kw):
        return Transfer("copy", sources, self.dst, ask=ask, **kw).run()

    def test_copy_a_file_keeps_content_and_times(self):
        f = self.write(self.src / "a.txt", b"hello", mtime=1_700_000_000)
        res = self.run_copy([f])
        self.assertTrue(res.ok)
        self.assertEqual((self.dst / "a.txt").read_bytes(), b"hello")
        self.assertEqual(int((self.dst / "a.txt").stat().st_mtime), 1_700_000_000)
        self.assertEqual(res.done, [(f, self.dst / "a.txt")])
        self.assertTrue(f.exists())

    def test_copy_a_tree_with_links_and_empty_folders(self):
        self.write(self.src / "t" / "a.txt", b"A")
        self.write(self.src / "t" / "deep" / "b.bin", b"B" * 3_000_000)    # more than one chunk
        (self.src / "t" / "empty").mkdir()
        os.symlink("a.txt", self.src / "t" / "link")
        res = self.run_copy([self.src / "t"])
        self.assertTrue(res.ok, res.failed)
        self.assertEqual(self.tree(self.dst / "t"), ["a.txt", "deep", "deep/b.bin", "empty", "link"])
        self.assertEqual(os.readlink(self.dst / "t" / "link"), "a.txt")     # a link stays a link
        self.assertEqual((self.dst / "t" / "deep" / "b.bin").read_bytes(), b"B" * 3_000_000)

    def test_no_temporary_file_is_left_and_the_name_never_holds_a_partial_copy(self):
        f = self.write(self.src / "big", b"x" * 5_000_000)
        seen = []
        def spy(p: Progress):
            seen.append((p.done_files, sorted(os.listdir(self.dst))))
        self.run_copy([f], progress=spy, report_interval=0)
        self.assertEqual(os.listdir(self.dst), ["big"])
        self.assertTrue(any(names == [".big.kurokkuwa-part"] for _, names in seen), "written under a temporary name")
        self.assertFalse(any("big" in names for done, names in seen if done == 0), "the real name appears only when the copy is complete")

    def test_a_cancel_removes_the_partial_file(self):
        f = self.write(self.src / "big", b"x" * 6_000_000)
        ev = threading.Event()
        res = self.run_copy([f], cancel=ev, progress=lambda p: ev.set() if p.done_bytes else None, report_interval=0)
        self.assertTrue(res.cancelled)
        self.assertEqual(os.listdir(self.dst), [])
        self.assertTrue(f.exists())

    def test_a_conflict_is_asked_never_silently_overwritten(self):
        a = self.write(self.src / "a.txt", b"new")
        self.write(self.dst / "a.txt", b"old")
        seen = []
        def ask(c: Conflict):
            seen.append(c)
            return Answer(Decision.SKIP)
        res = self.run_copy([a], ask=ask)
        self.assertEqual((self.dst / "a.txt").read_bytes(), b"old")
        self.assertEqual(len(seen), 1)
        self.assertEqual(res.skipped[0][0], a)
        self.assertEqual(seen[0].allowed, (Decision.REPLACE, Decision.KEEP_BOTH, Decision.SKIP, Decision.CANCEL))

    def test_replace_and_keep_both(self):
        a = self.write(self.src / "a.txt", b"new")
        self.write(self.dst / "a.txt", b"old")
        self.run_copy([a], ask=lambda c: Answer(Decision.REPLACE))
        self.assertEqual((self.dst / "a.txt").read_bytes(), b"new")
        self.write(self.src / "a.txt", b"third")
        res = self.run_copy([a], ask=ASK_KEEP)
        self.assertEqual((self.dst / "a (1).txt").read_bytes(), b"third")
        self.assertEqual((self.dst / "a.txt").read_bytes(), b"new")
        self.assertEqual(res.done[0][1], self.dst / "a (1).txt")

    def test_remember_applies_to_the_next_conflicts_only_when_allowed(self):
        files = [self.write(self.src / f"f{i}", b"new") for i in range(3)]
        for i in range(3):
            self.write(self.dst / f"f{i}", b"old")
        calls = []
        def ask(c):
            calls.append(c.dst.name)
            return Answer(Decision.KEEP_BOTH, remember=True)
        res = self.run_copy(files, ask=ask)
        self.assertEqual(calls, ["f0"])
        self.assertEqual(sorted(os.listdir(self.dst)), ["f0", "f0 (1)", "f1", "f1 (1)", "f2", "f2 (1)"])
        self.assertEqual(len(res.done), 3)

    def test_cancel_in_a_conflict_stops_everything(self):
        files = [self.write(self.src / f"f{i}", b"x") for i in range(3)]
        self.write(self.dst / "f1", b"old")
        res = self.run_copy(files, ask=lambda c: Answer(Decision.CANCEL))
        self.assertTrue(res.cancelled)
        self.assertEqual(sorted(os.listdir(self.dst)), ["f0", "f1"])        # f0 was done before, f2 never started

    def test_an_answer_that_is_not_allowed_is_refused(self):
        self.write(self.src / "d" / "x")
        self.write(self.dst / "d", b"a file in the way")
        with self.assertRaises(ValueError):
            self.run_copy([self.src / "d"], ask=lambda c: Answer(Decision.REPLACE))

    def test_a_folder_in_a_folder_can_be_merged(self):
        self.write(self.src / "d" / "same.txt", b"new")
        self.write(self.src / "d" / "only-src.txt", b"s")
        self.write(self.dst / "d" / "same.txt", b"old")
        self.write(self.dst / "d" / "only-dst.txt", b"d")
        answers = []
        def ask(c):
            answers.append(c.dst.name)
            return Answer(Decision.MERGE) if c.src_is_dir else Answer(Decision.KEEP_BOTH)
        res = self.run_copy([self.src / "d"], ask=ask)
        self.assertEqual(answers, ["d", "same.txt"])
        self.assertEqual(self.tree(self.dst / "d"), ["only-dst.txt", "only-src.txt", "same (1).txt", "same.txt"])
        self.assertEqual((self.dst / "d" / "same.txt").read_bytes(), b"old")
        self.assertTrue(res.ok)

    def test_copying_next_to_the_original_picks_a_free_name_without_asking(self):
        f = self.write(self.src / "a.txt")
        res = Transfer("copy", [f], self.src, ask=FAIL_ASK).run()
        self.assertEqual(sorted(os.listdir(self.src)), ["a (1).txt", "a.txt"])
        self.assertTrue(res.ok)

    def test_a_folder_cannot_go_inside_itself(self):
        self.write(self.src / "d" / "x")
        res = Transfer("copy", [self.src / "d"], self.src / "d", ask=FAIL_ASK).run()
        self.assertEqual(len(res.failed), 1)
        res = Transfer("copy", [self.src], self.src / "d", ask=FAIL_ASK).run()
        self.assertEqual(len(res.failed), 1)
        self.assertEqual(self.tree(self.src), ["d", "d/x"])

    def test_errors_are_values_and_do_not_stop_the_others(self):
        good = self.write(self.src / "good")
        gone = self.src / "gone"
        unreadable = self.write(self.src / "locked")
        res = self.run_copy([gone, good, unreadable])
        self.assertEqual(res.failed[0][0], gone)
        self.assertTrue((self.dst / "good").exists())
        if os.geteuid() != 0:
            os.chmod(unreadable, 0)
            self.addCleanup(lambda: os.chmod(unreadable, 0o644))
            (self.dst / "locked").unlink()
            res = self.run_copy([unreadable])
            self.assertEqual(len(res.failed), 1)
            self.assertEqual(os.listdir(self.dst).count("locked"), 0)
            self.assertFalse([n for n in os.listdir(self.dst) if n.endswith(".kurokkuwa-part")])

    def test_special_files_are_skipped_not_copied(self):
        os.mkfifo(self.src / "pipe")
        res = self.run_copy([self.src / "pipe"])
        self.assertEqual(len(res.skipped), 1)
        self.assertEqual(os.listdir(self.dst), [])

    def test_destination_must_be_a_folder(self):
        f = self.write(self.src / "a")
        res = Transfer("copy", [f], self.src / "a", ask=FAIL_ASK).run()
        self.assertEqual(len(res.failed), 1)

    def test_progress_reports_totals_and_ends_done(self):
        self.write(self.src / "a", b"x" * 2_500_000)
        self.write(self.src / "b", b"y" * 100)
        last = []
        self.run_copy([self.src / "a", self.src / "b"], progress=lambda p: last.append((p.total_bytes, p.total_files, p.done_bytes, p.done_files, p.phase)))
        self.assertEqual(last[0][:2], (2_500_100, 2))
        self.assertEqual(last[-1], (2_500_100, 2, 2_500_100, 2, "done"))

    def test_full_verification_catches_a_corrupted_copy(self):
        f = self.write(self.src / "a", b"x" * 1000)
        real = fileops.shutil.copystat
        def corrupt(src, dst, **kw):
            with open(dst, "r+b") as fh:       # flips a byte after the copy, before the verification
                fh.write(b"Z")
            return real(src, dst, **kw)
        with mock.patch.object(fileops.shutil, "copystat", corrupt):
            res = Transfer("copy", [f], self.dst, ask=FAIL_ASK, verify="full").run()
        self.assertEqual(len(res.failed), 1)
        self.assertEqual(os.listdir(self.dst), [])
        with mock.patch.object(fileops.shutil, "copystat", corrupt):   # size-only check cannot see it: documented limit
            res = Transfer("copy", [f], self.dst, ask=FAIL_ASK, verify="size").run()
        self.assertTrue(res.ok)


class MoveTests(Tmp):
    def move(self, sources, ask=FAIL_ASK, **kw):
        return Transfer("move", sources, self.dst, ask=ask, **kw).run()

    def test_move_on_the_same_volume_renames(self):
        f = self.write(self.src / "a.txt", b"x")
        inode = f.stat().st_ino
        res = self.move([f])
        self.assertTrue(res.ok)
        self.assertFalse(f.exists())
        self.assertEqual((self.dst / "a.txt").stat().st_ino, inode)

    def test_move_a_tree(self):
        self.write(self.src / "t" / "a")
        self.write(self.src / "t" / "s" / "b")
        res = self.move([self.src / "t"])
        self.assertTrue(res.ok)
        self.assertEqual(self.tree(self.dst), ["t", "t/a", "t/s", "t/s/b"])
        self.assertFalse((self.src / "t").exists())

    def test_moving_into_the_same_folder_does_nothing(self):
        f = self.write(self.src / "a")
        res = Transfer("move", [f], self.src, ask=FAIL_ASK).run()
        self.assertEqual((len(res.skipped), len(res.done)), (1, 0))
        self.assertTrue(f.exists())

    def cross_volume(self):
        """Makes `os.rename` fail like a rename between two filesystems."""
        real = os.rename
        def rename_across(a, b, *args, **kw):
            if str(a).startswith(str(self.src)) and str(b).startswith(str(self.dst)):
                raise OSError(errno.EXDEV, "Invalid cross-device link")
            return real(a, b, *args, **kw)
        return mock.patch("os.rename", rename_across)

    def test_across_volumes_a_move_copies_verifies_then_deletes(self):
        f = self.write(self.src / "a.bin", b"payload" * 10000)
        with self.cross_volume():
            res = self.move([f], verify="full")
        self.assertTrue(res.ok)
        self.assertEqual((self.dst / "a.bin").read_bytes(), b"payload" * 10000)
        self.assertFalse(f.exists())

    def test_across_volumes_a_failed_verification_keeps_the_source(self):
        f = self.write(self.src / "a.bin", b"x" * 1000)
        real = fileops.shutil.copystat
        def corrupt(src, dst, **kw):
            with open(dst, "r+b") as fh:
                fh.write(b"Z")
            return real(src, dst, **kw)
        with self.cross_volume(), mock.patch.object(fileops.shutil, "copystat", corrupt):
            res = self.move([f], verify="full")
        self.assertEqual(len(res.failed), 1)
        self.assertEqual(f.read_bytes(), b"x" * 1000)       # the original is intact
        self.assertEqual(os.listdir(self.dst), [])

    def test_across_volumes_a_folder_is_removed_only_when_everything_moved(self):
        self.write(self.src / "t" / "ok")
        self.write(self.src / "t" / "bad")
        self.write(self.dst / "t" / "bad", b"in the way")
        def ask(c):
            return Answer(Decision.MERGE) if c.src_is_dir else Answer(Decision.SKIP)
        with self.cross_volume():
            res = self.move([self.src / "t"], ask=ask)
        self.assertEqual(len(res.skipped), 1)
        self.assertTrue((self.dst / "t" / "ok").exists())
        self.assertTrue((self.src / "t" / "bad").exists())          # skipped: still at the source
        self.assertTrue((self.src / "t").exists())

    def test_replace_on_move_is_atomic_and_removes_the_source(self):
        f = self.write(self.src / "a", b"new")
        self.write(self.dst / "a", b"old")
        res = self.move([f], ask=lambda c: Answer(Decision.REPLACE))
        self.assertTrue(res.ok)
        self.assertEqual((self.dst / "a").read_bytes(), b"new")
        self.assertFalse(f.exists())

    def test_links_are_moved_as_links(self):
        os.symlink("target", self.src / "l")
        res = self.move([self.src / "l"])
        self.assertTrue(res.ok)
        self.assertEqual(os.readlink(self.dst / "l"), "target")
        self.assertFalse(os.path.lexists(self.src / "l"))


class TrashTests(Tmp):
    def setUp(self):
        super().setUp()
        self.trash = Trash(self.root / "Trash", uid=1000)

    def test_trash_and_info_file(self):
        f = self.write(self.src / "my file.txt", b"hi")
        e = self.trash.trash(f, now=1_700_000_000)
        self.assertFalse(f.exists())
        self.assertEqual((self.root / "Trash" / "files" / "my file.txt").read_bytes(), b"hi")
        info = (self.root / "Trash" / "info" / "my file.txt.trashinfo").read_text()
        self.assertTrue(info.startswith("[Trash Info]\nPath="))
        self.assertIn("my%20file.txt", info)                       # percent-encoded as the spec asks
        self.assertIn("DeletionDate=2023-11-14T", info)
        self.assertEqual((e.original, e.size, e.is_dir), (f, 2, False))
        self.assertEqual(oct(os.stat(self.root / "Trash").st_mode & 0o777), "0o700")

    def test_same_names_do_not_collide(self):
        for i in range(3):
            self.trash.trash(self.write(self.src / "a.txt", f"v{i}".encode()))
        self.assertEqual(sorted(os.listdir(self.root / "Trash" / "files")), ["a (1).txt", "a (2).txt", "a.txt"])
        self.assertEqual(len(self.trash.entries()), 3)

    def test_trash_a_folder_and_a_dangling_link(self):
        self.write(self.src / "d" / "x", b"12345")
        os.symlink("nowhere", self.src / "dangling")
        d = self.trash.trash(self.src / "d")
        self.trash.trash(self.src / "dangling")
        self.assertTrue(d.is_dir and d.size == 5)
        self.assertEqual(sorted(e.name for e in self.trash.entries()), ["d", "dangling"])

    def test_listing_orders_recent_first_and_skips_orphans(self):
        self.trash.trash(self.write(self.src / "old"), now=1_000_000_000)
        self.trash.trash(self.write(self.src / "new"), now=1_700_000_000)
        (self.root / "Trash" / "info" / "orphan.trashinfo").write_text("[Trash Info]\nPath=/x\nDeletionDate=2020-01-01T00:00:00\n")
        (self.root / "Trash" / "info" / "broken.trashinfo").write_text("garbage")
        self.write(self.root / "Trash" / "files" / "broken", b"x")
        self.assertEqual([e.name for e in self.trash.entries()], ["new", "old"])

    def test_restore_puts_it_back_and_never_overwrites(self):
        f = self.write(self.src / "a.txt", b"original")
        e = self.trash.trash(f)
        self.write(self.src / "a.txt", b"someone made a new one")
        back = self.trash.restore(e)
        self.assertEqual(back, self.src / "a (1).txt")
        self.assertEqual(back.read_bytes(), b"original")
        self.assertEqual((self.src / "a.txt").read_bytes(), b"someone made a new one")
        self.assertEqual(self.trash.entries(), [])
        self.assertEqual(os.listdir(self.root / "Trash" / "info"), [])

    def test_restore_recreates_a_missing_folder(self):
        f = self.write(self.src / "deep" / "er" / "a.txt")
        e = self.trash.trash(f)
        delete_permanently([self.src / "deep"])
        self.assertEqual(self.trash.restore(e), self.src / "deep" / "er" / "a.txt")

    def test_purge_and_empty(self):
        a = self.trash.trash(self.write(self.src / "a"))
        self.trash.trash(self.write(self.src / "d" / "x"))
        self.trash.purge(a)
        self.assertEqual([e.name for e in self.trash.entries()], ["x"])
        res = self.trash.empty()
        self.assertTrue(res.ok)
        self.assertEqual((os.listdir(self.root / "Trash" / "files"), os.listdir(self.root / "Trash" / "info")), ([], []))

    def test_trashing_something_that_does_not_exist(self):
        with self.assertRaises(FileNotFoundError):
            self.trash.trash(self.src / "ghost")
        self.assertFalse((self.root / "Trash" / "info").exists() and os.listdir(self.root / "Trash" / "info"))

    def test_across_volumes_the_item_is_copied_into_the_trash_then_removed(self):
        f = self.write(self.src / "big.bin", b"z" * 4000)
        real = os.rename
        def rename_across(a, b, *args, **kw):
            if str(a) == str(f):
                raise OSError(errno.EXDEV, "cross-device")
            return real(a, b, *args, **kw)
        with mock.patch("os.rename", rename_across):
            e = self.trash.trash(f)
        self.assertFalse(f.exists())
        self.assertEqual(e.path.read_bytes(), b"z" * 4000)

    def test_a_failure_leaves_no_orphan_info_file(self):
        f = self.write(self.src / "a")
        with mock.patch("os.rename", side_effect=OSError(errno.EPERM, "nope")), mock.patch("kurokkuwa_explorer.trash.Transfer") as T:
            T.return_value.run.return_value = OpResult(failed=[(f, "nope")])
            with self.assertRaises(OSError):
                self.trash.trash(f)
        self.assertEqual(os.listdir(self.root / "Trash" / "info"), [])
        self.assertTrue(f.exists())

    def test_volume_trashes_are_listed(self):
        vol = self.root / "usb"
        (vol / ".Trash-1000" / "info").mkdir(parents=True)
        (vol / ".Trash-1000" / "files").mkdir()
        self.write(vol / ".Trash-1000" / "files" / "x.txt", b"abc")
        (vol / ".Trash-1000" / "info" / "x.txt.trashinfo").write_text("[Trash Info]\nPath=docs/x.txt\nDeletionDate=2024-01-02T03:04:05\n")
        t = Trash(self.root / "Trash", uid=1000, volumes=lambda: [vol])
        [e] = t.entries()
        self.assertEqual((e.name, e.original, e.size), ("x.txt", vol / "docs" / "x.txt", 3))   # relative paths are from the volume
        self.assertEqual(t.restore(e), vol / "docs" / "x.txt")


if __name__ == "__main__":
    unittest.main()
