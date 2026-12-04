import unittest

from kurokkuwa_comics.tagbrowser import TagBrowser
from kurokkuwa_media import tagging


def groups():
    return [tagging.NamespaceRow("artist", (("artist:foo", 1), ("artist:mimo", 3)), 3),
            tagging.NamespaceRow("serie", (("serie:berserk", 12),), 12),
            tagging.NamespaceRow("", (("sci-fi", 2),), 2)]


class Browsing(unittest.TestCase):
    def setUp(self):
        self.b = TagBrowser()
        self.b.set_data(groups(), {"serie": 6})

    def test_level_one_lists_the_namespaces_with_counts_and_colours(self):
        rows = self.b.rows()
        self.assertEqual([r.name for r in rows], ["artist", "serie", ""])
        self.assertEqual(rows[1].hint, "1 tag · 12 comics")
        self.assertEqual(rows[2].label, "(no namespace)")
        self.assertEqual((rows[0].slot, rows[1].slot, rows[2].slot), (0, 6, None))        # the usual one, the chosen one, none

    def test_opening_a_namespace_lists_its_tags_after_a_row_for_all_of_them(self):
        self.b.open()
        rows = self.b.rows()
        self.assertEqual([(r.kind, r.label, r.name) for r in rows],
                         [("all", "All of artist", "artist:*"), ("tag", "foo", "artist:foo"), ("tag", "mimo", "artist:mimo")])
        self.assertEqual(self.b.title, "artist")

    def test_opening_a_tag_returns_the_selector_and_all_returns_the_wildcard(self):
        self.b.open()
        self.assertEqual(self.b.open(), "artist:*")
        self.b.move("nav.down")
        self.b.move("nav.down")
        self.assertEqual(self.b.open(), "artist:mimo")

    def test_a_none_row_counts_the_comics_without_a_tag_of_the_namespace(self):
        self.b.set_data(groups(), {}, total=20)
        self.b.cursor = 1                                                     # serie: 12 of the 20 comics have one
        self.b.open()
        last = self.b.rows()[-1]
        self.assertEqual((last.kind, last.label, last.name, last.comics, last.hint), ("none", "No serie", "-serie:*", 8, "8 comics"))
        self.b.move("nav.last")
        self.assertEqual(self.b.tags_under_cursor(), [])                      # it stands for comics: nothing to rename or delete

    def test_no_none_row_when_every_comic_has_a_tag_there_or_the_total_is_unknown(self):
        self.b.set_data(groups(), {}, total=12)
        self.b.cursor = 1
        self.b.open()
        self.assertNotIn("none", [r.kind for r in self.b.rows()])
        self.b.back()
        self.b.set_data(groups(), {})                                          # total unknown: no row either
        self.b.open()
        self.assertNotIn("none", [r.kind for r in self.b.rows()])

    def test_the_plain_tags_open_without_an_all_row(self):
        self.b.cursor = 2
        self.b.open()
        self.assertEqual([(r.kind, r.name) for r in self.b.rows()], [("tag", "sci-fi")])

    def test_back_returns_to_the_namespace_that_was_open(self):
        self.b.cursor = 1
        self.b.open()
        self.assertTrue(self.b.back())
        self.assertEqual((self.b.space, self.b.cursor), (None, 1))
        self.assertFalse(self.b.back())

    def test_moving_stays_inside_the_list(self):
        self.b.move("nav.up")
        self.assertEqual(self.b.cursor, 0)
        self.b.move("nav.last")
        self.assertEqual(self.b.cursor, 2)
        self.b.move("nav.down")
        self.assertEqual(self.b.cursor, 2)
        self.b.move("nav.first")
        self.assertEqual(self.b.cursor, 0)

    def test_what_an_action_would_touch(self):
        self.assertEqual(self.b.tags_under_cursor(), ["artist:foo", "artist:mimo"])        # a namespace: all its tags
        self.assertEqual(self.b.namespace_under_cursor, "artist")
        self.b.open()
        self.b.move("nav.down")
        self.assertEqual(self.b.tags_under_cursor(), ["artist:foo"])
        self.assertEqual(self.b.namespace_under_cursor, "artist")

    def test_new_data_keeps_the_cursor_on_the_same_row_or_a_neighbour(self):
        self.b.cursor = 1
        self.b.set_data(groups()[1:], {})                                                  # the first namespace vanished
        self.assertEqual(self.b.current.name, "serie")
        self.b.set_data([], {})
        self.assertIsNone(self.b.current)
        self.assertEqual(self.b.rows(), [])

    def test_an_emptied_namespace_closes_the_level_two(self):
        self.b.cursor = 1
        self.b.open()
        self.b.set_data([groups()[0], groups()[2]], {})
        self.assertIsNone(self.b.space)


if __name__ == "__main__":
    unittest.main()
