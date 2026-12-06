"""The same gesture, the same key, in every app: actions that do the same thing carry the same default keys.

`SISTERS` lists them (id -> the keys every app must give it, in this order). Adding an action for one of these gestures with other
keys fails here; change the convention on purpose, in `docs/SPEC.md`, and in the table below."""
import unittest

from kurokkuwa_comics import actions as comics
from kurokkuwa_files import actions as files
from kurokkuwa_media import actions as media
from kurokkuwa_silentfill import actions as silentfill

# gesture -> (the keys it has, the action ids in the apps that have it)
SISTERS = {
    "tick one item": (("space", "insert"), ("select.toggle", "shelf.select")),
    "tick one item (no Insert)": (("space",), ("gallery.select", "pages.select")),
    "select all": (("ctrl+a",), ("select.all", "shelf.select_all", "gallery.select_all", "pages.select_all")),
    "sort": (("s",), ("browser.sort", "shelf.sort")),
    "search": (("ctrl+f", "/"), ("browser.search", "items.search")),
    "refresh": (("f5", "ctrl+r"), ("browser.refresh", "items.refresh", "shelf.rescan")),
    "rename": (("f2",), ("file.rename", "manage.rename")),
    "finish a multiple choice": (("ctrl+enter", "pause"), ("ui.validate", "tags.show")),
    "next / previous filter": (("]", "ctrl+right"), ("shelf.filter_next", "items.filter_next")),
}


def defaults() -> dict[str, tuple[str, ...]]:
    from kurokkuwa_core.common_actions import COMMON_ACTIONS
    out = {}
    for actions in (files.ACTIONS, comics.ACTIONS, media.MEDIA_ACTIONS, silentfill.ACTIONS):
        for a in actions:
            out[a.id] = tuple(a.keys)
    out.update({a.id: tuple(a.keys) for a in COMMON_ACTIONS})
    return out


class SameGestureSameKey(unittest.TestCase):
    def test_every_sister_action_has_the_keys_of_its_gesture(self):
        keys, seen = defaults(), 0
        for gesture, (wanted, ids) in SISTERS.items():
            for action_id in ids:
                if action_id in keys:
                    seen += 1
                    self.assertLessEqual(set(wanted), set(keys[action_id]), f"{action_id} ({gesture})")
        self.assertGreater(seen, 12)                                   # the table still points at real actions

    def test_the_letters_mean_one_thing_in_the_apps_that_use_them(self):
        keys = defaults()
        self.assertEqual(keys["shelf.sort"], keys["browser.sort"])
        self.assertNotIn("s", keys["shelf.select"])                  # S is sort, never select
        self.assertNotIn("space", keys["shelf.read_now"])            # Space ticks where there is a selection


if __name__ == "__main__":
    unittest.main()
