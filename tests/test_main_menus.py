"""The main screens' Actions menus offer only what can be done now."""
import unittest

from kurokkuwa_silentfill.actions import ACTIONS
from kurokkuwa_silentfill.client import Item
from kurokkuwa_silentfill.menu import GROUPS, available
from kurokkuwa_silentfill.state import ListState


class SilentFill(unittest.TestCase):
    def test_every_item_action_has_a_section(self):
        placed = {a for _, _, ids in GROUPS for a in ids}
        self.assertEqual({a.id for a in ACTIONS if a.context == "items"}, placed)

    def test_without_an_item_or_a_server_nothing_acts_on_them(self):
        empty = ListState()
        for action in ("items.open", "items.delete", "items.download", "items.upload", "items.logout"):
            self.assertFalse(available(action, empty, connected=False, signed_in=False), action)
        self.assertTrue(available("items.server", empty, connected=False, signed_in=False))
        self.assertTrue(available("items.upload", empty, connected=True, signed_in=True))


if __name__ == "__main__":
    unittest.main()
