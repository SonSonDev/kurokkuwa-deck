import unittest

from kurokkuwa_media.comic_strip import Strip

VW, VH = 1000, 600


class StripFactory:
    def strip(self, **kw):
        s = Strip(10, **kw)
        for i in range(10):
            s.set_size(i, 100, 200)             # ratio 2: a page is 2000 px long at full width
        return s


class StripTests(StripFactory, unittest.TestCase):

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


class SmoothScrollGeometryTests(StripFactory, unittest.TestCase):
    """What a smooth scroll needs from the geometry: how far a move really went, and a picture that trails the reading place."""

    def test_scroll_returns_the_distance_really_moved_not_the_one_asked(self):
        s = self.strip()
        self.assertEqual(s.scroll(300, VW, VH), 300)
        self.assertEqual(s.scroll(-1000, VW, VH), -300)                  # stops at the start
        end = s.scroll(10 ** 7, VW, VH)
        self.assertEqual(end, s.position(VW, VH))                        # all the way to the end, and no further
        self.assertEqual(s.scroll(500, VW, VH), 0.0)                     # already there: nothing to animate

    def test_jump_returns_how_far_the_page_start_was(self):
        s = self.strip()
        s.scroll(500, VW, VH)
        self.assertEqual(s.jump(1, VW, VH), 1500)                        # from 500 to the start of page 1 (2000)
        self.assertEqual(s.jump(-1, VW, VH), -2000)
        self.assertEqual(s.jump(1), 0.0)                                 # without the window's size: moved, not measured

    def test_lag_makes_the_picture_trail_the_reading_place(self):
        s = self.strip()
        s.scroll(2500, VW, VH)
        still = s.visible(VW, VH)
        behind = s.visible(VW, VH, lag=300)                              # moved down by 300 and not yet shown
        self.assertEqual(behind[0][0], still[0][0])
        self.assertAlmostEqual(behind[0][1] - still[0][1], 300)          # everything sits 300 px further down the screen
        ahead = s.visible(VW, VH, lag=-300)
        self.assertAlmostEqual(still[0][1] - ahead[0][1], 300)

    def test_lag_never_shows_past_the_ends(self):
        s = self.strip()
        self.assertEqual(s.visible(VW, VH, lag=500)[0][1], 0.0)          # at the start, trailing: the first page stays at the top
        s.scroll(10 ** 7, VW, VH)
        last = s.visible(VW, VH, lag=-500)[-1]
        self.assertAlmostEqual(last[1] + last[2], VH)                    # at the end, running ahead: the last page stays flush

    def test_lag_works_the_same_in_a_horizontal_strip(self):
        s = self.strip(vertical=False, reverse=True)
        s.scroll(800, VW, VH)
        self.assertAlmostEqual(s.visible(VW, VH, lag=200)[0][1] - s.visible(VW, VH)[0][1], 200)


if __name__ == "__main__":
    unittest.main()
