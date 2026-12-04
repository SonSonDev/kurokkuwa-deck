import os
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_explorer import batch_rename as br
from kurokkuwa_explorer.trash import Trash
from kurokkuwa_explorer.undo import Step, UndoJournal


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name).resolve()

    def make(self, *names):
        for n in names:
            (self.r / n).write_text(n)
        return [self.r / n for n in names]


class NewNameTests(unittest.TestCase):
    def test_modes(self):
        self.assertEqual(br.new_name("numbering", "Trip-{n:03}", "a.jpg", 0), "Trip-001.jpg")          # extension kept
        self.assertEqual(br.new_name("numbering", "{name}_{n}{ext}", "a.jpg", 4), "a_5.jpg")
        self.assertEqual(br.new_name("numbering", "x{n:02}", "noext", 8), "x09")
        self.assertEqual(br.new_name("replace", "IMG=>Holiday", "IMG_1.jpg", 0), "Holiday_1.jpg")
        self.assertEqual(br.new_name("replace", "nothing here", "a.jpg", 0), "a.jpg")
        self.assertEqual(br.new_name("lower", "", "My FILE.JPG", 0), "my file.jpg")
        self.assertEqual(br.new_name("upper", "", "my file.JPG", 0), "MY FILE.jpg")
        self.assertEqual(br.new_name("title", "", "my big FILE.txt", 0), "My Big File.txt")
        self.assertEqual(br.new_name("numbering", "{date}", "a.txt", 0, 0.0)[:4], "1970")


class PlanTests(Tmp):
    def test_plan_and_problems(self):
        ps = self.make("a.txt", "b.txt", "c.txt")
        p = br.plan(ps, "numbering", "f{n}")
        self.assertEqual([n for _, n in p.pairs], ["f1.txt", "f2.txt", "f3.txt"])
        self.assertEqual(br.plan(ps, "numbering", "same").problem, "duplicate")
        self.assertEqual(br.plan(ps, "numbering", "a/{n}").problem, "invalid")
        self.assertEqual(br.plan(ps, "numbering", "").problem, "invalid")
        self.assertEqual(br.plan(ps, "lower", "").problem, "nothing")
        self.make("f1.txt")
        self.assertEqual(br.plan(ps, "numbering", "f{n}").problem, "taken")     # an outside item has that name

    def test_apply_handles_shifts_and_swaps(self):
        ps = self.make("1.txt", "2.txt", "3.txt")
        # shift: 1->2, 2->3, 3->4 would collide without the two-step rename
        p = br.Plan(tuple((self.r / f"{i}.txt", f"{i + 1}.txt") for i in (1, 2, 3)))
        done = br.apply(p)
        self.assertEqual(sorted(os.listdir(self.r)), ["2.txt", "3.txt", "4.txt"])
        self.assertEqual((self.r / "4.txt").read_text(), "3.txt")
        self.assertEqual(len(done), 3)

    def test_apply_rolls_back_on_failure(self):
        ps = self.make("a.txt", "b.txt")
        os.mkdir(self.r / "z")
        (self.r / "z" / "x").write_text("x")                                    # target "z" is a non-empty folder: rename onto it fails
        p = br.Plan(((ps[0], "ok.txt"), (ps[1], "z")))
        with self.assertRaises(OSError):
            br.apply(p)
        self.assertEqual(sorted(os.listdir(self.r)), ["a.txt", "b.txt", "z"])


class UndoTests(Tmp):
    def setUp(self):
        super().setUp()
        self.trash = Trash(self.r / "Trash", uid=1000)
        self.j = UndoJournal(3)

    def test_rename(self):
        (a,) = self.make("a.txt")
        new = a.rename(self.r / "b.txt")
        self.j.record(Step("rename", "a.txt", ((a, new),)))
        self.assertEqual(self.j.undo(self.trash)[1], "")
        self.assertTrue(a.exists() and not new.exists())

    def test_rename_refused_when_the_old_name_is_taken_or_the_item_is_gone(self):
        (a,) = self.make("a.txt")
        b = a.rename(self.r / "b.txt")
        self.make("a.txt")
        self.j.record(Step("rename", "a", ((a, b),)))
        self.assertEqual(self.j.undo(self.trash)[1], "taken")
        b.unlink()
        self.j.record(Step("rename", "a", ((a, b),)))
        self.assertEqual(self.j.undo(self.trash)[1], "gone")

    def test_move(self):
        (a,) = self.make("a.txt")
        (self.r / "d").mkdir()
        now = a.rename(self.r / "d" / "a.txt")
        self.j.record(Step("move", "a.txt", ((a, now),)))
        self.assertEqual(self.j.undo(self.trash)[1], "")
        self.assertTrue(a.exists() and not now.exists())

    def test_trash_and_restore(self):
        a, b = self.make("a.txt", "b.txt")
        entries = tuple(self.trash.trash(p) for p in (a, b))
        self.j.record(Step("trash", "2 items", entries=entries))
        self.assertFalse(a.exists())
        self.assertEqual(self.j.undo(self.trash)[1], "")
        self.assertTrue(a.exists() and b.exists())

    def test_trash_undo_when_one_was_emptied_from_the_trash(self):
        a, b = self.make("a.txt", "b.txt")
        entries = tuple(self.trash.trash(p) for p in (a, b))
        self.trash.purge(self.trash.entries()[0])
        self.j.record(Step("trash", "2", entries=entries))
        self.assertEqual(self.j.undo(self.trash)[1], "partial")

    def test_depth_and_order(self):
        for i in range(5):
            self.j.record(Step("rename", str(i)))
        self.assertEqual(len(self.j), 3)
        self.assertEqual(self.j.last.label, "4")
        self.assertEqual(UndoJournal().undo(self.trash), (None, "nothing"))


if __name__ == "__main__":
    unittest.main()
