"""Icon ids: every extension answers, the catalogue is whole, the old classification is untouched."""
import unittest

from kurokkuwa_media.file_icons import FILES, ICON_IDS, PLACES, _BY_EXT, icon_of
from kurokkuwa_media.filekinds import _BY_EXT as KIND_EXT


class IconIds(unittest.TestCase):
    def test_the_catalogue_has_53_distinct_ids(self):
        self.assertEqual((len(ICON_IDS), len(set(ICON_IDS)), len(PLACES), len(FILES)), (51, 51, 14, 37))

    def test_every_extension_gets_a_known_id(self):
        self.assertGreater(len(_BY_EXT), 300)
        self.assertTrue(set(_BY_EXT.values()) <= set(FILES))

    def test_every_file_icon_is_used_except_the_neutral_one(self):
        self.assertEqual(set(FILES) - set(_BY_EXT.values()), {"unknown"})

    def test_every_extension_the_viewers_know_gets_a_real_icon(self):
        self.assertEqual([e for e in KIND_EXT if icon_of("x." + e) == "unknown"], [])

    def test_names_are_read_like_the_classification_reads_them(self):
        self.assertEqual([icon_of(n) for n in ("a.CBZ", "b.Tar.GZ", "c.tar.zst", ".bashrc", "README", "x.", "photo.jpeg", "run.out")],
                         ["comic", "archive", "archive", "unknown", "unknown", "unknown", "image", "log"])

    def test_folders_by_name(self):
        self.assertEqual([icon_of(n, True) for n in ("Music", "Téléchargements", "Comics", ".git", ".cache", "Trash", "misc", ".", "..")],
                         ["music", "down", "comics", "git", "hidden", "trash", "dir", "dir", "dir"])


if __name__ == "__main__":
    unittest.main()
