import json
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_core.actions import Action, Context
from kurokkuwa_core.keymap import (RESERVED_CHORDS, ConflictError, Keymap, ReservedChordError, context_chain,
                                format_chord, load_keymap, normalize_chord)
from kurokkuwa_explorer.actions import ACTIONS, CONTEXTS

C = {"global": Context(None, "App"), "list": Context("global", "Moving"), "browser": Context("list", "Files"),
     "viewer": Context("global", "Viewer")}

A = (
    Action("g.one", "One", "global", ("f1",)),
    Action("l.down", "Down", "list", ("down",)),
    Action("b.open", "Open", "browser", ("enter",)),
    Action("b.copy", "Copy", "browser", ("ctrl+c",)),
    Action("v.next", "Next", "viewer", ("right",)),
)


class NormalizeTests(unittest.TestCase):
    def test_the_pad_buttons_reach_the_media_actions(self):
        self.assertEqual(normalize_chord("break"), "pause")           # pygame's name for the Pause key (the Start button)
        km = Keymap(ACTIONS, CONTEXTS)
        self.assertEqual(km.resolve("player", "pause"), "player.toggle")
        # one-hand use: L is A (Enter) and R is B (Escape). In the viewers Enter turns the page forward and Escape closes.
        for chord, context, action in (("enter", "viewer", "viewer.next"), ("enter", "comic", "viewer.next"),
                                       ("escape", "viewer", "viewer.close"), ("enter", "player", "player.toggle"),
                                       ("escape", "player", "player.close"), ("enter", "gallery", "gallery.open"),
                                       ("enter", "browser", "browser.open")):
            self.assertEqual(km.resolve(context, chord), action, (chord, context))

    def test_canonical_form_and_order(self):
        self.assertEqual(normalize_chord("Shift+Ctrl+C"), "ctrl+shift+c")
        self.assertEqual(normalize_chord(" ctrl + alt + Del "), "ctrl+alt+delete")

    def test_aliases(self):
        self.assertEqual(normalize_chord("Return"), "enter")
        self.assertEqual(normalize_chord("Control+Esc"), "ctrl+escape")
        self.assertEqual(normalize_chord("PgDn"), "pagedown")

    def test_plus_key(self):
        self.assertEqual(normalize_chord("ctrl++"), "ctrl++")
        self.assertEqual(normalize_chord("+"), "+")

    def test_rejects_invalid(self):
        for bad in ("", "ctrl+", "ctrl", "hyper+x", "ctrl+shift"):
            with self.assertRaises(ValueError, msg=bad):
                normalize_chord(bad)

    def test_format(self):
        self.assertEqual(format_chord("ctrl+shift+c"), "Ctrl+Shift+C")
        self.assertEqual(format_chord("escape"), "Esc")
        self.assertEqual(format_chord("ctrl++"), "Ctrl++")


class ResolveTests(unittest.TestCase):
    def setUp(self):
        self.km = Keymap(A, C)

    def test_context_chain(self):
        self.assertEqual(context_chain(C, "browser"), ["browser", "list", "global"])
        with self.assertRaises(KeyError):
            context_chain(C, "nope")

    def test_resolve_with_parent_fallback(self):
        self.assertEqual(self.km.resolve("browser", "enter"), "b.open")
        self.assertEqual(self.km.resolve("browser", "down"), "l.down")  # from "list"
        self.assertEqual(self.km.resolve("browser", "f1"), "g.one")      # from "global"

    def test_contexts_do_not_leak(self):
        self.assertIsNone(self.km.resolve("viewer", "down"))  # viewer does not inherit "list"
        self.assertIsNone(self.km.resolve("browser", "right"))
        self.assertEqual(self.km.resolve("viewer", "right"), "v.next")

    def test_help_entries_own_context_first(self):
        ids = [a.id for a, _ in self.km.help_entries("browser")]
        self.assertEqual(ids, ["b.open", "b.copy", "l.down", "g.one"])


class OverrideTests(unittest.TestCase):
    def test_override_replaces_defaults(self):
        km = Keymap(A, C, {"b.copy": ["ctrl+y", "F9"]})
        self.assertEqual(km.keys_for("b.copy"), ("ctrl+y", "f9"))
        self.assertIsNone(km.resolve("browser", "ctrl+c"))
        self.assertEqual(km.resolve("browser", "f9"), "b.copy")
        self.assertTrue(km.is_customized("b.copy"))

    def test_empty_override_unbinds(self):
        km = Keymap(A, C, {"b.copy": []})
        self.assertEqual(km.keys_for("b.copy"), ())
        self.assertIsNone(km.resolve("browser", "ctrl+c"))

    def test_invalid_override_is_reported_and_ignored(self):
        km = Keymap(A, C, {"b.copy": ["ctrl+"], "b.open": ["ctrl+alt+h"]})
        self.assertEqual(km.keys_for("b.copy"), ("ctrl+c",))
        self.assertEqual(km.keys_for("b.open"), ("enter",))  # reserved chord refused
        self.assertEqual(len(km.problems), 2)

    def test_set_keys_conflict_in_same_context(self):
        km = Keymap(A, C)
        with self.assertRaises(ConflictError) as cm:
            km.set_keys("b.copy", ["enter"])
        self.assertEqual(cm.exception.conflicts[0].action_id, "b.open")
        self.assertEqual(km.keys_for("b.copy"), ("ctrl+c",))  # unchanged

    def test_set_keys_steal(self):
        km = Keymap(A, C)
        km.set_keys("b.copy", ["enter"], steal=True)
        self.assertEqual(km.resolve("browser", "enter"), "b.copy")
        self.assertEqual(km.keys_for("b.open"), ())

    def test_shadowing_a_parent_is_allowed_but_reported(self):
        km = Keymap(A, C)
        found = km.conflicts_for("b.copy", "down")
        self.assertEqual([(c.action_id, c.kind) for c in found], [("l.down", "shadow")])
        km.set_keys("b.copy", ["down"])  # no error
        self.assertEqual(km.resolve("browser", "down"), "b.copy")

    def test_sibling_contexts_never_conflict(self):
        km = Keymap(A, C)
        self.assertEqual(km.conflicts_for("v.next", "enter"), [])

    def test_reserved_chord_refused(self):
        km = Keymap(A, C)
        with self.assertRaises(ReservedChordError):
            km.set_keys("b.copy", ["Ctrl+Alt+H"])

    def test_unknown_action(self):
        with self.assertRaises(KeyError):
            Keymap(A, C).set_keys("nope", ["f2"])

    def test_reset(self):
        km = Keymap(A, C, {"b.copy": ["f9"]})
        km.reset("b.copy")
        self.assertEqual(km.keys_for("b.copy"), ("ctrl+c",))
        km.set_keys("b.copy", ["f9"])
        km.reset_all()
        self.assertFalse(km.is_customized("b.copy"))


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "sub" / "keymap.json"

    def test_round_trip(self):
        km = Keymap(A, C)
        km.set_keys("b.copy", ["f9"])
        km.save(self.path)
        self.assertEqual(load_keymap(A, C, self.path).keys_for("b.copy"), ("f9",))
        self.assertFalse(list(self.path.parent.glob("*.tmp")))

    def test_only_overrides_are_written(self):
        km = Keymap(A, C)
        km.set_keys("b.copy", ["f9"])
        self.assertEqual(km.to_dict()["bindings"], {"b.copy": ["f9"]})

    def test_missing_file_gives_defaults(self):
        km = load_keymap(A, C, self.path)
        self.assertEqual(km.keys_for("b.open"), ("enter",))
        self.assertEqual(km.problems, [])

    def test_damaged_file_is_reported_and_kept(self):
        self.path.parent.mkdir()
        self.path.write_text("{ not json")
        km = load_keymap(A, C, self.path)
        self.assertEqual(km.keys_for("b.open"), ("enter",))
        self.assertEqual(len(km.problems), 1)
        self.assertEqual(self.path.read_text(), "{ not json")

    def test_unknown_actions_survive_a_save(self):
        self.path.parent.mkdir()
        self.path.write_text(json.dumps({"version": 1, "bindings": {"future.thing": ["f12"], "b.copy": ["f9"]}}))
        load_keymap(A, C, self.path).save(self.path)
        saved = json.loads(self.path.read_text())["bindings"]
        self.assertEqual(saved, {"b.copy": ["f9"], "future.thing": ["f12"]})


class DefaultRegistryTests(unittest.TestCase):
    """Invariants of the shipped defaults: they must never need the user to fix them."""

    def test_ids_unique_and_contexts_known(self):
        ids = [a.id for a in ACTIONS]
        self.assertEqual(len(ids), len(set(ids)))
        for a in ACTIONS:
            self.assertIn(a.context, CONTEXTS, a.id)

    def test_default_chords_are_valid_and_not_reserved(self):
        for a in ACTIONS:
            for k in a.keys:
                self.assertEqual(normalize_chord(k), k, f"{a.id}: {k} is not in canonical form")
                self.assertNotIn(k, RESERVED_CHORDS, a.id)

    def test_no_default_conflict_even_by_shadowing(self):
        km = Keymap(ACTIONS, CONTEXTS)
        for a in ACTIONS:
            for k in a.keys:
                self.assertEqual(km.conflicts_for(a.id, k), [], f"{a.id}: {k}")

    def test_every_action_has_a_label(self):
        for a in ACTIONS:
            self.assertTrue(a.label.strip(), a.id)


if __name__ == "__main__":
    unittest.main()


class FormatHelpKeyTests(unittest.TestCase):
    def test_help_key_is_shown_as_question_mark(self):
        self.assertEqual(format_chord("shift+/"), "?")
