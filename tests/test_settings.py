"""The settings framework: the declarations obey the conventions, the store is safe, every setting is wired."""
import json
import tempfile
import unittest
from pathlib import Path

from zettai_core.settings_schema import (MAX_CHOICE, MAX_HELP, MAX_HINT, MAX_LABEL, REGISTRY, Choice, Group, Registry,
                                         Setting)
from zettai_core.settings_store import SettingsStore


def fresh() -> Registry:
    r = Registry()
    r.group(Group("demo", "Demo", "A demo group."))
    return r


class DeclarationTests(unittest.TestCase):
    def test_valid_declarations_of_each_kind(self):
        r = fresh()
        r.add(Setting("demo.mode", "choice", "Mode", "Picks a mode.", "a", (Choice("a", "A"), Choice("b", "B", "Second."))))
        r.add(Setting("demo.flag", "toggle", "Flag", "Turns it on.", False))
        r.add(Setting("demo.size", "number", "Size", "How big.", 10, minimum=0, maximum=100, step=5, unit="px"))
        r.add(Setting("demo.run", "action", "Run", "Runs the thing.", action="demo.run"))
        self.assertEqual([s.key for s in r.in_group("demo")], ["demo.mode", "demo.flag", "demo.size", "demo.run"])

    def test_bad_declarations_fail_at_once(self):
        r = fresh()
        ok = dict(kind="toggle", label="L", help="H.", default=True)
        bad = [dict(key="nogroup", **ok), dict(key="Demo.flag", **ok), dict(key="other.flag", **ok),
               dict(key="demo.x", kind="weird", label="L", help="H."), dict(key="demo.x", kind="toggle", label="", help="H.", default=True),
               dict(key="demo.x", kind="toggle", label="L" * (MAX_LABEL + 1), help="H.", default=True),
               dict(key="demo.x", kind="toggle", label="L", help="H" * (MAX_HELP + 1), default=True),
               dict(key="demo.x", kind="toggle", label="L", help="H.", default="yes"),
               dict(key="demo.x", kind="choice", label="L", help="H.", default="a", choices=(Choice("a", "A"),)),
               dict(key="demo.x", kind="choice", label="L", help="H.", default="z", choices=(Choice("a", "A"), Choice("b", "B"))),
               dict(key="demo.x", kind="choice", label="L", help="H.", default="a",
                    choices=(Choice("a", "A" * (MAX_CHOICE + 1)), Choice("b", "B"))),
               dict(key="demo.x", kind="choice", label="L", help="H.", default="a",
                    choices=(Choice("a", "A", "h" * (MAX_HINT + 1)), Choice("b", "B"))),
               dict(key="demo.x", kind="number", label="L", help="H.", default=7, minimum=0, maximum=10, step=5),
               dict(key="demo.x", kind="number", label="L", help="H.", default=5, minimum=10, maximum=0),
               dict(key="demo.x", kind="action", label="L", help="H."),
               dict(key="demo.x", kind="toggle", label="L", help="H.", default=True, choices=(Choice("a", "A"),))]
        for spec in bad:
            with self.subTest(spec=spec["key"] + "/" + spec.get("kind", "")):
                with self.assertRaises(ValueError):
                    r.add(Setting(**spec))
        r.add(Setting("demo.once", **ok))
        with self.assertRaises(ValueError):
            r.add(Setting("demo.once", **ok))

    def test_coercion(self):
        n = Setting("demo.n", "number", "N", "H.", 10, minimum=0, maximum=100, step=5)
        self.assertEqual((n.coerce(12), n.coerce(-5), n.coerce(1000), n.coerce(13)), (10, 0, 100, 15))
        self.assertIsInstance(n.coerce(10.0), int)
        for raw in ("5", None, True):
            with self.assertRaises(ValueError):
                n.coerce(raw)
        c = Setting("demo.c", "choice", "C", "H.", "a", (Choice("a", "A"), Choice("b", "B")))
        self.assertEqual(c.coerce("b"), "b")
        with self.assertRaises(ValueError):
            c.coerce("z")
        t = Setting("demo.t", "toggle", "T", "H.", True)
        with self.assertRaises(ValueError):
            t.coerce(1)


class RegistryConventionTests(unittest.TestCase):
    """Applies to every setting of every app, present and future."""

    def test_every_group_has_a_label_and_an_intro(self):
        for g in REGISTRY.groups.values():
            self.assertTrue(g.label.strip() and g.intro.strip(), g.key)
            self.assertTrue(REGISTRY.in_group(g.key), f"group {g.key} is empty")

    def test_basic_settings_come_first_in_each_group(self):
        for g in REGISTRY.ordered_groups():
            flags = [s.advanced for s in REGISTRY.in_group(g.key)]
            self.assertEqual(flags, sorted(flags), f"{g.key}: advanced settings must come after the basic ones")

    def test_help_is_one_sentence(self):
        for s in REGISTRY.settings.values():
            self.assertTrue(s.help.rstrip().endswith((".", "…")), f"{s.key}: help should be a sentence ending with a full stop")
            self.assertLessEqual(s.help.count(". "), 0, f"{s.key}: one sentence only")

    def test_options_are_named_and_explained(self):
        for s in REGISTRY.settings.values():
            for c in s.choices:
                self.assertTrue(c.hint, f"{s.key}/{c.value}: every option explains itself")
                self.assertFalse(c.label.isdigit(), f"{s.key}/{c.value}: name the option, not a bare number")

    def test_numbers_have_a_unit_and_a_sensible_range(self):
        for s in REGISTRY.settings.values():
            if s.kind == "number":
                self.assertTrue(s.unit, f"{s.key}: a number needs a unit")
                self.assertTrue(s.advanced, f"{s.key}: raw numbers belong in the advanced section (named choices are friendlier)")
                self.assertLessEqual((s.maximum - s.minimum) / s.step, 40, f"{s.key}: too many steps to click through")

    def test_actions_are_handled_by_something(self):
        """An action row without a handler would do nothing: the apps list what they handle."""
        from zettai_ui.settings_layer import HANDLED_SETTING_ACTIONS
        for s in REGISTRY.settings.values():
            if s.kind == "action":
                self.assertIn(s.action, HANDLED_SETTING_ACTIONS, s.key)


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "cfg" / "settings.json"
        self.reg = fresh()
        self.reg.add(Setting("demo.mode", "choice", "Mode", "Picks.", "a", (Choice("a", "A"), Choice("b", "B"))))
        self.reg.add(Setting("demo.size", "number", "Size", "Big.", 10, minimum=0, maximum=100, step=5, unit="px"))
        self.reg.add(Setting("demo.run", "action", "Run", "Runs.", action="demo.run"))

    def store(self):
        return SettingsStore(self.path, self.reg)

    def test_defaults_set_reset_and_files(self):
        s = self.store()
        self.assertEqual((s.get("demo.mode"), s.get("demo.size")), ("a", 10))
        s.set("demo.mode", "b")
        s.set("demo.size", 47)
        self.assertEqual(s.get("demo.size"), 45)
        self.assertEqual(json.loads(self.path.read_text()), {"version": 1, "values": {"demo.mode": "b", "demo.size": 45}})
        self.assertEqual(self.store().get("demo.mode"), "b")
        self.assertEqual(s.changed_count("demo"), 2)
        s.set("demo.mode", "a")   # back to the default: no longer stored
        self.assertTrue(s.is_default("demo.mode"))
        s.reset_group("demo")
        self.assertEqual(json.loads(self.path.read_text())["values"], {})

    def test_listeners_hear_every_change(self):
        s, heard = self.store(), []
        s.subscribe(heard.append)
        s.set("demo.mode", "b")
        s.reset("demo.mode")
        s.reset("demo.mode")   # already default: silent
        self.assertEqual(heard, ["demo.mode", "demo.mode"])

    def test_invalid_stored_values_are_replaced_and_reported(self):
        self.path.parent.mkdir()
        self.path.write_text(json.dumps({"version": 1, "values": {"demo.mode": "zzz", "demo.size": "big", "demo.run": 1, "future.thing": 3}}))
        s = self.store()
        self.assertEqual((s.get("demo.mode"), s.get("demo.size")), ("a", 10))
        self.assertEqual(len(s.problems), 2)
        s.set("demo.mode", "b")
        self.assertEqual(json.loads(self.path.read_text())["values"]["future.thing"], 3)   # unknown keys survive

    def test_damaged_files(self):
        self.path.parent.mkdir()
        for text in ("{", "[1]", '{"values": 3}'):
            self.path.write_text(text)
            s = self.store()
            self.assertEqual(s.get("demo.mode"), "a")
            self.assertTrue(s.problems or text == '{"values": 3}')

    def test_snapshot_skips_actions(self):
        self.assertEqual(self.store().snapshot(), {"demo.mode": "a", "demo.size": 10})

    def test_a_store_without_a_file_works_in_memory(self):
        s = SettingsStore(None, self.reg)
        s.set("demo.mode", "b")
        self.assertEqual(s.get("demo.mode"), "b")


if __name__ == "__main__":
    unittest.main()
