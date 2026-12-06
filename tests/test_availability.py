import unittest

from kurokkuwa_comics.availability import available
from kurokkuwa_comics.catalogue import Entry
from kurokkuwa_comics.collectionlist import CollectionRow
from kurokkuwa_comics.state import ShelfState
from kurokkuwa_media import tagging
from kurokkuwa_media.collections import Collection

ACTS = ("tags.show", "tags.dedupe", "tags.exclude", "shelf.undo_tags", "shelf.open", "shelf.read_now", "shelf.mark", "shelf.select", "shelf.select_all", "shelf.tag", "shelf.favourite", "shelf.collect",
        "shelf.reorder", "shelf.convert", "shelf.vault", "manage.rename", "manage.delete", "tags.merge", "tags.colour", "shelf.filter_next", "shelf.filter_prev",
        "shelf.filter_tags", "shelf.bigger", "shelf.smaller", "shelf.view_next", "shelf.sort", "shelf.folders", "shelf.rescan")


def comics(n=3):
    return [Entry(f"/c/{i}", f"C{i}", 1, "new", 0.0, 0.0) for i in range(n)]


def what(s):
    return {a for a in ACTS if available(s, a)}


class Menu(unittest.TestCase):
    def test_the_library_offers_what_acts_on_comics_and_nothing_about_tags_or_collections_management(self):
        s = ShelfState()
        s.set_data(comics())
        got = what(s)
        self.assertTrue({"shelf.open", "shelf.read_now", "shelf.mark", "shelf.select", "shelf.tag", "shelf.favourite", "shelf.collect",
                         "shelf.filter_tags", "shelf.bigger", "shelf.sort", "shelf.view_next"} <= got)
        self.assertNotIn("shelf.folders", got)                 # a setting, offered here only while the shelf is empty
        self.assertFalse({"shelf.reorder", "manage.rename", "manage.delete", "tags.merge", "tags.colour"} & got)

    def test_an_empty_library_offers_no_action_on_comics(self):
        got = what(ShelfState())
        self.assertFalse({"shelf.open", "shelf.read_now", "shelf.mark", "shelf.select", "shelf.tag", "shelf.favourite", "shelf.collect"} & got)
        self.assertTrue({"shelf.folders", "shelf.rescan", "shelf.view_next"} <= got)

    def test_the_rail_offers_only_what_moves_or_opens(self):
        s = ShelfState()
        s.set_data(comics())
        s.zone = "rail"
        got = what(s)
        self.assertIn("shelf.open", got)
        self.assertFalse({"shelf.tag", "shelf.mark", "shelf.select", "shelf.read_now"} & got)

    def test_the_tags_view_offers_the_tag_management_for_the_row_under_the_cursor(self):
        s = ShelfState()
        s.view = "tags"
        s.browser.set_data([tagging.NamespaceRow("artist", (("artist:mimo", 2),), 2), tagging.NamespaceRow("", (("sci-fi", 1),), 1)], {}, total=5)
        got = what(s)                                                          # on a tag, under « All »
        self.assertTrue({"manage.rename", "manage.delete", "tags.colour", "tags.merge", "tags.exclude", "shelf.open"} <= got)
        self.assertFalse({"shelf.tag", "shelf.mark", "shelf.filter_next", "shelf.bigger", "shelf.filter_tags"} & got)
        s.browser.step_space(1)                                                # under the chip « artist »: the row for all of them
        got = what(s)
        self.assertTrue({"manage.rename", "manage.delete", "tags.colour", "tags.exclude"} <= got)
        self.assertNotIn("tags.merge", got)                                    # a namespace is not merged
        s.browser.move("nav.down")                                             # a tag
        self.assertTrue({"tags.merge", "manage.rename", "manage.delete"} <= what(s))
        s.browser.move("nav.last")                                             # the « No artist » row: nothing to manage, nothing to leave out
        self.assertFalse({"tags.merge", "manage.rename", "manage.delete", "tags.colour", "tags.exclude"} & what(s))
        s.browser.step_space(1)                                                # the plain tags: no colour, no namespace to rename
        self.assertFalse({"tags.colour"} & what(s))
        s.browser.open()                                                       # choose it: the rows that show and clear are not tags
        s.browser.cursor = 0
        self.assertFalse({"tags.merge", "manage.rename", "manage.delete", "tags.colour", "tags.exclude"} & what(s))

    def test_the_collections_list_and_a_collection(self):
        s = ShelfState()
        s.view = "collections"
        s.clist.set_data([Collection(1, "A", 2)])
        self.assertTrue({"manage.rename", "manage.delete"} <= what(s))
        self.assertNotIn("shelf.reorder", what(s))
        s.clist.cursor = 1                                                     # « New collection… »
        self.assertFalse({"manage.rename", "manage.delete"} & what(s))
        s.clist.cursor = 0
        s.open_collection(1, "A")
        s.set_data(comics())
        got = what(s)
        self.assertTrue({"shelf.reorder", "manage.rename", "manage.delete", "shelf.tag", "shelf.collect"} <= got)
        s.filter = "unread"                                                    # a partial list cannot be reordered
        self.assertNotIn("shelf.reorder", what(s))
        s.filter = "all"
        s.tags = ["x"]
        self.assertNotIn("shelf.reorder", what(s))

    def test_a_collection_that_is_empty_still_can_be_renamed_but_nothing_is_taken_out(self):
        s = ShelfState()
        s.view = "collections"
        s.open_collection(1, "A")
        s.set_data([])
        got = what(s)
        self.assertIn("manage.rename", got)
        self.assertNotIn("manage.delete", got)

    def test_without_the_tags_library_the_tag_and_collection_actions_are_not_offered(self):
        s = ShelfState()
        s.set_data(comics())
        self.assertFalse(available(s, "shelf.tag", collections_ok=False))
        self.assertFalse(available(s, "shelf.collect", collections_ok=False))
        self.assertTrue(available(s, "shelf.mark", collections_ok=False))

    def test_converting_is_offered_only_for_an_archive_that_is_not_a_cbz_yet(self):
        s = ShelfState()
        s.set_data([Entry("/c/a.cbz", "a", 1, "new", 0.0, 0.0)])
        self.assertFalse(available(s, "shelf.convert"))
        s.set_data([Entry("/c/b.rar", "b", 1, "new", 0.0, 0.0)])
        self.assertTrue(available(s, "shelf.convert"))
        s.zone = "rail"
        self.assertFalse(available(s, "shelf.convert"))

    def test_every_action_is_known(self):
        from kurokkuwa_comics.actions import ACTIONS
        shelf = {a.id for a in ACTIONS if a.context == "shelf"}
        self.assertEqual(shelf - set(ACTS), set(), "a new shelf action needs a line in availability.py and in this list")


if __name__ == "__main__":
    unittest.main()
