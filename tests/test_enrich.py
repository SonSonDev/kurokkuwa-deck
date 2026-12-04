"""Enrichment: facts read from the files (comic pages, durations and tags), trickled in without ever stopping on a bad file."""
import io
import json
import shutil
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path

from kurokkuwa_media.enrich import Enricher, facts_for
from kurokkuwa_media.index import Item, MediaIndex


def probe_data(duration="200.5", tags=None, video=None):
    streams = [{"codec_type": "audio"}]
    if video:
        streams.append({"codec_type": "video", "width": video[0], "height": video[1]})
    return {"streams": streams, "format": {"duration": duration, "tags": tags or {}}}


class FactsTests(unittest.TestCase):
    def test_comics_count_their_pages(self):
        self.assertEqual(facts_for("comics", "/x.cbz", pages=lambda p: 24), {"meta": {"pages": 24}})
        self.assertIsNone(facts_for("comics", "/x.cbz", pages=lambda p: 0))                 # empty or damaged
        self.assertIsNone(facts_for("comics", "/x.cbz", pages=lambda p: (_ for _ in ()).throw(OSError("bad"))))

    def test_music_tags_override_the_guess_from_the_name(self):
        f = facts_for("music", "/a.mp3", probe=lambda p: probe_data(tags={"TITLE": "Real Title", "Album": "The Album", "ARTIST": "Someone",
                                                                          "track": "7/12", "date": "1999"}))
        self.assertEqual((f["duration"], f["title"], f["series"], f["number"]), (200.5, "Real Title", "The Album", 7.0))
        self.assertEqual(f["meta"], {"artist": "Someone", "date": "1999"})

    def test_a_video_gives_its_picture_size(self):
        f = facts_for("videos", "/v.mkv", probe=lambda p: probe_data("3600", video=(1920, 1080)))
        self.assertEqual((f["duration"], f["width"], f["height"]), (3600.0, 1920, 1080))

    def test_an_unreadable_file_gives_none(self):
        self.assertIsNone(facts_for("music", "/a.mp3", probe=lambda p: None))
        self.assertIsNone(facts_for("videos", "/v.mkv", probe=lambda p: {}))

    def test_pictures_have_nothing_more_to_read_yet(self):
        self.assertEqual(facts_for("pictures", "/p.jpg"), {})


class Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name)
        self.db = self.r / "media.db"
        self.index = MediaIndex(self.db)
        self.addCleanup(self.index.close)

    def add(self, *names, kind="music", mtime=1.0):
        self.index.upsert([Item(f"/lib/{n}", kind, "/lib", 5, mtime + i, title=n) for i, n in enumerate(names)])

    def run_enricher(self, **kw):
        kw.setdefault("probe", lambda p: probe_data(tags={"title": f"T-{p.name}"}))
        e = Enricher(self.db, kw.pop("kind", "music"), **kw).start()
        self.assertTrue(e.wait(), "the enrichment did not end")
        return e


class EnricherTests(Tmp):
    def test_every_item_is_read_once_and_marked(self):
        self.add("a.mp3", "b.mp3", "c.mp3")
        e = self.run_enricher()
        self.assertEqual((e.done, e.failed, e.error), (3, 0, ""))
        got = self.index.item("/lib/b.mp3")
        self.assertEqual((got.title, got.duration, got.meta["probed"]), ("T-b.mp3", 200.5, 1))
        self.assertEqual(self.index.unprobed("music"), [])
        again = self.run_enricher()                                  # nothing left to do
        self.assertEqual((again.done, again.failed), (0, 0))

    def test_a_bad_file_is_marked_and_never_retried_nor_blocks_the_others(self):
        self.add("ok.mp3", "bad.mp3", "boom.mp3")

        def probe(path):
            if path.name == "boom.mp3":
                raise RuntimeError("ffprobe crashed")
            return None if path.name == "bad.mp3" else probe_data()
        e = self.run_enricher(probe=probe)
        self.assertEqual((e.done, e.failed), (1, 2))
        self.assertEqual(self.index.item("/lib/bad.mp3").meta, {"probed": 0})
        self.assertEqual(self.index.unprobed("music"), [])

    def test_the_newest_come_first_and_the_ones_on_screen_before_them(self):
        self.add("old.mp3", "mid.mp3", "new.mp3")                     # mtimes 1, 2, 3
        self.assertEqual([i.title for i in self.index.unprobed("music")], ["new.mp3", "mid.mp3", "old.mp3"])
        self.assertEqual([i.title for i in self.index.unprobed("music", 2, ["/lib/old.mp3"])], ["old.mp3", "new.mp3"])
        self.assertEqual(len(self.index.unprobed("music", 1)), 1)

    def test_it_reads_in_the_order_it_is_told_to(self):
        self.add("a.mp3", "b.mp3", "c.mp3")
        order = []
        self.run_enricher(probe=lambda p: order.append(p.name) or probe_data(), first=lambda: ["/lib/a.mp3"])
        self.assertEqual(order[0], "a.mp3")

    def test_cancel_stops_early(self):
        self.add(*[f"{i:02d}.mp3" for i in range(60)])
        e = Enricher(self.db, "music", probe=lambda p: probe_data())
        e.cancel()
        e.start()
        self.assertTrue(e.wait())
        self.assertEqual(e.done, 0)

    def test_only_its_own_kind_is_read(self):
        self.add("a.mp3")
        self.add("v.mkv", kind="videos")
        self.run_enricher()
        self.assertEqual(len(self.index.unprobed("videos")), 1)

    def test_a_forgotten_item_is_ignored(self):
        self.add("a.mp3")
        index = self.index
        index.set_facts("/lib/never-added.mp3", {"title": "x"})       # no error, nothing created
        self.assertIsNone(index.item("/lib/never-added.mp3"))

    def test_a_bad_kind_is_refused_and_a_broken_index_is_reported(self):
        with self.assertRaises(ValueError):
            Enricher(self.db, "books")
        e = Enricher("/proc/nope/x.db", "music").start()
        self.assertTrue(e.wait())
        self.assertTrue(e.error)


class RealFilesTests(Tmp):
    """With the real tools, on small files made here."""
    def test_a_real_comic_archive_counts_its_pages(self):
        path = self.r / "book.cbz"
        from PIL import Image
        with zipfile.ZipFile(path, "w") as z:
            for i in range(1, 5):
                buf = io.BytesIO()
                Image.new("RGB", (8, 8)).save(buf, "PNG")
                z.writestr(f"{i:02d}.png", buf.getvalue())
        self.assertEqual(facts_for("comics", str(path)), {"meta": {"pages": 4}})

    @unittest.skipUnless(shutil.which("ffprobe"), "ffprobe is not installed")
    def test_a_real_sound_gives_its_duration(self):
        path = self.r / "tone.wav"
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\x00\x00" * 8000 * 2)                       # two seconds of silence
        f = facts_for("music", str(path))
        self.assertAlmostEqual(f["duration"], 2.0, delta=0.1)


if __name__ == "__main__":
    unittest.main()
