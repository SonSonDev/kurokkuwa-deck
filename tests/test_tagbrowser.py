import unittest

from kurokkuwa_comics.tagbrowser import TagBrowser
from kurokkuwa_media import tagging


def groups():
    return [tagging.NamespaceRow("artist", (("artist:foo", 1), ("artist:mimo", 3)), 3),
            tagging.NamespaceRow("serie", (("serie:berserk", 12),), 12),
            tagging.NamespaceRow("", (("sci-fi", 2),), 2)]


def comics():
    """Twenty comics: three by mimo, one by foo, twelve of berserk (two of them by mimo), two of sci-fi."""
    sets = [{"artist:mimo", "serie:berserk"}] * 2 + [{"artist:mimo"}] + [{"artist:foo", "sci-fi"}] + [{"serie:berserk", "sci-fi"}]
    sets += [{"serie:berserk"}] * 9
    sets += [set()] * 6
    return [frozenset(s) for s in sets]


class Browsing(unittest.TestCase):
    def setUp(self):
        self.b = TagBrowser()
        self.b.set_data(groups(), {"serie": 6}, 20, comics())

    def test_every_tag_is_listed_under_the_first_chip_with_its_count(self):
        rows = self.b.rows()
        self.assertEqual([(r.kind, r.label, r.hint) for r in rows],
                         [("tag", "artist:foo", "1"), ("tag", "artist:mimo", "3"), ("tag", "serie:berserk", "12"), ("tag", "sci-fi", "2")])
        self.assertEqual((rows[0].slot, rows[2].slot, rows[3].slot), (0, 6, None))            # the usual one, the chosen one, none

    def test_the_strip_lists_every_tag_then_each_namespace(self):
        chips = self.b.chips()
        self.assertEqual(chips.labels, ("All", "artist", "serie", "none"))
        self.assertEqual((chips.active, chips.slots), (0, (None, 0, 6, None)))

    def test_a_chip_narrows_the_list_and_drops_the_prefix_after_a_row_for_all_of_them(self):
        self.b.step_space(1)
        self.assertEqual([(r.kind, r.label, r.name) for r in self.b.rows()],
                         [("all", "All of artist", "artist:*"), ("tag", "foo", "artist:foo"), ("tag", "mimo", "artist:mimo"),
                          ("none", "No artist", "-artist:*")])
        self.assertEqual(self.b.chips().active, 1)

    def test_the_strip_goes_round(self):
        self.b.step_space(-1)
        self.assertEqual(self.b.space, "")
        self.b.step_space(1)
        self.assertIsNone(self.b.space)

    def test_the_plain_tags_have_no_all_row(self):
        self.b.step_space(-1)
        self.assertEqual([(r.kind, r.name) for r in self.b.rows()][0], ("tag", "sci-fi"))

    def test_a_none_row_counts_the_comics_without_a_tag_of_the_namespace(self):
        self.b.step_space(2)                                                  # serie: 12 of the 20 comics have one
        last = self.b.rows()[-1]
        self.assertEqual((last.kind, last.label, last.name, last.comics, last.hint), ("none", "No serie", "-serie:*", 8, "8 comics"))
        self.b.move("nav.last")
        self.assertEqual(self.b.tags_under_cursor(), [])                      # it stands for comics: nothing to rename or delete

    def test_no_none_row_when_every_comic_has_a_tag_there_or_the_total_is_unknown(self):
        self.b.set_data(groups(), {}, 12, comics())
        self.b.step_space(2)
        self.assertNotIn("none", [r.kind for r in self.b.rows()])
        self.b.set_data(groups(), {})                                          # total unknown: no row either
        self.assertNotIn("none", [r.kind for r in self.b.rows()])

    def test_moving_stays_inside_the_list(self):
        self.b.move("nav.up")
        self.assertEqual(self.b.cursor, 0)
        self.b.move("nav.last")
        self.assertEqual(self.b.cursor, 3)
        self.b.move("nav.down")
        self.assertEqual(self.b.cursor, 3)
        self.b.move("nav.first")
        self.assertEqual(self.b.cursor, 0)

    def test_what_an_action_would_touch(self):
        self.assertEqual(self.b.tags_under_cursor(), ["artist:foo"])
        self.assertEqual(self.b.namespace_under_cursor, "artist")             # the namespace of the tag, whatever the chip
        self.b.step_space(1)
        self.assertEqual(self.b.tags_under_cursor(), ["artist:foo", "artist:mimo"])        # the row for all of them
        self.assertEqual(self.b.namespace_under_cursor, "artist")

    def test_new_data_keeps_the_cursor_on_the_same_row_or_a_neighbour(self):
        self.b.cursor = 2
        self.b.set_data(groups()[1:], {})                                                  # the first namespace vanished
        self.assertEqual(self.b.current.name, "serie:berserk")
        self.b.set_data([], {})
        self.assertIsNone(self.b.current)
        self.assertEqual(self.b.rows(), [])

    def test_an_emptied_namespace_leaves_the_chip(self):
        self.b.step_space(1)
        self.b.set_data([groups()[1], groups()[2]], {})
        self.assertIsNone(self.b.space)


class Choosing(unittest.TestCase):
    def setUp(self):
        self.b = TagBrowser()
        self.b.set_data(groups(), {}, 20, comics())

    def choose(self, name, exclude=False):
        self.b.cursor = [r.name for r in self.b.rows()].index(name)
        return self.b.exclude() if exclude else self.b.open()

    def test_enter_chooses_a_tag_and_a_row_that_shows_the_comics_appears_first(self):
        self.assertEqual(self.choose("artist:mimo"), "chose")
        rows = self.b.rows()
        self.assertEqual((rows[0].kind, rows[0].label, rows[0].comics), ("show", "Show 3 comics", 3))
        self.assertEqual(rows[-1].kind, "clear")
        self.assertEqual([r.state for r in rows if r.name == "artist:mimo"], ["+"])

    def test_choosing_again_takes_the_tag_back(self):
        self.choose("artist:mimo")
        self.choose("artist:mimo")
        self.assertEqual([r.kind for r in self.b.rows()], ["tag"] * 4)

    def test_several_tags_must_all_match_and_an_excluded_one_must_not(self):
        self.choose("artist:mimo")
        self.choose("serie:berserk")
        self.assertEqual(self.b.found(), 2)
        self.choose("sci-fi", exclude=True)
        self.assertEqual(self.b.found(), 2)
        self.choose("artist:mimo", exclude=True)                              # wanted becomes excluded: it changes sides
        self.assertEqual(self.b.found(), 9)                                   # berserk 12, not mimo (-2), not sci-fi (-1)

    def test_a_namespace_row_is_any_tag_of_it_and_the_none_row_is_the_comics_without_one(self):
        self.b.step_space(1)
        self.choose("artist:*")
        self.assertEqual(self.b.found(), 4)
        self.choose("artist:*")
        self.choose("-artist:*")
        self.assertEqual(self.b.found(), 16)

    def test_the_none_row_and_the_rows_that_are_not_tags_cannot_be_excluded(self):
        self.b.step_space(1)
        self.b.cursor = len(self.b.rows()) - 1
        self.assertFalse(self.b.exclude())
        self.choose("artist:foo")
        self.b.cursor = 0                                                     # the row that shows the comics
        self.assertFalse(self.b.exclude())

    def test_enter_on_the_show_row_opens_the_comics_and_back_returns_to_the_choice_kept(self):
        self.choose("artist:mimo")
        self.b.cursor = 0
        self.assertEqual(self.b.open(), "show")
        self.assertTrue(self.b.results)
        self.assertTrue(self.b.back())
        self.assertFalse(self.b.results)
        self.assertEqual(self.b.selection.wanted, ["artist:mimo"])
        self.assertEqual(self.b.cursor, 0)                                    # on the row that shows them again
        self.assertFalse(self.b.back())

    def test_clearing_forgets_the_choice(self):
        self.choose("artist:mimo")
        self.b.cursor = len(self.b.rows()) - 1
        self.assertEqual(self.b.open(), "clear")
        self.assertFalse(self.b.selection)
        self.assertNotIn("show", [r.kind for r in self.b.rows()])

    def test_a_tag_that_vanished_is_forgotten_by_new_data(self):
        self.choose("artist:mimo")
        self.b.set_data(groups()[1:], {}, 20, comics())
        self.assertFalse(self.b.selection)

    def test_the_chips_stay_on_the_row_past_the_one_that_shows(self):
        self.choose("artist:mimo")
        self.b.step_space(1)
        self.assertEqual(self.b.cursor, 1)

    def test_the_crumbs_name_what_was_chosen(self):
        self.choose("artist:mimo")
        self.choose("sci-fi", exclude=True)
        self.assertEqual(self.b.labels(), ("#artist:mimo", "-#sci-fi"))


class Narrowing(unittest.TestCase):
    def setUp(self):
        self.b = TagBrowser()
        self.b.set_data(groups(), {}, 20, comics())

    def hints(self):
        return {r.name: (r.hint, r.dim) for r in self.b.rows() if r.kind in ("tag", "all", "none")}

    def choose(self, name):
        self.b.cursor = [r.name for r in self.b.rows()].index(name)
        self.b.open()

    def test_without_a_choice_the_hints_are_the_plain_counts(self):
        self.assertEqual(self.hints()["artist:mimo"], ("3", False))

    def test_with_a_choice_each_other_tag_shows_what_would_remain(self):
        self.choose("artist:mimo")                                            # three comics; two of them are berserk, none sci-fi
        hints = self.hints()
        self.assertEqual(hints["serie:berserk"], ("12 → 2", False))
        self.assertEqual(hints["sci-fi"], ("2 → 0", True))                    # nothing would be found: faded
        self.assertEqual(hints["artist:foo"], ("1 → 0", True))
        self.assertEqual(hints["artist:mimo"], ("3", False))                  # the tag chosen keeps its count

    def test_the_rows_of_a_namespace_narrow_too(self):
        self.choose("serie:berserk")
        self.b.step_space(1)                                                  # artist
        hints = self.hints()
        self.assertEqual(hints["artist:*"], ("3 comics → 2", False))
        self.assertEqual(hints["-artist:*"], ("17 comics → 10", False))

    def test_a_tag_left_out_narrows_what_remains(self):
        self.choose("serie:berserk")
        self.b.cursor = [r.name for r in self.b.rows()].index("artist:mimo")
        self.b.exclude()
        self.assertEqual(self.hints()["sci-fi"], ("2 → 1", False))            # the sci-fi comic that is berserk, not by mimo

    def test_in_the_mode_any_a_tag_widens_so_no_arrow_is_shown(self):
        self.b.selection.mode = "any"
        self.choose("artist:mimo")
        self.assertEqual(self.hints()["serie:berserk"], ("12", False))
        self.assertEqual(self.b.found(), 3)
        self.choose("sci-fi")
        self.assertEqual(self.b.found(), 5)                                   # mimo's three and the two of sci-fi

    def test_the_rows_are_made_once_for_a_state_and_again_when_it_changes(self):
        first = self.b.rows()
        self.assertIs(self.b.rows(), first)
        self.choose("artist:mimo")
        self.assertIsNot(self.b.rows(), first)
        again = self.b.rows()
        self.b.set_data(groups(), {}, 20, comics())
        self.assertIsNot(self.b.rows(), again)


if __name__ == "__main__":
    unittest.main()
