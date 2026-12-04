import os
import tempfile
import threading
import unittest
from pathlib import Path

from kurokkuwa_explorer import duplicates as dup


class DupCase(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)

    def make(self, name, data, mtime=None):
        p = self.r / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
        if mtime:
            os.utime(p, (mtime, mtime))
        return str(p)

    def scan(self, **kw):
        return dup.find_duplicates([str(self.r)], **kw)


class FindTests(DupCase):
    def test_groups_identical_files_only(self):
        a = self.make("a.txt", "same content", 1000)
        b = self.make("sub/b.txt", "same content", 2000)
        self.make("c.txt", "diff content!")                  # same size, different content
        self.make("d.txt", "other")
        s = self.scan()
        self.assertEqual([g.paths for g in s.groups], [(a, b)])           # oldest first
        self.assertEqual((s.groups[0].size, s.groups[0].wasted, s.wasted), (12, 12, 12))

    def test_same_size_and_same_ends_but_different_middle_are_told_apart(self):
        big = dup.BLOCK * 4
        x = b"A" * big
        y = bytearray(x)
        y[big // 2] = ord("B")                               # differs only in the middle: the partial hash cannot see it
        self.make("x.bin", x)
        self.make("y.bin", bytes(y))
        self.make("z.bin", x)
        s = self.scan()
        self.assertEqual([sorted(os.path.basename(p) for p in g.paths) for g in s.groups], [["x.bin", "z.bin"]])

    def test_empty_files_and_hard_links_and_links_are_not_duplicates(self):
        self.make("e1", b"")
        self.make("e2", b"")
        orig = self.make("h1", "linked")
        os.link(orig, self.r / "h2")
        os.symlink(orig, self.r / "s1")
        self.assertEqual(self.scan().groups, [])
        self.assertEqual(len(self.scan(min_size=0).groups), 1)           # the two empty files, when asked

    def test_hidden_and_excluded_folders(self):
        self.make(".hid/a", "dupe")
        self.make("vis/a", "dupe")
        self.make("skip/a", "dupe")
        self.assertEqual(self.scan(is_excluded=lambda p: p.endswith("skip")).groups, [])           # one visible copy only
        s = self.scan(include_hidden=True, is_excluded=lambda p: p.endswith("skip"))
        self.assertEqual(len(s.groups[0].paths), 2)

    def test_biggest_waste_first(self):
        for n in ("a1", "a2"):
            self.make(n, "x" * 10)
        for n in ("b1", "b2", "b3"):
            self.make(n, "y" * 500)
        s = self.scan()
        self.assertEqual([g.size for g in s.groups], [500, 10])

    def test_cancel_and_progress(self):
        for i in range(20):
            self.make(f"f{i}", "dupe")
        flag = threading.Event()
        flag.set()
        self.assertTrue(self.scan(cancel=flag).cancelled)
        seen = []
        self.scan(progress=lambda phase, n: seen.append(phase))
        self.assertIn("listing", seen)
        self.assertIn("comparing", seen)

    def test_unreadable_files_are_counted(self):
        if os.geteuid() == 0:
            self.skipTest("root reads everything")
        a = self.make("a", "secret")
        self.make("b", "secret")
        os.chmod(a, 0)
        self.addCleanup(os.chmod, a, 0o644)
        s = self.scan()
        self.assertEqual((s.groups, s.skipped), ([], 1))

    def test_a_missing_root(self):
        s = dup.find_duplicates([str(self.r / "nowhere")])
        self.assertEqual((s.groups, s.skipped), ([], 1))


class PickTests(DupCase):
    def test_rules(self):
        g = dup.Group(5, ("/old", "/mid", "/new"))
        self.assertEqual(dup.pick_to_remove(g, "oldest"), ["/mid", "/new"])
        self.assertEqual(dup.pick_to_remove(g, "newest"), ["/old", "/mid"])
        self.assertEqual(dup.pick_to_remove(g, "first"), ["/old", "/new"])        # alphabetical: /mid is first
        self.assertEqual(dup.pick_to_remove(g, "/new"), ["/old", "/mid"])


if __name__ == "__main__":
    unittest.main()
