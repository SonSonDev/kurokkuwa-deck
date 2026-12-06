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
                         ["artist:zed", "artist:bob", "artist:ann", "New tag…"])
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

    def test_a_new_tag_is_one_line_that_starts_with_the_namespace_in_view(self):
        self.picker.on_action("nav.right", 0)                                                   # artist
        self.picker.on_action("ui.confirm_dialog", len(self.picker.entries()) - 1)
        layer = self.picker.host.layer
        self.assertEqual(layer.field.value, "artist:")
        layer.type_text("Mimo")
        layer.raw_chord("enter")
        self.assertIn("artist:Mimo", self.cat.done[self.path])

    def test_an_empty_namespace_or_value_is_refused(self):
        self.picker.on_action("ui.confirm_dialog", len(self.picker.entries()) - 1)
        layer = self.picker.host.layer
        layer.type_text("artist:")
        layer.raw_chord("enter")
        self.assertNotIn("artist", self.cat.done.get(self.path, []))
        self.assertEqual(self.cat.done.get(self.path, []), [])


if __name__ == "__main__":
    unittest.main()
