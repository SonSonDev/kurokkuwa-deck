import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_explorer import videoedit as ve
from kurokkuwa_explorer.video_editor import ROWS, VideoEditorLayer
from kurokkuwa_ui.skin import skin_class, skin_keys



@unittest.skipUnless(ve.tools_available(), "ffmpeg is not installed")
class VideoCase(LayoutCase):
    def setUp(self):
        super().setUp()
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=6:size=320x240:rate=15",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "15",
                        "-c:a", "aac", "-shortest", str(self.home / "clip.mp4")], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        self.app.browser.reload()
        self.app.browser.focus_name("clip.mp4")

    def open_editor(self):
        self.press("f4")
        ed = self.app.layers[-1]
        self.assertIsInstance(ed, VideoEditorLayer)
        self.addCleanup(ed.close)
        return ed

    def row(self, ed, key):
        ed.cursor = [k for k, _ in ROWS].index(key)

    def wait_job(self):
        end = time.monotonic() + 30
        while self.app.files.busy and time.monotonic() < end:
            self.app.files.tick()
            time.sleep(0.01)
        self.app.draw()

    def made(self):
        return sorted(n for n in os.listdir(self.home) if n.startswith("clip-"))


class VideoEditorTests(VideoCase):
    def test_f4_opens_the_editor_with_the_facts(self):
        ed = self.open_editor()
        self.assertAlmostEqual(ed.info.duration, 6.0, delta=0.3)
        self.assertEqual(ed._row_value("start"), "0:00")
        self.assertEqual(ed._row_value("end"), "0:06")
        self.assertEqual((ed._row_value("sound"), ed._row_value("size"), ed._row_value("speed")), ("100 %", "as it is", "1×"))
        self.assertEqual(ed._row_value("go"), "")

    def test_times_move_by_one_and_ten_seconds_and_stay_valid(self):
        ed = self.open_editor()
        self.row(ed, "start")
        self.press("right", "right")
        self.assertEqual(ed._row_value("start"), "0:02")
        self.press("=")
        self.assertAlmostEqual(ed.plan.start, ed.info.duration - 0.5, delta=0.05)   # never past the end minus half a second
        ed.plan.start = 0.0
        self.row(ed, "end")
        self.press("left", "left")
        self.assertEqual(ed._row_value("end"), "0:04")
        self.press("-", "-")
        self.assertGreater(ed.plan.effective_end(ed.info), ed.plan.start)
        self.press("+", "+", "+")
        self.assertIsNone(ed.plan.end)                                         # back to the end: "to the end"

    def test_sound_size_speed_format_cycle(self):
        ed = self.open_editor()
        self.row(ed, "sound")
        self.press("left")
        self.assertEqual(ed._row_value("sound"), "50 %")
        self.press("left")
        self.assertEqual(ed._row_value("sound"), "muted")
        self.press("left")
        self.assertEqual(ed._row_value("sound"), "muted")                      # stops at the end of the list
        self.row(ed, "size")
        self.press("right", "right")
        self.assertEqual(ed._row_value("size"), "as it is")                    # 720 is not smaller than a 240p source
        self.row(ed, "speed")
        self.press("right", "right")
        self.assertEqual(ed._row_value("speed"), "1.5×")
        self.row(ed, "format")
        self.press("right")
        self.assertEqual(ed._row_value("format"), "an animated GIF")

    def test_make_a_trimmed_muted_copy_with_progress_and_the_list_shows_it(self):
        ed = self.open_editor()
        self.row(ed, "start")
        self.press("right")
        self.row(ed, "sound")
        self.press("left", "left")
        self.row(ed, "go")
        self.assertNotEqual(ed._row_value("go"), "")
        self.press("enter")
        self.wait_job()
        self.assertEqual(self.made(), ["clip-trimmed-muted.mp4"])
        info = ve.probe(self.home / "clip-trimmed-muted.mp4")
        self.assertFalse(info.has_audio)
        self.assertAlmostEqual(info.duration, 5.0, delta=0.6)
        self.assertEqual(self.app.browser.current.name, "clip-trimmed-muted.mp4")
        self.assertIn("Saved as", self.app._toast)
        self.assertEqual(sorted(n for n in os.listdir(self.home) if "part" in n), [])

    def test_gif(self):
        ed = self.open_editor()
        self.row(ed, "format")
        self.press("right")
        self.row(ed, "go")
        self.press("enter")
        self.wait_job()
        (name,) = self.made()
        self.assertTrue(name.endswith(".gif"))
        self.assertEqual((self.home / name).read_bytes()[:3], b"GIF")

    def test_nothing_to_change(self):
        ed = self.open_editor()
        self.row(ed, "go")
        self.press("enter")
        self.assertIn("Nothing to change", self.app._toast)
        self.assertEqual(self.made(), [])

    def test_a_frame_arrives_and_follows_the_row(self):
        ed = self.open_editor()
        for _ in range(100):
            self.app.draw()
            if ed.grabber.latest:
                break
            time.sleep(0.05)
        self.app.draw()
        self.assertIsNotNone(ed._surface)
        self.row(ed, "end")
        self.assertGreater(ed._frame_time(), 4)

    def test_escape_closes(self):
        self.open_editor()
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_a_broken_video_shows_a_message(self):
        (self.home / "bad.mp4").write_bytes(b"nope")
        self.app.browser.reload()
        self.app.browser.focus_name("bad.mp4")
        self.press("f4")
        ed = self.app.layers[-1]
        self.assertIsNone(ed.info)
        self.app.draw()
        self.press("escape")
        self.assertEqual(self.app.layers, [])

    def test_draws_everywhere(self):
        ed = self.open_editor()
        for key in skin_keys():
            self.app._set_look(key, list(skin_class(key).variants)[0])
            for w, h, ppi in ((1280, 720, 295), (720, 1280, 295), (320, 240, 96)):
                self.app.screen = pygame.display.set_mode((w, h))
                self.app.ppi = ppi
                self.app._apply_appearance()
                self.press("down", "down", "up", "end", "home")
                self.app.draw()


if __name__ == "__main__":
    unittest.main()
