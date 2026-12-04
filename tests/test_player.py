"""The media player: the engine with fake processes and sound, then the layer, then real ffmpeg when it is installed."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kurokkuwa_media.player_engine import BYTES_PER_SECOND, MediaInfo, PlayerEngine, fit_size
from kurokkuwa_media.player_layer import PlayerLayer
from kurokkuwa_ui.layers import CLOSE
from kurokkuwa_ui.metrics import make_metrics
from kurokkuwa_ui.painter import Painter
from kurokkuwa_ui.skin import make_skin


class FakeSink:
    """Sound that 'plays' as fast as the test says: `heard` seconds."""

    def __init__(self):
        self.heard, self.written, self.paused, self.flushes, self.volume, self.closed = 0.0, 0, False, 0, 1.0, False
        self.pending = 0

    def write(self, data, alive):
        self.written += len(data)
        self.pending += len(data)

    def played(self):
        return self.heard

    def drained(self):
        return self.pending == 0

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def flush(self):
        self.heard, self.flushes, self.pending = 0.0, self.flushes + 1, 0

    def set_volume(self, volume):
        self.volume = volume

    def close(self):
        self.closed = True


class FakeProc:
    """A process whose stdout is a fixed byte string."""
    commands: list = []

    def __init__(self, cmd, **kw):
        FakeProc.commands.append(cmd)
        w = h = 0
        data = b""
        if "rawvideo" in cmd:
            size = next(c for c in cmd if c.startswith("fps=")).split("scale=")[1]
            w, h = (int(x) for x in size.split(":"))
            data = b"".join(bytes([i]) * (w * h * 3) for i in range(1, 6))        # five frames, numbered 1..5
        elif "s16le" in cmd:
            data = b"\x01\x00" * int(BYTES_PER_SECOND * 0.3 // 2)                 # 0.3 s of sound
        self.stdout = io.BytesIO(data)
        self.killed = False

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        return 0


def wait_for(cond, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return False


class FitTests(unittest.TestCase):
    def test_sizes_are_even_and_never_enlarged(self):
        self.assertEqual(fit_size(1920, 1080, 640, 640), (640, 360))
        self.assertEqual(fit_size(100, 50, 640, 640), (100, 50))
        self.assertEqual(fit_size(1080, 1920, 640, 640), (360, 640))
        self.assertEqual(fit_size(333, 187, 200, 200), (200, 112))


class EngineTests(unittest.TestCase):
    def setUp(self):
        FakeProc.commands = []
        self.now = [100.0]
        self.info = MediaInfo(60.0, 64, 48, 25.0, has_audio=True, has_video=True)

    def engine(self, info=None, sink=None, **kw):
        e = PlayerEngine(Path("/x/film.mp4"), info or self.info, sink, max_size=(64, 64), fps=10, popen=FakeProc, now=lambda: self.now[0], **kw)
        self.addCleanup(e.close)
        return e

    def test_the_clock_is_the_sound_and_frames_follow_it(self):
        sink = FakeSink()
        e = self.engine(sink=sink)
        e.start(10.0)
        self.assertTrue(wait_for(lambda: len(e._frames) == 5))
        self.assertEqual(e.position(), 10.0)
        self.assertEqual(e.frame()[2][:1], b"\x01")           # the first picture is due at its own time
        sink.heard = 0.25                                       # 0.25 s later: pictures at 0.0, 0.1, 0.2 s are due, the last wins
        w, h, data = e.frame()
        self.assertEqual((w, h, data[:1]), (64, 48, b"\x03"))
        self.assertAlmostEqual(e.position(), 10.25)

    def test_without_sound_the_wall_clock_runs_and_pausing_stops_it(self):
        e = self.engine(info=MediaInfo(60.0, 64, 48, 25.0, has_audio=False, has_video=True))
        e.start(0.0)
        self.now[0] += 2.0
        self.assertAlmostEqual(e.position(), 2.0)
        e.set_playing(False)
        self.now[0] += 5.0
        self.assertAlmostEqual(e.position(), 2.0)
        e.set_playing(True)
        self.now[0] += 1.0
        self.assertAlmostEqual(e.position(), 3.0)

    def test_pausing_pauses_the_sound(self):
        sink = FakeSink()
        e = self.engine(sink=sink)
        e.start(0.0)
        e.set_playing(False)
        self.assertTrue(sink.paused)
        e.set_playing(True)
        self.assertFalse(sink.paused)

    def test_seeking_restarts_both_decoders_at_the_new_time(self):
        sink = FakeSink()
        e = self.engine(sink=sink)
        e.start(0.0)
        wait_for(lambda: len(FakeProc.commands) == 2)
        FakeProc.commands.clear()
        e.seek(30.0)
        self.assertEqual(len(FakeProc.commands), 2)
        self.assertTrue(all(c[c.index("-ss") + 1] == "30.000" for c in FakeProc.commands))
        self.assertEqual(sink.flushes, 2)                        # at the start and at the seek
        self.assertEqual(e.position(), 30.0)
        e.seek(9999)                                             # beyond the end: stays inside the file
        self.assertLess(e.position(), 60.0)
        e.seek(-5)
        self.assertEqual(e.position(), 0.0)

    def test_stale_frames_of_the_old_position_are_dropped(self):
        e = self.engine(sink=FakeSink())
        e.start(0.0)
        wait_for(lambda: len(e._frames) == 5)
        e.seek(20.0)
        shown = e._shown
        self.assertTrue(shown is None or shown[0] >= 20.0)      # nothing from before the seek stays on screen
        wait_for(lambda: len(e._frames) + (shown is not None) >= 5)
        self.assertTrue(all(pts >= 20.0 for pts, _ in e._frames))

    def test_volume_is_kept_between_seeks(self):
        sink = FakeSink()
        e = self.engine(sink=sink)
        e.start(0.0)
        e.set_volume(0.4)
        e.seek(5)
        self.assertEqual(sink.volume, 0.4)
        self.assertEqual(e.set_volume(3), 1.0)

    def test_the_end_is_noticed_once_everything_was_read_and_played(self):
        sink = FakeSink()
        e = self.engine(sink=sink)
        e.start(0.0)
        wait_for(lambda: all(e._done.values()))
        self.assertFalse(e.ended)                               # sound still queued
        sink.pending = 0
        self.assertTrue(e.ended)

    def test_closing_stops_everything(self):
        sink = FakeSink()
        e = self.engine(sink=sink)
        e.start(0.0)
        e.close()
        self.assertTrue(sink.closed)

    def test_a_missing_ffmpeg_is_an_error_not_a_crash(self):
        def broken(cmd, **kw):
            raise FileNotFoundError("ffmpeg")
        e = PlayerEngine(Path("x"), self.info, FakeSink(), popen=broken)
        e.start(0.0)
        self.assertIn("ffmpeg", e.error)
        self.assertTrue(e.ended)


class LayerTests(unittest.TestCase):
    def setUp(self):
        FakeProc.commands = []
        self.now = [100.0]
        self.sink = FakeSink()
        self.settings = {"playback.seek_step": "10", "playback.video_size": "64", "playback.video_fps": "10", "playback.autoplay_next": True,
                    "playback.resume": True}.get
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.progress_file = Path(tmp.name) / "media.db"
        self.duration = [60.0]                                   # a test may make the files longer than the 2 minutes of the resume rule
        self.files = []
        for name in ("a.mp4", "b.mp3", "c.mp4"):
            p = Path(tmp.name) / name
            p.write_bytes(b"x")
            self.files.append(str(p))
        import kurokkuwa_media.player_layer as pl
        info = lambda path: MediaInfo(self.duration[0], 64, 48, 25.0, has_audio=True, has_video=not str(path).endswith(".mp3"))
        patcher = unittest.mock.patch.object(pl, "probe_media", info)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher = unittest.mock.patch.object(pl, "audio_preview", lambda *a, **k: None)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.screen = pygame.display.set_mode((640, 360))

    def store(self):
        """A progress store on this test's own index file (a second call is like another run of the player)."""
        from kurokkuwa_media.index import MediaIndex
        from kurokkuwa_media.progress import ProgressStore
        index = MediaIndex(self.progress_file)
        self.addCleanup(index.close)
        return ProgressStore(index)

    def layer(self, index=0, progress=None, settings=None):
        layer = PlayerLayer(self.files, index, settings or self.settings, sink_factory=lambda: self.sink, popen=FakeProc,
                            now=lambda: self.now[0], progress=progress)
        self.addCleanup(layer.close)
        return layer

    def draw(self, layer):
        skin = make_skin("silkscreen", "")
        layer.draw(Painter(self.screen, skin, make_metrics(640, 360, 160, 1.0)))

    def test_a_long_file_resumes_a_few_seconds_before_where_it_was_left(self):
        from kurokkuwa_media.playback_progress import PlaybackProgress
        self.duration[0] = 600.0
        progress = PlaybackProgress(self.store())
        progress.record(self.files[0], 125.0, 600.0)
        layer = self.layer(0, progress)
        self.assertAlmostEqual(layer.position(), 122.0, delta=1.0)
        self.assertIn("2:02", layer._overlay[0])                    # "Resumed at 2:02"

    def test_closing_remembers_the_place(self):
        from kurokkuwa_media.playback_progress import PlaybackProgress
        self.duration[0] = 600.0
        progress = PlaybackProgress(self.store())
        layer = self.layer(0, progress)
        layer._seek_to(300.0)
        self.now[0] += 1.0                                          # the keys paused: the seek is applied at the next draw
        self.draw(layer)
        layer.close()
        again = PlaybackProgress(self.store())
        self.assertAlmostEqual(again.resume_at(self.files[0], 600.0), 297.0, delta=1.5)

    def test_a_short_file_or_the_setting_off_starts_at_zero(self):
        from kurokkuwa_media.playback_progress import PlaybackProgress
        progress = PlaybackProgress(self.store())
        progress.record(self.files[0], 125.0, 600.0)
        self.assertAlmostEqual(self.layer(0, progress).position(), 0.0, delta=1.0)   # the file is 60 s here: too short
        self.duration[0] = 600.0
        off = {**{k: self.settings(k) for k in ("playback.seek_step", "playback.video_size", "playback.video_fps")},
               "playback.resume": False}.get
        self.assertAlmostEqual(self.layer(0, progress, off).position(), 0.0, delta=1.0)

    def test_it_starts_playing_and_draws(self):
        layer = self.layer()
        wait_for(lambda: len(layer.engine._frames) == 5)
        self.draw(layer)
        self.sink.heard = 0.2
        self.draw(layer)
        self.assertTrue(layer.engine.playing)

    def test_background_keeps_the_sound_playing_after_the_screen_closes(self):
        layer = self.layer(0)
        wait_for(lambda: layer.engine is not None)
        layer.info = MediaInfo(60.0, 0, 0, 0.0, has_audio=True, has_video=False)
        self.assertEqual(layer.handle("player.background"), CLOSE)
        self.assertTrue(layer.backgrounded and layer.closed)
        self.assertIsNotNone(layer.engine)                       # not released: the sound goes on
        self.assertIn(layer.path.name, layer.background_label())
        layer.handle("player.toggle")
        self.assertTrue(layer.background_label().startswith("⏸"))

    def test_a_video_cannot_go_to_the_background(self):
        layer = self.layer(0)
        wait_for(lambda: layer.engine is not None)
        layer.info = MediaInfo(60.0, 64, 48, 25.0, has_audio=True, has_video=True)
        self.assertIsNone(layer.handle("player.background"))
        self.assertFalse(layer.closed)

    def test_bars_hide_by_themselves_while_playing_and_the_key_overrides(self):
        layer = self.layer(0)
        wait_for(lambda: layer.engine is not None)
        self.assertTrue(layer.bars)                              # just opened
        self.now[0] += 10.0
        self.assertFalse(layer.bars)                             # playing: the picture has the whole screen
        layer.handle("player.restart")
        self.assertTrue(layer.bars)                              # any key brings them back for a moment
        self.now[0] += 10.0
        layer.engine.set_playing(False)
        self.assertTrue(layer.bars)                              # paused: shown
        layer.handle("player.fullscreen")
        self.assertFalse(layer.bars)                             # the bars key wins

    def test_bars_setting_always_and_never(self):
        for mode, expected in (("always", True), ("never", False)):
            self.settings = {**{"playback.seek_step": "10", "playback.video_size": "64", "playback.video_fps": "10"}, "playback.bars": mode}.get
            layer = self.layer(0)
            self.now[0] += 10.0
            self.assertEqual(layer.bars, expected)

    def test_space_pauses_and_resumes(self):
        layer = self.layer()
        layer.handle("player.toggle")
        self.assertFalse(layer.engine.playing)
        self.draw(layer)                                         # the bar says Paused
        layer.handle("player.toggle")
        self.assertTrue(layer.engine.playing)

    def test_seeking_waits_for_the_keys_to_pause(self):
        layer = self.layer()
        wait_for(lambda: len(FakeProc.commands) == 2)
        FakeProc.commands.clear()
        for _ in range(3):
            layer.handle("player.forward")
        self.assertEqual(layer.position(), 30.0)                 # shown at once
        self.draw(layer)
        self.assertEqual(FakeProc.commands, [])                  # but the decoders did not restart yet
        self.now[0] += 1.0
        self.draw(layer)
        self.assertEqual(len(FakeProc.commands), 2)
        self.assertEqual(layer.engine.position(), 30.0)

    def test_seek_never_leaves_the_file(self):
        layer = self.layer()
        layer.handle("player.back")
        self.assertEqual(layer.position(), 0.0)
        for _ in range(10):
            layer.handle("player.forward_big")
        self.assertLess(layer.position(), 60.0)

    def test_volume_and_mute(self):
        layer = self.layer()
        layer.handle("player.quieter")
        self.assertEqual(layer.engine.volume, 0.9)
        layer.handle("player.mute")
        self.assertEqual(self.sink.volume, 0.0)
        layer.handle("player.louder")
        self.assertEqual(self.sink.volume, 1.0)                  # a volume key also un-mutes
        for _ in range(20):
            layer.handle("player.quieter")
        self.assertEqual(layer.volume, 0.0)

    def test_next_and_previous_files(self):
        layer = self.layer()
        layer.handle("player.next")
        self.assertEqual(layer.path.name, "b.mp3")
        self.draw(layer)                                         # a sound shows its title instead of a picture
        layer.handle("player.next")
        layer.handle("player.next")                              # the last one stays
        self.assertEqual(layer.path.name, "c.mp4")
        layer.handle("player.prev")                              # just opened: goes to the previous file
        self.assertEqual(layer.path.name, "b.mp3")

    def test_previous_first_rewinds(self):
        layer = self.layer(1)
        layer.handle("player.forward")
        self.now[0] += 1
        self.draw(layer)
        self.sink.heard = 10.0
        layer.handle("player.prev")
        self.assertEqual(layer.path.name, "b.mp3")
        self.assertEqual(layer.position(), 0.0)

    def test_the_next_file_starts_by_itself(self):
        layer = self.layer()
        wait_for(lambda: all(layer.engine._done.values()))
        self.sink.pending = 0
        self.draw(layer)
        self.assertEqual(layer.path.name, "b.mp3")

    def test_autoplay_can_be_turned_off(self):
        self.settings = {"playback.seek_step": "10", "playback.video_size": "64", "playback.video_fps": "10", "playback.autoplay_next": False}.get
        layer = self.layer()
        wait_for(lambda: all(layer.engine._done.values()))
        self.sink.pending = 0
        self.draw(layer)
        self.assertEqual(layer.path.name, "a.mp4")

    def test_close_releases_the_sound(self):
        layer = self.layer()
        self.assertEqual(layer.handle("player.close"), "close")
        self.assertTrue(self.sink.closed)
        layer.close()                                            # closing twice is harmless

    def test_every_skin_draws_it(self):
        from kurokkuwa_ui.skin import skin_class, skin_keys
        layer = self.layer()
        wait_for(lambda: len(layer.engine._frames) == 5)
        layer.handle("player.info")
        for key in skin_keys():
            for variant in skin_class(key).variants:
                layer.draw(Painter(self.screen, make_skin(key, variant), make_metrics(640, 360, 160, 1.0)))


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class RealFfmpegTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.video = Path(tmp.name) / "t.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=3",
                        "-f", "lavfi", "-i", "sine=duration=3", "-shortest", str(self.video)], check=True)

    def test_frames_and_sound_flow_and_seeking_works(self):
        from kurokkuwa_media.player_engine import probe_media
        info = probe_media(self.video)
        self.assertEqual((info.width, info.height, info.has_audio, info.has_video), (160, 120, True, True))
        self.assertAlmostEqual(info.duration, 3.0, delta=0.3)

        class Clock(FakeSink):                                   # sound that plays in real time while resumed
            def __init__(self):
                super().__init__()
                self.t0 = time.monotonic()

            def played(self):
                return min(time.monotonic() - self.t0, 3.0)

            def flush(self):
                super().flush()
                self.t0 = time.monotonic()

        sink = Clock()
        e = PlayerEngine(self.video, info, sink, max_size=(160, 160), fps=10)
        self.addCleanup(e.close)
        e.start(0.0)
        self.assertTrue(wait_for(lambda: e.frame() is not None, 10))
        w, h, data = e.frame()
        self.assertEqual((w, h, len(data)), (160, 120, 160 * 120 * 3))
        self.assertTrue(wait_for(lambda: sink.written > 0, 10))       # the sound decoder starts a little later than the picture
        e.seek(2.0)
        self.assertTrue(wait_for(lambda: e.frame() is not None, 10))
        self.assertGreaterEqual(e.position(), 2.0)
        time.sleep(0.2)
        self.assertGreater(e._frames[0][0] if e._frames else 2.0, 1.9)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class MixerSinkTests(unittest.TestCase):
    def test_sound_reaches_the_mixer_and_the_clock_advances(self):
        from kurokkuwa_media.player_audio import MixerSink
        sink = MixerSink()
        self.addCleanup(sink.close)
        chunk = b"\x00\x10" * int(BYTES_PER_SECOND * 0.1 // 2)
        for _ in range(4):
            sink.write(chunk, lambda: True)
        self.assertTrue(wait_for(lambda: sink.played() > 0.05, 5))
        sink.pause()
        before = sink.played()
        time.sleep(0.3)
        self.assertAlmostEqual(sink.played(), before, delta=0.11)
        sink.flush()
        self.assertEqual(sink.played(), 0.0)
        self.assertTrue(sink.drained())


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not installed")
class InTheExplorerTests(unittest.TestCase):
    """Enter on a sound or video opens the player over the folder; Escape comes back."""

    def setUp(self):
        from test_layouts import LayoutCase

        class Case(LayoutCase):
            def runTest(self):
                pass
        self.case = Case()
        self.case.setUp()
        self.addCleanup(self.case.tearDown)
        self.app, home = self.case.app, self.case.home
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=96x64:rate=10:duration=2",
                        "-f", "lavfi", "-i", "sine=duration=2", "-shortest", str(home / "clip.mp4")], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", str(home / "tone.mp3")], check=True)
        self.app.browser.reload()

    def test_enter_opens_the_player_and_escape_closes_it(self):
        self.app.browser.focus_name("clip.mp4")
        self.case.press("enter")
        layer = self.app.layers[-1]
        self.assertIsInstance(layer, PlayerLayer)
        self.assertEqual([Path(p).name for p in layer.playlist], ["clip.mp4", "tone.mp3"])
        self.assertTrue(wait_for(lambda: layer.engine.frame() is not None, 10))
        self.case.press("space")                                 # the keymap reaches the player
        self.assertFalse(layer.engine.playing)
        self.case.press("shift+/")                               # the help lists the player's keys
        self.case.press("escape")
        self.case.press("escape")
        self.assertEqual(self.app.layers, [])
        self.assertTrue(layer.closed)

    def test_the_system_player_is_used_when_the_setting_is_off(self):
        launched = []
        self.app.nav.spawn = lambda cmd, **kw: launched.append(cmd)   # never start a real program from a test
        self.app.settings_store.set("playback.enabled", False)
        self.app.browser.focus_name("tone.mp3")
        self.case.press("enter")
        self.assertEqual(self.app.layers, [])
        self.assertTrue(any("tone.mp3" in str(part) for part in launched))


class SharedMixerTests(unittest.TestCase):
    """A video opened over the music kept in the background: closing the old sink must not break the new one."""

    def test_closing_one_sink_leaves_the_other_playing(self):
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        from kurokkuwa_media.player_audio import MixerSink
        old, new = MixerSink(), MixerSink()
        self.addCleanup(new.close)
        self.assertNotEqual(old._channel_id, new._channel_id)
        old.close()
        self.assertIsNotNone(pygame.mixer.get_init())
        new.write(b"\0" * int(BYTES_PER_SECOND * 0.1), lambda: True)
        wait_for(lambda: new.played() > 0.05)

    def test_the_last_sink_frees_the_sound_card(self):
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        from kurokkuwa_media.player_audio import MixerSink
        sink = MixerSink()
        sink.close()
        self.assertIsNone(pygame.mixer.get_init())
