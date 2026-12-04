"""Resuming a sound or video: the rule (2 min or more, not barely started, not finished), the 3 s rewind, the file."""
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media.index import MediaIndex
from kurokkuwa_media.playback_progress import MIN_LENGTH, PlaybackProgress
from kurokkuwa_media.progress import ProgressStore


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class RuleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "media.db"
        self.clock = Clock()
        self.index = self.open()
        self.p = PlaybackProgress(ProgressStore(self.index, self.clock))

    def open(self):
        index = MediaIndex(self.file)
        self.addCleanup(index.close)
        return index

    def test_a_new_file_starts_at_zero(self):
        self.assertEqual(self.p.resume_at("/a.mp4", 600), 0.0)

    def test_it_starts_three_seconds_before_the_place(self):
        self.p.record("/a.mp4", 125.0, 600)
        self.assertEqual(self.p.resume_at("/a.mp4", 600), 122.0)

    def test_a_short_file_is_never_remembered(self):
        self.p.record("/short.mp3", 60.0, MIN_LENGTH - 1)
        self.assertEqual(self.p.resume_at("/short.mp3", MIN_LENGTH - 1), 0.0)

    def test_barely_started_and_finished_are_forgotten(self):
        self.p.record("/a.mp4", 125.0, 600)
        self.p.record("/a.mp4", 9.0, 600)                       # rewound to the start: forgotten
        self.assertEqual(self.p.resume_at("/a.mp4", 600), 0.0)
        self.p.record("/a.mp4", 125.0, 600)
        self.p.record("/a.mp4", 0.95 * 600, 600)                # seen to the end: forgotten
        self.assertEqual(self.p.resume_at("/a.mp4", 600), 0.0)

    def test_a_changed_file_starts_over(self):
        self.p.record("/a.mp4", 125.0, 600)
        self.assertEqual(self.p.resume_at("/a.mp4", 601.5), 0.0)   # replaced by a longer one
        self.assertEqual(self.p.resume_at("/a.mp4", 600.4), 122.0)   # the same length within a second

    def test_the_place_survives_a_restart(self):
        self.p.record("/a.mp4", 300.0, 900)
        self.p.flush()
        again = PlaybackProgress(ProgressStore(self.open(), self.clock))
        self.assertEqual(again.resume_at("/a.mp4", 900), 297.0)

    def test_writes_are_spaced_while_playing_but_the_last_one_is_flushed(self):
        self.p.record("/a.mp4", 300.0, 900)                     # first write at once
        self.assertEqual(self.index.progress("/a.mp4").position, 300.0)
        self.clock.now += 2
        self.p.record("/a.mp4", 302.0, 900)                     # too soon: only in memory
        self.assertEqual(self.index.progress("/a.mp4").position, 300.0)
        self.assertEqual(self.p.resume_at("/a.mp4", 900), 299.0)   # but this app already uses it
        self.p.flush()
        self.assertEqual(self.index.progress("/a.mp4").position, 302.0)

    def test_forgetting_reaches_the_index(self):
        self.p.record("/a.mp4", 300.0, 900)
        self.p.flush()
        self.p.record("/a.mp4", 3.0, 900)                       # rewound to the start
        self.p.flush()
        self.assertIsNone(self.index.progress("/a.mp4"))


if __name__ == "__main__":
    unittest.main()
