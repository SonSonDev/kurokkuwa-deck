import unittest

from zettai_explorer.comic_strip import Strip

VW, VH = 1000, 600


class StripTests(unittest.TestCase):
    def strip(self, **kw):
        s = Strip(10, **kw)
        for i in range(10):
            s.set_size(i, 100, 200)             # ratio 2: a page is 2000 px long at full width
        return s

    def test_vertical_lengths_and_scrolling_across_pages(self):
        s = self.strip()
        self.assertEqual(s.lengths(VW, VH)[0], 2000)
        s.scroll(2500, VW, VH)
        self.assertEqual((s.page, round(s.frac, 2)), (1, 0.25))
        self.assertEqual([v[0] for v in s.visible(VW, VH)], [1])
        s.scroll(1500, VW, VH)                           # 4000: two pages meet in the window
        s.scroll(-300, VW, VH)
        self.assertEqual([v[0] for v in s.visible(VW, VH)], [1, 2])

    def test_scrolling_stops_at_both_ends(self):
        s = self.strip()
        s.scroll(-50, VW, VH)
        self.assertEqual((s.page, s.frac), (0, 0.0))
        s.scroll(10 ** 7, VW, VH)
        last = s.visible(VW, VH)[-1]
        self.assertEqual(last[0], 9)
        self.assertAlmostEqual(last[1] + last[2], VH)    # the end of the last page sits at the bottom of the window

    def test_horizontal_pages_are_fitted_to_the_height(self):
        s = self.strip(vertical=False)
        self.assertEqual(s.lengths(VW, VH)[0], 300)      # 600 high, ratio 2 → 300 wide
        self.assertEqual(s.main(VW, VH), VW)

    def test_unknown_pages_use_the_median_and_the_place_is_kept(self):
        s = Strip(5)
        self.assertEqual(s.lengths(VW, VH)[0], VW * 1.5)  # nothing known: a guess
        s.set_size(0, 100, 300)
        s.set_size(1, 100, 100)
        s.set_size(2, 100, 200)
        self.assertEqual(s.ratio(4), 2.0)
        s.go_to(3)
        s.frac = 0.5
        before = s.page
        s.set_size(0, 100, 1000)                          # a real size replaces a guess earlier in the strip
        self.assertEqual((s.page, s.frac), (before, 0.5))

    def test_current_page_is_the_one_in_the_middle(self):
        s = self.strip()
        s.scroll(1900, VW, VH)                            # the window spans 1900..2500, its middle is on page 1
        self.assertEqual(s.current(VW, VH), 1)

    def test_zoom_is_limited_and_pans_only_when_wider_than_the_window(self):
        s = self.strip()
        s.pan_cross(100, VW, VH)
        self.assertEqual(s.cross, 0)
        s.zoom_by(2, VW, VH)
        s.pan_cross(10 ** 6, VW, VH)
        self.assertEqual(s.cross, 500)
        s.zoom_by(0.01, VW, VH)
        self.assertEqual((s.zoom, s.cross), (0.3, 0))
        s.zoom_by(1000, VW, VH)
        self.assertEqual(s.zoom, 4.0)

    def test_jump_and_empty_strip(self):
        s = self.strip()
        s.jump(3)
        self.assertEqual((s.page, s.frac), (3, 0.0))
        s.jump(100)
        self.assertEqual(s.page, 9)
        e = Strip(0)
        e.scroll(10, VW, VH)
        self.assertEqual((e.visible(VW, VH), e.current(VW, VH), e.position(VW, VH)), ([], 0, 0.0))


if __name__ == "__main__":
    unittest.main()
