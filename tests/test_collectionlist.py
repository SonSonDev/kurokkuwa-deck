import unittest

from kurokkuwa_comics.catalogue import Entry
from kurokkuwa_comics.collectionlist import CollectionList
from kurokkuwa_comics.state import ShelfState
from kurokkuwa_media.collections import Collection


class ListOfCollections(unittest.TestCase):
    def test_rows_end_with_the_new_collection_row(self):
        c = CollectionList()
        self.assertEqual([(r.kind, r.label) for r in c.rows()], [("new", "New collection…")])
        c.set_data([Collection(1, "To read", 3), Collection(2, "Holidays", 1)])
        rows = c.rows()
        self.assertEqual([(r.kind, r.label, r.hint, r.id) for r in rows],
                         [("collection", "To read", "3 comics", 1), ("collection", "Holidays", "1 comic", 2), ("new", "New collection…", "", 0)])

    def test_the_cursor_follows_its_collection_when_the_data_changes(self):
        c = CollectionList()
        c.set_data([Collection(1, "A", 1), Collection(2, "B", 1)])
        c.move("nav.down")
        self.assertEqual(c.current.name, "B")
        c.set_data([Collection(3, "Z", 0), Collection(2, "B", 1)])               # a new one came first
        self.assertEqual(c.current.name, "B")
        c.set_data([Collection(3, "Z", 0)])                                        # B went: the cursor stays inside the list
        self.assertLess(c.cursor, len(c.rows()))

    def test_moving_stays_inside_the_list(self):
        c = CollectionList()
        c.set_data([Collection(1, "A", 0)])
        c.move("nav.down")
        c.move("nav.down")
        self.assertEqual(c.cursor, 1)
        c.move("nav.first")
        c.move("nav.up")
        self.assertEqual(c.cursor, 0)


class Carrying(unittest.TestCase):
    def state(self, n=7, cols=3):
        s = ShelfState()
        s.columns = cols
        s.view, s.collection = "collections", 1
        s.entries = [Entry(f"/c/{i}", f"C{i}", 1, "new", 0.0, 0.0) for i in range(n)]
        s.grab = "/c/1"
        return s

    def paths(self, s):
        return [e.path[-1] for e in s.entries]

    def test_left_and_right_swap_with_the_neighbour_and_the_cursor_follows(self):
        s = self.state()
        self.assertTrue(s.reorder_move("nav.right"))
        self.assertEqual((self.paths(s), s.cursor), (list("0213456"), 2))
        self.assertTrue(s.reorder_move("nav.left"))
        self.assertEqual(self.paths(s), list("0123456"))

    def test_up_and_down_move_by_a_row(self):
        s = self.state()
        s.reorder_move("nav.down")
        self.assertEqual((self.paths(s), s.cursor), (list("0423156"), 4))

    def test_the_ends_stop_it(self):
        s = self.state()
        s.grab = "/c/0"
        self.assertFalse(s.reorder_move("nav.left"))
        s.grab = "/c/6"
        self.assertFalse(s.reorder_move("nav.right"))
        self.assertFalse(s.reorder_move("nav.page_up"))
        s.grab = None
        self.assertFalse(s.reorder_move("nav.right"))

    def test_a_view_change_forgets_the_collection_and_the_grab(self):
        s = self.state()
        s.show_view("library")
        self.assertEqual((s.collection, s.grab), (None, None))


if __name__ == "__main__":
    unittest.main()
