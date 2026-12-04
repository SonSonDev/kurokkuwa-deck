import time
import unittest

from kurokkuwa_media import gallery as g


def item(name, day, folder="/p", hour=12):
    t = time.mktime((2026, 5, day, hour, 0, 0, 0, 0, -1))
    return g.Item(f"{folder}/{name}", name, t, folder)


class GroupTests(unittest.TestCase):
    ITEMS = [item("a", 3), item("b", 3, hour=15), item("c", 5), item("d", 1, "/q"), item("e", 5, "/q")]

    def test_by_day_newest_first(self):
        secs = g.group(self.ITEMS, "day")
        self.assertEqual([s.title for s in secs], ["2026-05-05", "2026-05-03", "2026-05-01"])
        self.assertEqual([i.name for i in secs[1].items], ["b", "a"])                # newest first inside

    def test_by_month_and_none(self):
        self.assertEqual([(s.title, len(s.items)) for s in g.group(self.ITEMS, "month")], [("2026-05", 5)])
        secs = g.group(self.ITEMS, "none")
        self.assertEqual((len(secs), secs[0].title), (1, ""))

    def test_by_folder_sorted_by_name(self):
        secs = g.group(self.ITEMS, "folder")
        self.assertEqual([s.title for s in secs], ["p", "q"])
        self.assertEqual([len(s.items) for s in secs], [3, 2])

    def test_empty(self):
        self.assertEqual(g.group([], "day"), [])
        lay = g.Layout([], 4)
        self.assertEqual((len(lay), lay.rows, lay.move(0, "down")), (0, [], 0))


class LayoutTests(unittest.TestCase):
    def layout(self, columns=3):
        items = [item(f"d{i}", 5) for i in range(7)] + [item(f"e{i}", 4) for i in range(2)]
        return g.Layout(g.group(items, "day"), columns)

    def test_rows(self):
        lay = self.layout()
        self.assertEqual([(r.kind, r.count) for r in lay.rows], [("header", 0), ("tiles", 3), ("tiles", 3), ("tiles", 1), ("header", 0), ("tiles", 2)])
        self.assertEqual(len(lay), 9)
        self.assertEqual(lay.locate(4), (2, 1))
        self.assertEqual(lay.locate(7), (5, 0))

    def test_no_header_rows_without_titles(self):
        lay = g.Layout(g.group([item("a", 1), item("b", 2)], "none"), 4)
        self.assertEqual([r.kind for r in lay.rows], ["tiles"])

    def test_moving(self):
        lay = self.layout()
        self.assertEqual(lay.move(0, "left"), 0)
        self.assertEqual(lay.move(8, "right"), 8)
        self.assertEqual(lay.move(1, "down"), 4)
        self.assertEqual(lay.move(5, "down"), 6)             # the last row is shorter: land on its last tile
        self.assertEqual(lay.move(6, "down"), 7)             # crosses the next section's header, same column
        self.assertEqual(lay.move(5, "down"), 6)
        self.assertEqual(lay.move(0, "up"), 0)
        self.assertEqual(lay.move(8, "down"), 8)

    def test_moving_up_over_a_header(self):
        lay = self.layout()
        up = lay.move(7, "up")
        self.assertEqual(lay.locate(up)[0], 3)               # the row above the header

    def test_sections(self):
        lay = self.layout()
        self.assertEqual(lay.section_start(0, 1), 7)
        self.assertEqual(lay.section_start(8, -1), 0)
        self.assertEqual(lay.section_start(8, 1), 7)
        self.assertEqual((lay.section_of(0), lay.section_of(8)), (0, 1))

    def test_scrolling_keeps_the_tile_visible(self):
        lay = self.layout()
        h = lambda row: 10 if row.kind == "header" else 30
        for index in range(len(lay)):
            top = lay.scroll_to(0, index, h, 70)
            self.assertIn(lay._row_of[index], lay.visible_rows(top, h, 70), index)
        top = lay.scroll_to(0, 8, h, 70)
        back = lay.scroll_to(top, 0, h, 70)
        self.assertEqual(back, 0)                            # the first tile brings its section header with it

    def test_one_column(self):
        lay = self.layout(1)
        self.assertEqual(lay.move(0, "down"), 1)
        self.assertEqual(lay.columns, 1)


if __name__ == "__main__":
    unittest.main()
