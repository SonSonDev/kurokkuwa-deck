"""The folders a media app scans: defaults once, the checklist, adding and removing, an unplugged card."""
import os
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_media.folders import DEFAULT, FolderRow, LibraryFolders
from kurokkuwa_media.index import MediaIndex


class Tmp(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.r = Path(tmp.name).resolve()
        self.home = self.r / "home"
        self.home.mkdir()
        self.index = MediaIndex(self.r / "media.db")
        self.addCleanup(self.index.close)
        self.mounts = []

    def folders(self, kind="pictures"):
        return LibraryFolders(self.index, kind, self.home, lambda: list(self.mounts))

    def mk(self, *names):
        for n in names:
            (self.home / n).mkdir(parents=True, exist_ok=True)
        return [str(self.home / n) for n in names]


class DefaultTests(Tmp):
    def test_the_default_folder_is_chosen_the_first_time_even_if_it_is_not_there_yet(self):
        f = self.folders()
        self.assertEqual(f.chosen(), [str(self.home / "Pictures")])
        self.assertEqual(f.usable(), [])                                  # nothing to scan until it exists
        self.mk("Pictures")
        self.assertEqual(f.usable(), [str(self.home / "Pictures")])

    def test_each_kind_has_its_own_default_and_list(self):
        self.assertEqual(self.folders("comics").chosen(), [str(self.home / DEFAULT["comics"])])
        self.assertEqual(self.folders("music").chosen(), [str(self.home / "Music")])
        self.assertEqual(self.folders("pictures").chosen(), [str(self.home / "Pictures")])

    def test_the_default_is_added_only_once_so_an_emptied_list_stays_empty(self):
        f = self.folders()
        f.remove(str(self.home / "Pictures"))
        self.assertEqual(self.folders().chosen(), [])                     # opened again: not put back

    def test_an_existing_choice_is_not_joined_by_the_default(self):
        self.mk("Elsewhere")
        self.index.add_root("pictures", str(self.home / "Elsewhere"))
        self.assertEqual(self.folders().chosen(), [str(self.home / "Elsewhere")])

    def test_a_bad_kind_is_refused(self):
        with self.assertRaises(ValueError):
            LibraryFolders(self.index, "books", self.home)


class ChecklistTests(Tmp):
    def test_chosen_folders_are_checked_and_nearby_candidates_offered_unchecked(self):
        self.mk("Pictures", "Downloads", "DCIM", "Other")
        sd = self.r / "media" / "me" / "SDCARD"
        sd.mkdir(parents=True)
        self.mounts.append(str(sd))
        rows = self.folders().rows()
        self.assertEqual(rows[0], FolderRow(str(self.home / "Pictures"), True))
        offered = [r.path for r in rows[1:]]
        self.assertEqual(offered, [str(self.home / "Downloads"), str(self.home / "DCIM"), str(sd)])   # "Other" is not a candidate
        self.assertTrue(all(not r.checked for r in rows[1:]))

    def test_candidates_that_do_not_exist_are_not_offered(self):
        self.assertEqual([r.path for r in self.folders().rows()], [str(self.home / "Pictures")])       # only the chosen default

    def test_toggling_checks_and_unchecks_and_remembers_the_unchecked_one_for_this_visit(self):
        self.mk("Pictures", "Downloads")
        f = self.folders()
        self.assertTrue(f.toggle(str(self.home / "Downloads")))
        self.assertEqual(f.usable(), [str(self.home / "Pictures"), str(self.home / "Downloads")])
        self.assertFalse(f.toggle(str(self.home / "Pictures")))
        rows = {r.path: r.checked for r in f.rows()}
        self.assertEqual(rows, {str(self.home / "Downloads"): True, str(self.home / "Pictures"): False})  # still listed
        self.assertTrue(f.toggle(str(self.home / "Pictures")))                                            # one press to undo
        self.assertTrue(f.changed)

    def test_a_folder_unchecked_is_no_longer_offered_once_the_list_was_closed(self):
        extra = self.mk("Deep/Photos")[0]
        f = self.folders()
        f.add(extra)
        f.toggle(extra)
        self.assertIn(extra, [r.path for r in f.rows()])
        f.settle()
        self.assertNotIn(extra, [r.path for r in f.rows()])

    def test_a_folder_added_by_hand_joins_the_list_once(self):
        extra = self.mk("Deep/Photos")[0]
        f = self.folders()
        self.assertEqual(f.add(extra + "/"), extra)
        f.add(extra)
        self.assertEqual(f.chosen().count(extra), 1)

    def test_an_unplugged_card_is_kept_and_marked_missing_not_forgotten(self):
        gone = str(self.r / "media" / "me" / "CARD")
        f = self.folders()
        f.add(gone)
        rows = {r.path: r for r in f.rows()}
        self.assertTrue(rows[gone].checked and rows[gone].missing)
        self.assertNotIn(gone, f.usable())                                # not scanned now
        self.assertIn(gone, self.folders().chosen())                      # but still chosen next time

    def test_nothing_changes_when_nothing_is_touched(self):
        f = self.folders()
        f.rows()
        self.assertFalse(f.changed)

    def test_the_lists_survive_a_restart(self):
        f = self.folders()
        f.add(self.mk("Trips")[0])
        again = self.folders()
        self.assertEqual(again.chosen(), [str(self.home / "Pictures"), str(self.home / "Trips")])


if __name__ == "__main__":
    unittest.main()
