"""The tag checklist of Comics: tags written in the archives, the namespace filter, one-line new tags."""
import tempfile
import unittest
import zipfile
from pathlib import Path

from kurokkuwa_comics.tagpicker import TagPicker
from kurokkuwa_media import comics, tagging


def cbz(folder: Path, name: str, tags: str) -> str:
    path = folder / name
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("ComicInfo.xml", f"<ComicInfo><Tags>{tags}</Tags></ComicInfo>")
        z.writestr("1.jpg", b"x")
    return str(path)


class FakeCatalogue:
    library = None

    def colours(self):
        return {}

    def __init__(self, used):
        self.used, self.done = dict(used), {}

    def tags_of(self, path):
        return self.done.get(path, [])

    def tag(self, paths, add, remove=()):
        for p in paths:
            now = [t for t in self.done.get(p, []) if t not in remove]
            self.done[p] = now + [t for t in add if t not in now]

    def tag_rows(self):
        groups: dict[str, list] = {}
        for name, n in self.used.items():
            groups.setdefault(tagging.split_tag(name)[0], []).append((name, n))
        return [tagging.NamespaceRow(space, tuple(items), sum(n for _, n in items)) for space, items in groups.items()]


class Host:
    def __init__(self):
        self.toasts = []

    def push(self, layer):
        self.layer = layer

    def toast(self, text):
        self.toasts.append(text)


class Reading(unittest.TestCase):
    def test_the_tags_of_an_archive_are_spelled_as_the_library_spells_them(self):
        with tempfile.TemporaryDirectory() as d:
            path = cbz(Path(d), "a.cbz", "artist:Mimo, female:big breasts, ,artist:Mimo")
            self.assertEqual(comics.file_tags(path), ["artist:Mimo", "female:big-breasts"])
            (Path(d) / "b.cbz").write_bytes(b"not a zip")
            self.assertEqual(comics.file_tags(Path(d) / "b.cbz"), [])
            self.assertEqual(comics.file_tags(Path(d) / "missing.cbz"), [])


class Picking(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.path = cbz(Path(t.name), "a.cbz", "artist:zed, female:glasses, language:english")
        self.cat = FakeCatalogue({"artist:ann": 5, "artist:bob": 9, "holiday": 2})
        self.changes = 0
        self.picker = TagPicker(self.cat, [self.path], Host(), self.bump)

    def bump(self):
        self.changes += 1

    def labels(self):
        return [(r.label, r.hint) for r in self.picker.rows()]

    def test_the_tags_of_the_file_come_first_after_a_row_that_takes_them_all(self):
        rows = self.labels()
        self.assertEqual(rows[0], ("Add the tags of the file", "3"))
        self.assertEqual(rows[1:4], [("artist:zed", "in the file"), ("female:glasses", "in the file"), ("language:english", "in the file")])
        self.assertEqual([n for n, _ in rows[4:]], ["artist:bob", "artist:ann", "holiday", "New tag…"])   # the most used first

    def test_taking_them_all_tags_the_comic_and_removes_the_row(self):
        self.picker.on_action("ui.confirm_dialog", 0)
        self.assertEqual(self.cat.done[self.path], ["artist:zed", "female:glasses", "language:english"])
        self.assertEqual(self.changes, 1)
        self.assertNotEqual(self.labels()[0][0], "Add the tags of the file")
        self.assertEqual([n for n, _ in self.labels()][:3], ["artist:zed", "female:glasses", "language:english"])   # same order

    def test_left_and_right_narrow_the_list_to_a_namespace(self):
        self.picker.on_action("nav.right", 0)
        self.assertEqual([n for n, _ in self.labels() if n != "Add the tags of the file"],
                         ["zed", "bob", "ann", "New tag…"])                      # the prefix is in the chip
        self.picker.on_action("nav.right", 0)
        self.assertEqual(self.picker.space, "female")
        for _ in range(2):
            self.picker.on_action("nav.right", 0)
        self.assertEqual(self.picker.space, "")                                                 # the tags without a namespace
        self.assertEqual([n for n, _ in self.labels() if n != "Add the tags of the file"], ["holiday", "New tag…"])
        self.picker.on_action("nav.right", 0)
        self.assertIsNone(self.picker.space)                                                    # and round to every tag
        self.picker.on_action("nav.left", 0)
        self.assertEqual(self.picker.space, "")

    def test_taking_them_all_within_a_namespace_takes_only_those_in_view(self):
        self.picker.on_action("nav.right", 0)                                                   # artist
        self.assertEqual(self.labels()[0], ("Add the tags of the file", "1"))
        self.picker.on_action("ui.confirm_dialog", 0)
        self.assertEqual(self.cat.done[self.path], ["artist:zed"])

    def open_new(self):
        self.picker.on_action("ui.confirm_dialog", len(self.picker.entries()) - 1)
        return self.picker.host.layer

    def test_a_new_tag_with_a_namespace_in_view_takes_that_namespace(self):
        self.picker.on_action("nav.right", 0)                                                   # artist
        layer = self.open_new()
        layer.type_text("Mimo")
        self.assertEqual([r.label for r in layer._rows][-1], "Create “artist:Mimo”")
        layer.cursor = len(layer._rows) - 1
        layer.raw_chord("enter")
        self.assertIn("artist:Mimo", self.cat.done[self.path])
        self.assertTrue(layer.closed)

    def test_suggestions_follow_the_typing_with_the_tags_of_the_file_hinted(self):
        layer = self.open_new()
        layer.type_text("gl")
        self.assertEqual([(r.label, r.hint) for r in layer._rows], [("female:glasses", "in the file"), ("language:english", "in the file"),
                                                                       ("Create “gl”", "")])      # english holds “gl” too
        layer.raw_chord("enter")
        self.assertIn("female:glasses", self.cat.done[self.path])

    def test_a_namespace_typed_before_the_colon_sets_the_chip_and_narrows_the_list(self):
        layer = self.open_new()
        layer.type_text("artist:b")
        self.assertEqual(self.picker.space, "artist")
        self.assertEqual([r.label for r in layer._rows], ["bob", "Create “artist:b”"])           # the prefix is in the chip now
        self.assertEqual(layer.model.chips().labels[layer.model.chips().active], "artist")

    def test_the_most_used_are_listed_first_and_an_exact_match_before_the_others(self):
        layer = self.open_new()
        layer.type_text("artist:bob")
        self.assertEqual([r.label for r in layer._rows][0], "bob")
        self.assertNotIn("Create “artist:bob”", [r.label for r in layer._rows])

    def test_a_tag_already_on_the_comic_says_so(self):
        self.cat.done[self.path] = ["artist:bob"]
        picker = TagPicker(self.cat, [self.path], Host(), self.bump)
        picker.on_action("ui.confirm_dialog", len(picker.entries()) - 1)
        picker.host.layer.type_text("artist:bob")
        self.assertEqual(picker.host.layer._rows[0].hint, "already there")

    def test_a_namespace_alone_lists_its_tags_and_creates_nothing(self):
        layer = self.open_new()
        layer.type_text("artist:")
        self.assertEqual([r.label for r in layer._rows], ["zed", "bob", "ann"])

    def test_the_chips_carry_a_colour_slot_per_namespace(self):
        chips = self.picker.chips()
        self.assertEqual(chips.labels[:2], ("All", "artist"))
        self.assertIsNone(chips.slots[0])
        self.assertIsNotNone(chips.slots[1])


if __name__ == "__main__":
    unittest.main()
