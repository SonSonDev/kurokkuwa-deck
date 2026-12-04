import os
import tempfile
import time
import unittest
from pathlib import Path

from kurokkuwa_explorer.preview import PreviewData, PreviewLimits, PreviewManager, build_preview
from kurokkuwa_ui.panes import PROPORTIONS, effective_layout, plan, split_widths


class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)

    def write(self, name, data):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
        return p


class BuildTests(Tmp):
    def test_text_excerpt_with_truncation_notes(self):
        short = build_preview(self.write("a.txt", "one\ntwo\tx\r\nthree"))
        self.assertEqual((short.kind, short.text, short.note), ("text", ["one", "two    x", "three"], ""))
        long = build_preview(self.write("b.txt", "\n".join(str(i) for i in range(500))), PreviewLimits(text_lines=10))
        self.assertEqual((len(long.text), long.note), (10, "Showing the first 10 lines"))
        big = build_preview(self.write("c.txt", "x" * 100_000), PreviewLimits(text_bytes=1000))
        self.assertEqual(big.kind, "text")
        self.assertIn("first", big.note)

    def test_bad_encodings_never_crash(self):
        d = build_preview(self.write("latin.txt", b"caf\xe9 au lait\n"))
        self.assertEqual(d.kind, "text")
        self.assertIn("caf", d.text[0])

    def test_binary_and_empty_files_become_info(self):
        d = build_preview(self.write("blob.bin", b"\x00\x01\x02" * 100))
        self.assertEqual(d.kind, "info")
        self.assertIn("No preview", d.note)
        self.assertEqual(dict(d.info)["Type"], "File")
        e = build_preview(self.write("empty.txt", b""))
        self.assertEqual((e.kind, e.note), ("info", "Empty file"))

    def test_typed_files_without_a_viewer_yet(self):
        d = build_preview(self.write("song.flac", b"\x00" * 50))
        self.assertEqual(dict(d.info)["Type"], "Audio")

    def test_pictures_get_a_thumbnail_and_dimensions(self):
        from PIL import Image
        p = self.root / "pic.png"
        Image.new("RGB", (1200, 800), (200, 30, 30)).save(p)
        d = build_preview(p, PreviewLimits(thumb_px=256))
        self.assertEqual(d.kind, "image")
        w, h, raw = d.image
        self.assertEqual((w, h, len(raw)), (256, 171, 256 * 171 * 4))
        self.assertEqual(dict(d.info)["Dimensions"], "1200 × 800")
        self.assertEqual(dict(d.info)["Format"], "PNG")
        self.assertEqual(raw[:4], bytes([200, 30, 30, 255]))

    def test_jpeg_orientation_is_applied(self):
        from PIL import Image
        p = self.root / "rot.jpg"
        im = Image.new("RGB", (100, 50), (0, 200, 0))
        exif = Image.Exif()
        exif[0x0112] = 6                                    # rotated 90°: the displayed picture is 50 x 100
        im.save(p, exif=exif)
        d = build_preview(p)
        self.assertEqual(d.image[:2], (50, 100))

    def test_picture_limits_and_unreadable_pictures(self):
        from PIL import Image
        p = self.root / "pic.png"
        Image.new("RGB", (50, 50)).save(p)
        off = build_preview(p, PreviewLimits(images=False))
        self.assertEqual((off.kind, off.note), ("info", "Picture previews are turned off"))
        big = build_preview(p, PreviewLimits(max_image_bytes=10))
        self.assertIn("Too large", big.note)
        bad = build_preview(self.write("broken.jpg", b"not a jpeg"))
        self.assertEqual((bad.kind, bad.note), ("info", "This picture cannot be previewed"))

    def test_folders_list_their_content_dirs_first(self):
        self.write("d/b.txt", "x")
        self.write("d/a10.txt", "x")
        self.write("d/a2.txt", "x")
        (self.root / "d" / "sub").mkdir()
        d = build_preview(self.root / "d")
        self.assertEqual((d.kind, d.text), ("folder", ["sub/", "a2.txt", "a10.txt", "b.txt"]))
        self.assertEqual(d.subtitle, "4 items")
        self.assertEqual(dict(d.info)["Folders"], "1")
        self.assertEqual(dict(d.info)["Files"], "3")
        (self.root / "empty").mkdir()
        self.assertEqual(build_preview(self.root / "empty").note, "This folder is empty")

    def test_big_folders_are_capped(self):
        for i in range(30):
            self.write(f"d/f{i:02d}", "")
        d = build_preview(self.root / "d", PreviewLimits(folder_entries=5))
        self.assertEqual((len(d.text), d.note), (5, "Showing the first 5 items"))

    def test_links_special_and_missing(self):
        os.symlink("target", self.root / "ln")
        self.assertEqual(dict(build_preview(self.root / "ln").info)["Points to"], "target")
        os.mkfifo(self.root / "fifo")
        self.assertEqual(build_preview(self.root / "fifo").subtitle, "Special file")
        gone = build_preview(self.root / "ghost")
        self.assertEqual((gone.kind, gone.note), ("error", "This item no longer exists"))

    def test_unreadable_items(self):
        if os.geteuid() == 0:
            self.skipTest("root can read everything")
        p = self.write("locked.txt", "secret")
        os.chmod(p, 0)
        self.addCleanup(lambda: os.chmod(p, 0o644))
        self.assertEqual(build_preview(p).kind, "error")
        d = self.root / "closed"
        d.mkdir()
        os.chmod(d, 0)
        self.addCleanup(lambda: os.chmod(d, 0o755))
        self.assertEqual(build_preview(d).note, "Permission denied")


class ManagerTests(Tmp):
    def setUp(self):
        super().setUp()
        self.m = PreviewManager()
        self.addCleanup(self.m.stop)

    def test_request_then_get(self):
        p = self.write("a.txt", "hello")
        self.assertIsNone(self.m.get(p))
        self.m.request(p)
        self.assertTrue(self.m.wait_idle())
        self.assertEqual(self.m.get(p).text, ["hello"])
        before = self.m.builds
        self.m.request(p)                                  # cached: nothing to do
        self.m.wait_idle()
        self.assertEqual(self.m.builds, before)

    def test_a_changed_file_is_previewed_again(self):
        p = self.write("a.txt", "v1")
        self.m.request(p)
        self.m.wait_idle()
        time.sleep(0.01)
        self.write("a.txt", "version two")
        self.assertIsNone(self.m.get(p))                   # the cache key includes size and mtime
        self.m.request(p)
        self.m.wait_idle()
        self.assertEqual(self.m.get(p).text, ["version two"])

    def test_only_the_newest_request_is_worked_on(self):
        import threading
        gate = threading.Event()
        import kurokkuwa_explorer.preview as module
        real = module.build_preview
        seen = []
        def slow(path, limits):
            seen.append(Path(path).name)
            gate.wait(2)
            return real(path, limits)
        paths = [self.write(f"f{i}.txt", str(i)) for i in range(6)]
        module.build_preview = slow
        try:
            self.m.request(paths[0])
            for _ in range(200):                          # let the worker pick up the first one
                if seen:
                    break
                time.sleep(0.005)
            for p in paths[1:]:
                self.m.request(p)                          # these replace each other while the first is running
            gate.set()
            self.assertTrue(self.m.wait_idle())
        finally:
            module.build_preview = real
        self.assertEqual(seen, ["f0.txt", "f5.txt"])
        self.assertIsNotNone(self.m.get(paths[5]))

    def test_the_cache_is_bounded(self):
        m = PreviewManager(cache_size=3)
        self.addCleanup(m.stop)
        for i in range(6):
            m.request(self.write(f"f{i}.txt", str(i)))
            m.wait_idle()
        self.assertLessEqual(len(m._cache), 3)

    def test_a_bug_in_building_is_contained(self):
        import kurokkuwa_explorer.preview as module
        real = module.build_preview
        module.build_preview = lambda p, l: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            p = self.write("a.txt", "x")
            self.m.request(p)
            self.m.wait_idle()
            self.assertEqual(self.m.get(p).kind, "error")
        finally:
            module.build_preview = real
        p2 = self.write("b.txt", "y")
        self.m.request(p2)                                 # the thread survived
        self.assertTrue(self.m.wait_idle())
        self.assertEqual(self.m.get(p2).kind, "text")


class PaneLayoutTests(unittest.TestCase):
    def test_auto_follows_the_width(self):
        self.assertEqual(effective_layout("auto", 391), "single")       # portrait
        self.assertEqual(effective_layout("auto", 696), "preview")      # the uConsole in landscape
        self.assertEqual(effective_layout("auto", 1000), "columns")     # a large external screen

    def test_a_forced_layout_falls_back_when_it_cannot_fit(self):
        self.assertEqual(effective_layout("columns", 696), "columns")
        self.assertEqual(effective_layout("columns", 520), "preview")
        self.assertEqual(effective_layout("columns", 391), "single")
        self.assertEqual(effective_layout("dual", 391), "single")
        self.assertEqual(effective_layout("preview", 700), "preview")
        self.assertEqual(effective_layout("nonsense", 700), "preview")

    def test_plans_and_proportions(self):
        for layout, kinds in (("single", ["list"]), ("preview", ["list", "preview"]), ("columns", ["parent", "list", "preview"]), ("dual", ["list", "list2"])):
            for prop in PROPORTIONS:
                specs = plan(layout, 1000, prop)
                self.assertEqual([s.kind for s in specs], kinds)
                self.assertAlmostEqual(sum(s.weight for s in specs), 1.0)
        wide = plan("preview", 1000, "wide_list")
        self.assertGreater(wide[0].weight, plan("preview", 1000, "wide_preview")[0].weight)
        self.assertEqual([s.kind for s in plan("preview", 1000, "nope")], ["list", "preview"])

    def test_split_widths_cover_every_pixel(self):
        for total in (1280, 721, 333):
            for layout in ("single", "preview", "columns", "dual"):
                parts = split_widths(total, plan(layout, 1000))
                self.assertEqual(parts[0][0], 0)
                self.assertEqual(sum(w for _, w in parts), total)
                for (x, w), (x2, _) in zip(parts, parts[1:]):
                    self.assertEqual(x + w, x2)


if __name__ == "__main__":
    unittest.main()


class MediaPreviewTests(Tmp):
    """PDF, video and audio previews, with the real programs when they are installed and fakes otherwise."""

    def fake(self, outputs):
        import subprocess

        def run(cmd):
            out = outputs.get(cmd[0])
            if out is None:
                raise OSError("missing")
            return subprocess.CompletedProcess(cmd, 0, out, b"")
        return run

    def test_pdf_facts_and_first_page(self):
        from PIL import Image
        import io
        from kurokkuwa_media.media_preview import pdf_preview
        png = io.BytesIO()
        Image.new("RGB", (40, 60), "white").save(png, "PNG")
        run = self.fake({"pdfinfo": b"Title: Plan\nPages: 7\nPage size: 595 x 842 pts (A4)\n", "pdftoppm": png.getvalue()})
        made = pdf_preview(Path("x.pdf"), 512, True, run)
        self.assertEqual(dict(made.info), {"Title": "Plan", "Pages": "7", "Page size": "595 x 842 pts"})
        self.assertEqual(made.image[:2], (40, 60))

    def test_a_missing_tool_gives_nothing(self):
        from kurokkuwa_media.media_preview import audio_preview, pdf_preview, video_preview
        for fn in (pdf_preview, video_preview, audio_preview):
            self.assertIsNone(fn(Path("x"), 512, True, self.fake({})))

    def test_audio_tags_are_found_whatever_their_case(self):
        import json
        from kurokkuwa_media.media_preview import audio_preview
        probe = json.dumps({"streams": [{"codec_type": "audio", "codec_name": "flac", "sample_rate": "44100"}],
                            "format": {"duration": "185.4", "bit_rate": "900000", "tags": {"TITLE": "Umi", "Artist": "Genji"}}})
        made = audio_preview(Path("a.flac"), 512, True, self.fake({"ffprobe": probe.encode()}))
        info = dict(made.info)
        self.assertEqual((info["Title"], info["Artist"], info["Duration"], info["Sample rate"], info["Bitrate"]),
                         ("Umi", "Genji", "3:05", "44.1 kHz", "900 kb/s"))
        self.assertIsNone(made.image)  # no cover stream

    def test_video_facts(self):
        import json
        from kurokkuwa_media.media_preview import video_preview
        probe = json.dumps({"streams": [{"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                                         "avg_frame_rate": "30000/1001"}, {"codec_type": "audio", "codec_name": "aac"}],
                            "format": {"duration": "3725"}})
        info = dict(video_preview(Path("v.mp4"), 512, False, self.fake({"ffprobe": probe.encode()})).info)
        self.assertEqual((info["Duration"], info["Dimensions"], info["Frame rate"], info["Audio codec"]),
                         ("1:02:05", "1920 × 1080", "30 fps", "aac"))

    def test_unreadable_media_falls_back_to_plain_facts(self):
        d = build_preview(self.write("broken.mp4", b"\x00" * 50))
        self.assertEqual((d.kind, dict(d.info)["Type"]), ("info", "Video"))

    @unittest.skipUnless(__import__("shutil").which("ffmpeg"), "ffmpeg not installed")
    def test_real_video_and_audio(self):
        import subprocess
        v, a = self.root / "t.mp4", self.root / "t.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=2",
                        "-f", "lavfi", "-i", "sine=duration=2", "-shortest", str(v)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", "-metadata", "title=Bip", str(a)], check=True)
        dv, da = build_preview(v), build_preview(a)
        self.assertEqual(dv.kind, "image")
        self.assertEqual(dict(dv.info)["Dimensions"], "320 × 240")
        self.assertEqual((da.kind, dict(da.info)["Title"], dict(da.info)["Duration"]), ("info", "Bip", "0:02"))
