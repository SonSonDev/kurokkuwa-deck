import os
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from kurokkuwa_explorer import videoedit as ve
from kurokkuwa_explorer.videoedit import VideoError, VideoInfo, VideoPlan

INFO = VideoInfo(duration=10.0, width=1280, height=720, has_audio=True, fps=25)
NOAUDIO = VideoInfo(10.0, 1280, 720, False, 25)


class CommandTests(unittest.TestCase):
    def cmd(self, plan, info=INFO):
        return ve.build_command(Path("/v/in.mkv"), Path("/v/.out.part"), plan, info)

    def test_a_trim_alone_copies_the_streams(self):
        c = self.cmd(VideoPlan(start=2, end=5))
        self.assertIn("copy", c)
        self.assertEqual(c[c.index("-ss") + 1], "2.000")
        self.assertEqual(c[c.index("-t") + 1], "3.000")
        self.assertLess(c.index("-ss"), c.index("-i"))                       # seek before the input: quick

    def test_precise_trim_re_encodes(self):
        c = self.cmd(VideoPlan(start=2, end=5, precise_trim=True))
        self.assertNotIn("copy", c)
        self.assertIn("libx264", c)

    def test_size_speed_sound(self):
        c = self.cmd(VideoPlan(height=480, speed=2.0, volume=150))
        self.assertEqual(c[c.index("-vf") + 1], "scale=-2:480,setpts=PTS/2")
        self.assertEqual(c[c.index("-af") + 1], "atempo=2,volume=1.5")
        self.assertNotIn("-ss", c)

    def test_mute_and_missing_audio(self):
        self.assertIn("-an", self.cmd(VideoPlan(volume=0)))
        c = self.cmd(VideoPlan(speed=1.5), NOAUDIO)
        self.assertIn("-an", c)
        self.assertNotIn("-af", c)

    def test_no_upscaling_and_hardware_encoder(self):
        c = self.cmd(VideoPlan(height=1080, volume=50))                        # 1080 > 720: unchanged size
        self.assertNotIn("-vf", c)
        self.assertIn("h264_v4l2m2m", self.cmd(VideoPlan(volume=50, encoder="hardware")))

    def test_gif(self):
        c = self.cmd(VideoPlan(start=1, end=4, speed=2.0, gif=True))
        self.assertIn("-an", c)
        self.assertEqual(c[c.index("-f") + 1], "gif")
        vf = c[c.index("-vf") + 1]
        self.assertTrue(vf.startswith("setpts=PTS/2,fps=12,scale="))
        self.assertIn("palettegen", vf)
        self.assertNotIn("libx264", c)

    def test_plan_arithmetic(self):
        p = VideoPlan(start=2, end=8, speed=2.0)
        self.assertEqual(p.result_duration(INFO), 3.0)
        self.assertEqual(VideoPlan(start=2, end=99).effective_end(INFO), 10.0)
        self.assertFalse(VideoPlan().changed(INFO))
        for kw in ({"start": 1}, {"end": 5}, {"volume": 0}, {"speed": 2.0}, {"gif": True}, {"height": 480}):
            self.assertTrue(VideoPlan(**kw).changed(INFO), kw)
        self.assertFalse(VideoPlan(height=1080).changed(INFO))

    def test_names(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / "clip.mkv"
            plan = VideoPlan(start=1, volume=0, height=480, speed=2.0)
            self.assertEqual(ve.output_name(src, plan, INFO).name, "clip-trimmed-muted-480p-2x.mp4")
            self.assertEqual(ve.output_name(src, VideoPlan(gif=True), INFO).name, "clip-copy.gif")
            (Path(t) / "clip-copy.gif").write_text("x")
            self.assertEqual(ve.output_name(src, VideoPlan(gif=True), INFO).name, "clip-copy (1).gif")

    def test_format_time(self):
        self.assertEqual([ve.format_time(s) for s in (0, 5.4, 65, 3725)], ["0:00", "0:05", "1:05", "1:02:05"])


class ProbeTests(unittest.TestCase):
    def test_probe_parsing_and_errors(self):
        class R:
            def __init__(self, out, code=0, err=b""): self.stdout, self.returncode, self.stderr = out, code, err
        good = b'{"streams":[{"codec_type":"video","width":640,"height":360,"avg_frame_rate":"30000/1001"},{"codec_type":"audio"}],"format":{"duration":"12.5"}}'
        info = ve.probe("x", lambda c: R(good))
        self.assertEqual((info.duration, info.width, info.height, info.has_audio), (12.5, 640, 360, True))
        self.assertAlmostEqual(info.fps, 29.97, places=2)
        with self.assertRaises(VideoError) as cm:
            ve.probe("x", lambda c: R(b"", 1, b"Invalid data"))
        self.assertEqual(cm.exception.reason, "unreadable")
        with self.assertRaises(VideoError):
            ve.probe("x", lambda c: R(b'{"streams":[{"codec_type":"audio"}],"format":{}}'))
        with self.assertRaises(VideoError) as cm:
            ve.probe("x", lambda c: (_ for _ in ()).throw(FileNotFoundError("ffprobe")))
        self.assertEqual(cm.exception.reason, "missing_tool")


@unittest.skipUnless(ve.tools_available(), "ffmpeg is not installed")
class RealFfmpegTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.src = Path(cls.dir.name) / "clip.mp4"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=4:size=320x240:rate=15",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "15",
                        "-c:a", "aac", "-shortest", str(cls.src)], check=True, capture_output=True, stdin=subprocess.DEVNULL)
        cls.info = ve.probe(cls.src)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def out(self, name):
        return Path(self.dir.name) / name

    def leftovers(self):
        return [n for n in os.listdir(self.dir.name) if "kurokkuwa-part" in n]

    def test_probe_of_a_real_file(self):
        self.assertAlmostEqual(self.info.duration, 4.0, delta=0.3)
        self.assertEqual((self.info.width, self.info.height, self.info.has_audio), (320, 240, True))

    def test_trim_by_copy_is_quick_and_right(self):
        out = ve.make_copy(self.src, VideoPlan(start=1, end=3), info=self.info, dest=self.out("trim.mp4"))
        self.assertAlmostEqual(ve.probe(out).duration, 2.0, delta=1.1)             # keyframe-bound
        self.assertEqual(self.leftovers(), [])

    def test_mute_size_and_speed_together_with_progress(self):
        seen = []
        out = ve.make_copy(self.src, VideoPlan(volume=0, height=120, speed=2.0), info=self.info, dest=self.out("all.mp4"), progress=seen.append)
        info = ve.probe(out)
        self.assertEqual((info.height, info.has_audio), (120, False))
        self.assertAlmostEqual(info.duration, 2.0, delta=0.4)
        self.assertEqual(seen[-1], 1.0)
        self.assertTrue(all(0.0 <= f <= 1.0 for f in seen))

    def test_gif_export(self):
        out = ve.make_copy(self.src, VideoPlan(start=0, end=2, gif=True), info=self.info, dest=self.out("a.gif"))
        self.assertEqual(out.read_bytes()[:6], b"GIF89a")
        self.assertEqual(self.leftovers(), [])

    def test_cancel_leaves_nothing(self):
        flag = threading.Event()
        flag.set()
        with self.assertRaises(VideoError) as cm:
            ve.make_copy(self.src, VideoPlan(volume=0), info=self.info, dest=self.out("c.mp4"), cancel=flag)
        self.assertEqual(cm.exception.reason, "cancelled")
        self.assertFalse(self.out("c.mp4").exists())
        self.assertEqual(self.leftovers(), [])

    def test_a_bad_input_reports_ffmpeg_message_and_leaves_nothing(self):
        bad = self.out("bad.mp4")
        bad.write_bytes(b"not a video")
        with self.assertRaises(VideoError) as cm:
            ve.make_copy(bad, VideoPlan(volume=0), info=self.info, dest=self.out("b.mp4"))
        self.assertEqual(cm.exception.reason, "failed")
        self.assertEqual(self.leftovers(), [])

    def test_the_original_is_untouched(self):
        before = self.src.read_bytes()
        ve.make_copy(self.src, VideoPlan(volume=50), info=self.info, dest=self.out("v.mp4"))
        self.assertEqual(self.src.read_bytes(), before)

    def test_a_frame_can_be_grabbed(self):
        (w, h), rgb = ve.grab_frame(self.src, 1.0, width=160)
        self.assertEqual((w, h, len(rgb)), (160, 120, 160 * 120 * 3))
        self.assertIsNone(ve.grab_frame(self.out("missing.mp4"), 0))


if __name__ == "__main__":
    unittest.main()
