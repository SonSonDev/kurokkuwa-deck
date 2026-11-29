"""Resuming a sound or video: the rule (2 min or more, not barely started, not finished), the 3 s rewind, the file."""
import json
import tempfile
import unittest
from pathlib import Path

from zettai_explorer.playback_progress import KEEP, MIN_LENGTH, PlaybackProgress


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class RuleTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = Path(tmp.name) / "p.json"
        self.clock = Clock()
        self.p = PlaybackProgress(self.file, self.clock)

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
        again = PlaybackProgress(self.file, self.clock)
        self.assertEqual(again.resume_at("/a.mp4", 900), 297.0)

    def test_writes_are_spaced_while_playing_but_the_last_one_is_flushed(self):
        self.p.record("/a.mp4", 300.0, 900)                     # first write at once
        first = self.file.read_text()
        self.clock.now += 2
        self.p.record("/a.mp4", 302.0, 900)                     # too soon: not written
        self.assertEqual(self.file.read_text(), first)
        self.p.flush()
        self.assertEqual(json.loads(self.file.read_text())["/a.mp4"]["at"], 302.0)

    def test_only_the_last_files_are_kept(self):
        for i in range(KEEP + 5):
            self.clock.now += 1
            self.p.record(f"/f{i}.mp4", 300.0, 900)
        self.p.flush()
        saved = json.loads(self.file.read_text())
        self.assertEqual(len(saved), KEEP)
        self.assertNotIn("/f0.mp4", saved)
        self.assertIn(f"/f{KEEP + 4}.mp4", saved)

    def test_odd_content_is_ignored(self):
        self.file.write_text(json.dumps({"/a": {"at": "x"}, "/b": 3, "/c": {"at": 50, "duration": 600}}))
        p = PlaybackProgress(self.file, self.clock)
        self.assertEqual(p.resume_at("/a", 600), 0.0)
        self.assertEqual(p.resume_at("/c", 600), 47.0)
        self.file.write_text("not json")
        self.assertEqual(PlaybackProgress(self.file, self.clock).resume_at("/c", 600), 0.0)


if __name__ == "__main__":
    unittest.main()
