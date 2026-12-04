import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_layouts import LayoutCase
from kurokkuwa_explorer import places

MOUNTS = r"""/dev/root / ext4 rw 0 0
proc /proc proc rw 0 0
/dev/mmcblk0p1 /boot/firmware vfat rw 0 0
/dev/sda1 /media/sonson/MY\040STICK vfat rw 0 0
/dev/mmcblk1p1 /run/media/sonson/SDCARD exfat rw 0 0
tmpfs /media/ram tmpfs rw 0 0
/dev/sdb1 /mnt/backup ext4 rw 0 0
"""
DIRS = '# comment\nXDG_DOWNLOAD_DIR="$HOME/Téléchargements"\nXDG_MUSIC_DIR="$HOME/Musique"\nXDG_DESKTOP_DIR="$HOME/"\n'


class PlacesTests(unittest.TestCase):
    def test_only_removable_mount_points_are_drives(self):
        self.assertEqual(places.parse_mounts(MOUNTS), [("/dev/sda1", "/media/sonson/MY STICK"), ("/dev/mmcblk1p1", "/run/media/sonson/SDCARD"),
                                                      ("/dev/sdb1", "/mnt/backup")])

    def test_user_dirs_follow_the_xdg_file(self):
        d = places.user_dirs("/home/u", DIRS)
        self.assertEqual((d["DOWNLOAD"], d["MUSIC"]), ("/home/u/Téléchargements", "/home/u/Musique"))

    def test_the_list_has_home_folders_that_exist_trash_computer_and_drives(self):
        existing = {"/home/u/Téléchargements", "/home/u/Documents"}
        out = places.list_places("/home/u", mounts_text=MOUNTS, dirs_text=DIRS, exists=lambda p: p in existing, usage=lambda p: (32 * 10**9, 0, 12 * 10**9))
        self.assertEqual([p.kind for p in out], ["home", "folder", "folder", "favourites", "trash", "root", "drive", "drive", "drive"])
        self.assertEqual([p.path for p in out[1:3]], ["/home/u/Documents", "/home/u/Téléchargements"])
        stick = out[6]
        self.assertEqual((stick.label, stick.device, stick.ejectable), ("MY STICK", "/dev/sda1", True))
        self.assertIn("free of", stick.detail)
        self.assertFalse(out[0].ejectable)

    def test_a_vanishing_drive_does_not_break_the_list(self):
        def boom(p): raise OSError("gone")
        out = places.list_places("/home/u", mounts_text=MOUNTS, dirs_text="", exists=lambda p: False, usage=boom)
        self.assertEqual(out[-1].detail, "")

    def test_eject_unmounts_then_powers_off(self):
        calls = []
        def run(cmd):
            calls.append(cmd)
            return 0, ""
        drive = places.Place("S", "/media/s", "drive", "/dev/sda1")
        self.assertEqual(places.eject(drive, run), "")
        self.assertEqual([c[:2] for c in calls], [["udisksctl", "unmount"], ["udisksctl", "power-off"]])

    def test_eject_falls_back_and_reports_failure(self):
        drive = places.Place("S", "/media/s", "drive", "/dev/sda1")
        self.assertEqual(places.eject(drive, lambda c: (0, "") if c[0] == "umount" else (1, "no")), "")
        self.assertIn("busy", places.eject(drive, lambda c: (1, "target is busy")))
        self.assertNotEqual(places.eject(places.Place("H", "/home", "home"), lambda c: (0, "")), "")


class PlacesLayerTests(LayoutCase):
    def setUp(self):
        super().setUp()
        self.app.nav.runner = lambda cmd: (0, "")

    def test_ctrl_p_lists_places_and_enter_goes_there(self):
        self.press("ctrl+p")
        layer = self.app.layers[-1]
        self.assertEqual(layer.context, "places")
        self.press("end")                       # "Computer" is not last when drives are mounted; go by label instead
        rows = layer._rows()
        i = [r.label for r in rows].index("Computer") if "Computer" in [r.label for r in rows] else 0
        layer.cursor = i
        self.press("enter")
        self.assertEqual(self.app.browser.path, "/")
        self.assertEqual(self.app.layers, [])

    def test_eject_on_a_non_drive_explains(self):
        self.press("ctrl+p")
        self.press("e")
        self.assertIn("Only drives", self.app._toast)
        self.press("escape")
        self.assertEqual(self.app.layers, [])


if __name__ == "__main__":
    unittest.main()
