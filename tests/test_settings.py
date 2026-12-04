"""The settings framework: the declarations obey the conventions, the store is safe, every setting is wired."""
import json
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_core import settings_defs  # noqa: F401 - registers the toolkit's settings
from kurokkuwa_core.settings_schema import (CATEGORIES, MAX_CHOICE, MAX_GROUP_SIZE, MAX_HELP, MAX_HINT, MAX_LABEL, REGISTRY,
                                         SECTION_THRESHOLD, Choice, Group, Registry, Setting)
from kurokkuwa_core.settings_store import SettingsStore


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

    def test_basic_settings_come_first_in_each_section(self):
        """The screen always shows basic blocks before advanced ones; in the file, a section reads basic then advanced too."""
        for g in REGISTRY.ordered_groups():
            for name in {s.section for s in REGISTRY.in_group(g.key)}:
                flags = [s.advanced for s in REGISTRY.in_group(g.key) if s.section == name]
                self.assertEqual(flags, sorted(flags), f"{g.key}/{name}: advanced settings must come after the basic ones")

    def test_the_organisation_rules_hold(self):
        """Categories, sections, sizes, renames: see REGISTRY.problems() and docs/SETTINGS.md."""
        self.assertEqual(REGISTRY.problems(), [])

    def test_every_group_is_in_a_known_category_and_categories_keep_their_order(self):
        keys = [key for key, _ in CATEGORIES]
        self.assertEqual([k for k, _, _ in REGISTRY.categories()], [k for k in keys if any(g.category == k for g in REGISTRY.groups.values() if REGISTRY.in_group(g.key))])
        for g in REGISTRY.groups.values():
            self.assertIn(g.category, keys, g.key)

    def test_there_is_no_catch_all_group(self):
        for vague in ("viewer", "misc", "other", "options"):
            self.assertNotIn(vague, REGISTRY.groups)

    def test_an_old_key_is_never_declared_again(self):
        for old in REGISTRY.renames:
            self.assertNotIn(old, REGISTRY.settings)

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
        from kurokkuwa_ui.settings_layer import HANDLED_SETTING_ACTIONS
        for s in REGISTRY.settings.values():
            if s.kind == "action":
                self.assertIn(s.action, HANDLED_SETTING_ACTIONS, s.key)


class OrganisationRuleTests(unittest.TestCase):
    """The rules themselves, on small registries: each one must catch what it is meant to catch."""

    @staticmethod
    def toggles(r, group, n, sections=()):
        for i in range(n):
            r.add(Setting(f"{group}.t{i}", "toggle", f"T{i}", "Does it.", False, section=sections[i] if sections else ""))

    def registry(self, **group):
        r = Registry()
        r.group(Group("demo", "Demo", "A demo group.", **group))
        return r

    def test_a_small_group_needs_no_sections(self):
        r = self.registry()
        self.toggles(r, "demo", SECTION_THRESHOLD)
        self.assertEqual(r.problems(), [])

    def test_a_big_group_must_be_divided_and_every_setting_must_have_a_section(self):
        r = self.registry()
        self.toggles(r, "demo", SECTION_THRESHOLD + 1)
        self.assertTrue(any("divide it into sections" in p for p in r.problems()))
        r = self.registry()
        self.toggles(r, "demo", SECTION_THRESHOLD + 1, ["A"] * 3 + ["B"] * 3 + [""])
        self.assertTrue(any("divide it" in p or "either every" in p for p in r.problems()))
        r = self.registry()
        self.toggles(r, "demo", SECTION_THRESHOLD + 1, ["A"] * 4 + ["B"] * 3)
        self.assertEqual(r.problems(), [])

    def test_a_section_with_one_setting_is_refused(self):
        r = self.registry()
        self.toggles(r, "demo", SECTION_THRESHOLD + 1, ["A"] * 6 + ["B"])
        self.assertTrue(any("single setting" in p for p in r.problems()))

    def test_one_section_is_no_division(self):
        r = self.registry()
        self.toggles(r, "demo", 3, ["A"] * 3)
        self.assertTrue(any("single section" in p for p in r.problems()))

    def test_a_huge_group_must_be_split(self):
        r = self.registry()
        self.toggles(r, "demo", MAX_GROUP_SIZE + 1, ["A"] * 8 + ["B"] * (MAX_GROUP_SIZE - 7))
        self.assertTrue(any("split it" in p for p in r.problems()))

    def test_two_groups_cannot_share_a_label(self):
        r = Registry()
        r.group(Group("a", "Same", "One."))
        r.group(Group("b", "Same", "Two."))
        self.toggles(r, "a", 1)
        self.toggles(r, "b", 1)
        self.assertTrue(any("both called" in p for p in r.problems()))

    def test_too_many_groups_in_a_category(self):
        r = Registry()
        for i in range(8):
            r.group(Group(f"g{i}", f"Group {i}", "Intro.", category="media"))
            self.toggles(r, f"g{i}", 1)
        self.assertTrue(any("category 'media'" in p for p in r.problems()))

    def test_unknown_category_and_long_section_names_fail_at_once(self):
        r = Registry()
        with self.assertRaises(ValueError):
            r.group(Group("x", "X", "Intro.", category="nowhere"))
        r = self.registry()
        with self.assertRaises(ValueError):
            r.add(Setting("demo.t", "toggle", "T", "Does it.", False, section="S" * 40))

    def test_a_rename_needs_its_target_and_must_not_keep_the_old_key(self):
        r = self.registry()
        self.toggles(r, "demo", 1)
        r.rename("old.key", "demo.missing")
        self.assertTrue(any("not declared" in p for p in r.problems()))
        r.rename("demo.t0", "demo.t0")
        self.assertTrue(any("still declared" in p for p in r.problems()))
        with self.assertRaises(ValueError):
            r.rename("old.key", "demo.t0")

    def test_sections_come_in_order_of_first_appearance(self):
        r = self.registry()
        r.add(Setting("demo.a", "toggle", "A", "Does it.", False, section="Two"))
        r.add(Setting("demo.b", "toggle", "B", "Does it.", False, section="One"))
        r.add(Setting("demo.c", "toggle", "C", "Does it.", False, section="Two"))
        r.add(Setting("demo.d", "toggle", "D", "Does it.", False, section="One", advanced=True))
        self.assertEqual([(n, [s.key for s in items]) for n, items in r.sections("demo", advanced=False)],
                         [("Two", ["demo.a", "demo.c"]), ("One", ["demo.b"])])
        self.assertEqual([(n, [s.key for s in items]) for n, items in r.sections("demo", advanced=True)], [("One", ["demo.d"])])

    def test_the_advanced_block_follows_the_order_of_the_basic_sections(self):
        r = self.registry()
        r.add(Setting("demo.a", "toggle", "A", "Does it.", False, section="First"))
        r.add(Setting("demo.b", "toggle", "B", "Does it.", False, section="Second"))
        r.add(Setting("demo.c", "toggle", "C", "Does it.", False, section="Second", advanced=True))   # declared before...
        r.add(Setting("demo.d", "toggle", "D", "Does it.", False, section="First", advanced=True))    # ...its section's first
        self.assertEqual([n for n, _ in r.sections("demo", advanced=False)], ["First", "Second"])
        self.assertEqual([n for n, _ in r.sections("demo", advanced=True)], ["First", "Second"])

    def test_groups_are_ordered_by_category_then_order(self):
        r = Registry()
        r.group(Group("late", "Late", "Intro.", order=1, category="apps"))
        r.group(Group("second", "Second", "Intro.", order=20, category="files"))
        r.group(Group("first", "First", "Intro.", order=10, category="files"))
        for g in ("late", "second", "first"):
            self.toggles(r, g, 1)
        self.assertEqual([g.key for g in r.ordered_groups()], ["first", "second", "late"])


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

    # --- reorganisation: renamed settings keep what the user chose
    def old_file(self, values):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"version": 1, "values": values}))

    def test_a_renamed_setting_keeps_its_stored_value_and_the_file_is_rewritten(self):
        self.reg.rename("old.mode", "demo.mode")
        self.old_file({"old.mode": "b"})
        s = self.store()
        self.assertEqual(s.get("demo.mode"), "b")
        self.assertEqual(json.loads(self.path.read_text())["values"], {"demo.mode": "b"})   # the old key is gone from the file

    def test_a_split_setting_feeds_both_new_settings(self):
        self.reg.add(Setting("demo.size2", "number", "Size 2", "Big.", 10, minimum=0, maximum=100, step=5, unit="px"))
        self.reg.rename("old.size", "demo.size", "demo.size2")
        self.old_file({"old.size": 40})
        s = self.store()
        self.assertEqual((s.get("demo.size"), s.get("demo.size2")), (40, 40))

    def test_a_value_already_stored_under_the_new_key_wins(self):
        self.reg.rename("old.mode", "demo.mode")
        self.old_file({"old.mode": "b", "demo.mode": "a"})
        self.assertEqual(self.store().get("demo.mode"), "a")

    def test_a_renamed_value_that_is_now_invalid_is_reported_not_applied(self):
        self.reg.rename("old.mode", "demo.mode")
        self.old_file({"old.mode": "zzz"})
        s = self.store()
        self.assertEqual(s.get("demo.mode"), "a")
        self.assertTrue(s.problems)

    def test_unknown_keys_are_still_kept_untouched(self):
        self.reg.rename("old.mode", "demo.mode")
        self.old_file({"old.mode": "b", "future.thing": 7})
        self.store()
        self.assertEqual(json.loads(self.path.read_text())["values"], {"demo.mode": "b", "future.thing": 7})

    def test_the_toolkit_migrates_the_old_viewer_keys(self):
        """A settings file written before the reorganisation: every value reaches its new group."""
        old = {"viewer.comic_layout": "double", "viewer.zoom": "width", "viewer.player": False, "viewer.wrap": False,
               "viewer.builtin": False, "viewer.preload": 3, "video.trim": "precise", "files.archive_limit": 8}
        self.old_file(old)
        s = SettingsStore(self.path)
        for key, value in (("comics.layout", "double"), ("pictures.zoom", "width"), ("playback.enabled", False), ("text.wrap", False),
                           ("explorer.builtin_viewers", False), ("pictures.preload", 3), ("comics.preload", 3),
                           ("videoedit.trim", "precise"), ("explorer.archive_limit", 8)):
            self.assertEqual(s.get(key), value, key)
        stored = json.loads(self.path.read_text())["values"]
        self.assertFalse([k for k in stored if k.startswith(("viewer.", "video."))], stored)


    def test_snapshot_skips_actions(self):
        self.assertEqual(self.store().snapshot(), {"demo.mode": "a", "demo.size": 10})

    def test_a_store_without_a_file_works_in_memory(self):
        s = SettingsStore(None, self.reg)
        s.set("demo.mode", "b")
        self.assertEqual(s.get("demo.mode"), "b")


if __name__ == "__main__":
    unittest.main()
