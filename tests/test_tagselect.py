import unittest

from kurokkuwa_comics.tagselect import TagSelection, holds


class Selecting(unittest.TestCase):
    def test_a_selector_is_a_tag_a_namespace_or_either_behind_a_minus(self):
        names, spaces = {"artist:mimo", "sci-fi"}, {"artist", ""}
        self.assertTrue(holds("artist:mimo", names, spaces))
        self.assertTrue(holds("ARTIST:*", names, spaces))
        self.assertFalse(holds("serie:*", names, spaces))
        self.assertTrue(holds("-serie:*", names, spaces))
        self.assertFalse(holds("-sci-fi", names, spaces))
        self.assertTrue(holds(":*", names, spaces))                      # any plain tag

    def test_all_the_wanted_must_match_by_default_and_any_of_them_in_the_other_mode(self):
        s = TagSelection()
        s.toggle("a")
        s.toggle("b")
        self.assertTrue(s.matches(["a", "b"]))
        self.assertFalse(s.matches(["a"]))
        s.mode = "any"
        self.assertTrue(s.matches(["a"]))
        self.assertFalse(s.matches(["c"]))

    def test_an_excluded_tag_always_applies_and_an_empty_choice_finds_everything(self):
        s = TagSelection()
        self.assertTrue(s.matches([]))
        s.toggle("x", exclude=True)
        s.mode = "any"
        self.assertFalse(s.matches(["x", "a"]))
        self.assertTrue(s.matches(["a"]))

    def test_toggling_takes_back_the_same_choice_and_changes_sides_for_the_other(self):
        s = TagSelection()
        s.toggle("a")
        self.assertEqual(s.state("a"), "+")
        s.toggle("a", exclude=True)
        self.assertEqual(s.state("a"), "-")
        s.toggle("a", exclude=True)
        self.assertEqual((s.state("a"), bool(s)), ("", False))

    def test_forgetting_what_no_longer_exists_keeps_the_namespace_selectors(self):
        s = TagSelection()
        for name in ("a", "-b", "artist:*", "-serie:*"):
            s.toggle(name)
        s.keep({"a"})
        self.assertEqual(list(s.picked), ["a", "artist:*", "-serie:*"])


if __name__ == "__main__":
    unittest.main()
