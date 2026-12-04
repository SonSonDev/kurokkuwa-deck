import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from kurokkuwa_explorer import imageedit as ie
from kurokkuwa_explorer.imageedit import EditSession, Op


def quad(w=80, h=40):
    im = Image.new("RGB", (w, h))
    px = im.load()
    for x in range(w):
        for y in range(h):
            px[x, y] = (255, 0, 0) if x < w // 2 and y < h // 2 else (0, 255, 0) if x >= w // 2 and y < h // 2 else (0, 0, 255) if x < w // 2 else (255, 255, 0)
    return im


class OpTests(unittest.TestCase):
    def test_rotate_flip(self):
        im = quad()
        r = ie.apply_op(im, Op("rotate", 1))
        self.assertEqual(r.size, (40, 80))
        self.assertEqual(r.getpixel((39, 0)), (255, 0, 0))                    # top-left goes to top-right when turned clockwise
        self.assertEqual(ie.apply_op(im, Op("rotate", 4)).size, (80, 40))
        self.assertEqual(ie.apply_op(im, Op("flip", "h")).getpixel((0, 0)), (0, 255, 0))
        self.assertEqual(ie.apply_op(im, Op("flip", "v")).getpixel((0, 0)), (0, 0, 255))

    def test_crop_and_resize(self):
        im = quad()
        c = ie.apply_op(im, Op("crop", (0.5, 0.0, 1.0, 0.5)))
        self.assertEqual((c.size, c.getpixel((0, 0))), ((40, 20), (0, 255, 0)))
        self.assertEqual(ie.apply_op(im, Op("crop", (0.5, 0.5, 0.5, 0.5))).size, im.size)       # an empty box changes nothing
        self.assertEqual(ie.apply_op(im, Op("resize", 0.5)).size, (40, 20))
        self.assertEqual(ie.apply_op(im, Op("resize", 2)).size, (160, 80))

    def test_adjust_and_filters(self):
        im = Image.new("RGB", (10, 10), (100, 100, 100))
        self.assertGreater(ie.apply_op(im, Op("adjust", amount=(50, 0, 0))).getpixel((0, 0))[0], 100)
        self.assertLess(ie.apply_op(im, Op("adjust", amount=(-50, 0, 0))).getpixel((0, 0))[0], 100)
        self.assertEqual(ie.apply_op(im, Op("adjust", amount=(0, 0, 0))).getpixel((0, 0)), (100, 100, 100))
        red = Image.new("RGB", (10, 10), (200, 0, 0))
        r, g, b = ie.apply_op(red, Op("filter", "mono")).getpixel((0, 0))
        self.assertTrue(r == g == b)
        self.assertNotEqual(ie.apply_op(red, Op("filter", "sepia")).getpixel((0, 0)), (200, 0, 0))
        self.assertEqual(ie.apply_op(red, Op("filter", "invert")).getpixel((0, 0)), (55, 255, 255))
        for name in ie.FILTERS:
            self.assertEqual(ie.apply_op(quad(), Op("filter", name)).size, (80, 40))
        with self.assertRaises(ValueError):
            ie.apply_op(red, Op("filter", "nope"))
        with self.assertRaises(ValueError):
            ie.apply_op(red, Op("teleport"))

    def test_hide_modes_leave_the_rest_alone_and_destroy_the_zone(self):
        im = Image.effect_noise((100, 100), 80).convert("RGB")
        box = (0.25, 0.25, 0.75, 0.75)
        for mode in ie.HIDE_MODES:
            out = ie.apply_op(im, Op("hide", box, mode=mode))
            self.assertEqual(out.getpixel((5, 5)), im.getpixel((5, 5)), mode)                    # outside: identical
            self.assertEqual(out.getpixel((95, 95)), im.getpixel((95, 95)), mode)
            inside = [out.getpixel((x, y)) for x in range(30, 70, 7) for y in range(30, 70, 7)]
            original = [im.getpixel((x, y)) for x in range(30, 70, 7) for y in range(30, 70, 7)]
            self.assertNotEqual(inside, original, mode)
        black = ie.apply_op(im, Op("hide", box, mode="black"))
        self.assertEqual(black.getpixel((50, 50)), (0, 0, 0))
        pix = ie.apply_op(im, Op("hide", box, mode="pixelate"))
        self.assertEqual(pix.getpixel((60, 60)), pix.getpixel((61, 61)))                         # blocks of one colour

    def test_window(self):
        box = ie.window(1.0, 1.0, 0.5, 0.5, (80, 40))
        self.assertAlmostEqual((box[2] - box[0]) * 80, (box[3] - box[1]) * 40)                    # a square
        self.assertAlmostEqual(box[3] - box[1], 1.0)
        free = ie.window(None, 0.5, 0.5, 0.5, (80, 40))
        self.assertAlmostEqual((free[2] - free[0]), 0.5)
        pushed = ie.window(None, 0.5, 0.0, 1.0, (80, 40))                                          # kept inside the picture
        self.assertEqual((pushed[0], pushed[3]), (0.0, 1.0))
        tall = ie.window(9 / 16, 1.0, 0.5, 0.5, (40, 80))
        self.assertLessEqual(tall[2] - tall[0], 1.0)


class SessionTests(unittest.TestCase):
    def test_undo_redo_and_dropping_the_redo_branch(self):
        s = EditSession(quad())
        s.add(Op("rotate", 1))
        s.add(Op("flip", "h"))
        self.assertEqual(s.size_now(), (40, 80))
        self.assertTrue(s.undo())
        self.assertEqual(len(s.applied), 1)
        self.assertTrue(s.redo())
        self.assertFalse(s.redo())
        s.undo(); s.undo()
        self.assertFalse(s.undo())
        self.assertFalse(s.changed)
        s.add(Op("resize", 0.5))                                      # a new edit after undo forgets the old future
        self.assertFalse(s.redo())
        self.assertEqual(len(s.ops), 1)

    def test_a_burst_of_adjustments_is_one_undo_step(self):
        s = EditSession(quad())
        for _ in range(5):
            s.adjust(0, 10)
        s.adjust(1, -20)
        self.assertEqual(s.adjustment(), (50, -20, 0))
        self.assertEqual(len(s.ops), 1)
        s.undo()
        self.assertEqual(s.adjustment(), (0, 0, 0))
        s.adjust(0, 500)
        self.assertEqual(s.adjustment()[0], 100)                       # clamped

    def test_preview_uses_a_small_copy_and_the_same_operations(self):
        s = EditSession(quad(2000, 1000), working_side=200)
        s.add(Op("crop", (0.0, 0.0, 0.5, 1.0)))
        prev = s.preview()
        self.assertEqual(prev.size, (100, 100))
        self.assertEqual(s.size_now(), (1000, 1000))

    def test_size_now_follows_rotation_crop_resize(self):
        s = EditSession(quad(100, 50))
        s.add(Op("rotate", 1))
        s.add(Op("crop", (0, 0, 1, 0.5)))
        s.add(Op("resize", 2))
        self.assertEqual(s.size_now(), (100, 100))

    def test_names(self):
        s = EditSession(quad())
        self.assertEqual(s.descriptive_suffix(), "edited")
        s.add(Op("crop", (0, 0, 1, 1)))
        s.add(Op("filter", "mono"))
        s.add(Op("crop", (0, 0, 1, 1)))
        s.strip_location = True
        self.assertEqual(s.descriptive_suffix(), "cropped-mono-no-location")


class SaveTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.r = Path(t.name)

    def photo(self, name="photo.jpg", gps=True, orientation=None):
        im = quad(120, 60)
        exif = Image.Exif()
        exif[0x010F] = "TestCam"
        if orientation:
            exif[0x0112] = orientation
        if gps:
            exif[0x8825] = {1: "N", 2: (48.0, 51.0, 24.0), 3: "E", 4: (2.0, 21.0, 7.0)}
        im.save(self.r / name, exif=exif)
        return self.r / name

    def test_saves_a_copy_next_to_the_original_and_never_touches_it(self):
        src = self.photo()
        before = src.read_bytes()
        s = EditSession(Image.open(src))
        s.add(Op("crop", (0.0, 0.0, 0.5, 1.0)))
        s.add(Op("filter", "mono"))
        out = ie.save_copy(src, s)
        self.assertEqual(out.name, "photo-cropped-mono.jpg")
        self.assertEqual(src.read_bytes(), before)
        with Image.open(out) as im:
            self.assertEqual(im.size, (60, 60))
        self.assertEqual(sorted(os.listdir(self.r)), ["photo-cropped-mono.jpg", "photo.jpg"])

    def test_a_second_save_gets_a_new_name(self):
        src = self.photo()
        s = EditSession(Image.open(src))
        s.add(Op("rotate", 1))
        a, b = ie.save_copy(src, s), ie.save_copy(src, s)
        self.assertNotEqual(a, b)
        self.assertEqual(b.name, "photo-rotated (1).jpg")

    def test_exif_kept_but_location_removed_on_request(self):
        src = self.photo()
        s = EditSession(Image.open(src))
        s.add(Op("resize", 0.5))
        kept = Image.open(ie.save_copy(src, s)).getexif()
        self.assertEqual(kept.get(0x010F), "TestCam")
        self.assertTrue(dict(kept.get_ifd(0x8825)))                    # the location is still there
        s.strip_location = True
        stripped = Image.open(ie.save_copy(src, s)).getexif()
        self.assertEqual(stripped.get(0x010F), "TestCam")
        self.assertFalse(dict(stripped.get_ifd(0x8825)))

    def test_orientation_is_applied_to_the_pixels_and_not_repeated(self):
        src = self.photo(orientation=6, gps=False)                     # stored sideways: shown rotated
        s = EditSession(Image.open(src))
        self.assertEqual(s.original.size, (60, 120))
        out = ie.save_copy(src, s)
        with Image.open(out) as im:
            self.assertEqual(im.size, (60, 120))
            self.assertNotIn(0x0112, im.getexif())

    def test_png_and_unknown_formats(self):
        Image.new("RGB", (10, 10)).save(self.r / "a.png")
        Image.new("RGB", (10, 10)).save(self.r / "b.gif")
        for name, ext in (("a.png", ".png"), ("b.gif", ".png")):
            s = EditSession(Image.open(self.r / name))
            s.add(Op("rotate", 1))
            self.assertTrue(str(ie.save_copy(self.r / name, s)).endswith(ext))

    def test_a_failed_save_leaves_no_partial_file(self):
        src = self.photo()
        s = EditSession(Image.open(src))
        s.add(Op("rotate", 1))
        with self.assertRaises(OSError):
            ie.save_copy(src, s, dest=self.r / "no-such-folder" / "x.jpg")
        self.assertEqual(sorted(os.listdir(self.r)), ["photo.jpg"])

    def test_too_big_results_are_noticed(self):
        s = EditSession(Image.new("RGB", (100, 100)))
        s.add(Op("resize", 200))
        self.assertTrue(ie.too_big(s))


if __name__ == "__main__":
    unittest.main()
