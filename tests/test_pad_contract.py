"""The gamepad contract: every button of the device is known to every layer and does what the docs say in every app.

A button that "does nothing" has always come from one of these links breaking: the service does not know the button, the
launcher's profile does not bind it, the key it sends is bound to no action. Each link is pinned here, so the next break
fails a test instead of showing up on the device (`padcheck` diagnoses the machine itself, these tests the code).

The tables below are the living documentation of the roles (docs/ETAT-INTERFACES.md): change them on purpose, with the docs."""
import importlib.machinery
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from kurokkuwa_core.keymap import RESERVED_CHORDS, Keymap, normalize_chord
from kurokkuwa_launcher import actions as launcher_actions
from kurokkuwa_launcher.pad import BINDING_RE, BUTTONS, DEFAULT_PAD, PAD_VERSION, PadStore
from kurokkuwa_files import actions as explorer_actions
from kurokkuwa_silentfill import actions as silentfill_actions

HARDWARE = ("A", "B", "X", "Y", "L", "R", "SELECT", "START")            # what the uConsole has (measured, docs/ETAT-INTERFACES.md)
FREE = ("X", "Y")                                                       # left to the user
COMPOSITOR = {"kurokkuwa": {"SELECT"}}                                    # home, and close (long): taken by labwc (Start in the other families)
APPS = {"explorer": (explorer_actions.ACTIONS, explorer_actions.CONTEXTS),
        "launcher": (launcher_actions.ACTIONS, launcher_actions.CONTEXTS),
        "silentfill": (silentfill_actions.ACTIONS, silentfill_actions.CONTEXTS)}
SERVICE = Path(__file__).resolve().parents[2] / "pi-config" / "bin" / "gamepad-keys"       # the sibling repository

NAMES = {"leftctrl": "ctrl", "leftalt": "alt", "leftshift": "shift", "esc": "escape", "comma": ","}


def chord_of(binding: str) -> str:
    """'KEY_LEFTALT+KEY_LEFT' -> 'alt+left': the chord an application receives for a button's key."""
    return normalize_chord("+".join(NAMES.get(p[4:].lower(), p[4:].lower()) for p in binding.split("+")))


# What a button does where (app, context) -> {button: action}. Only the roles worth pinning; the rest is covered by the rules below.
ROLES = {
    ("explorer", "browser"): {"A": "browser.open", "START": "pick.confirm"},
    ("explorer", "viewer"): {"A": "viewer.next", "B": "viewer.close"},
    ("explorer", "comic"): {"A": "viewer.next", "B": "viewer.close"},
    ("explorer", "player"): {"A": "player.toggle", "B": "player.close"},
    ("explorer", "gallery"): {"A": "gallery.open"},
    ("explorer", "folders"): {"A": "folders.toggle"},
    ("launcher", "home"): {"A": "home.launch"},
    ("silentfill", "items"): {"A": "items.open"},
}
# (app, button) pairs that have no action anywhere in that app today. Strict both ways: adding an action for one of them, or
# losing one of the others, fails the test, so the docs are updated on purpose.
UNUSED: set = set()


class EveryLinkKnowsEveryButton(unittest.TestCase):
    def test_the_launcher_profiles_list_exactly_the_buttons_of_the_device(self):
        self.assertEqual(tuple(BUTTONS), HARDWARE)

    def test_every_default_binding_is_a_valid_key_and_x_and_y_are_free(self):
        for name, prof in DEFAULT_PAD.items():
            for button, binding in [*prof["base"].items(), *prof["long"].items()]:
                self.assertRegex(binding, BINDING_RE, (name, button))
                self.assertNotIn(button, FREE, name)
        for name in ("launcher", "kurokkuwa"):
            self.assertEqual(set(DEFAULT_PAD[name]["base"]) | set(DEFAULT_PAD[name]["long"]), set(HARDWARE) - set(FREE), name)

    def test_other_programs_get_nothing_on_their_clicks(self):
        """A key on L or R acts on top of the click: only programs that ignore clicks may have one."""
        for name in ("terminal", "default"):
            self.assertFalse({"L", "R"} & (set(DEFAULT_PAD[name]["base"]) | set(DEFAULT_PAD[name]["long"])), name)

    def test_the_service_in_the_repository_knows_the_same_buttons(self):
        if not SERVICE.exists():
            self.skipTest("pi-config is not next to this repository")
        loader = importlib.machinery.SourceFileLoader("gamepad_keys_for_test", str(SERVICE))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        try:
            loader.exec_module(module)
        except ImportError:
            self.skipTest("python3-evdev is not installed")
        self.assertEqual(set(module.CODES), set(HARDWARE))
        for button, binding in DEFAULT_PAD["kurokkuwa"]["base"].items():
            for key in binding.split("+"):
                self.assertIsNotNone(getattr(module.ec, key, None), (button, key))   # a key the service can really send

    def test_the_pad_editor_offers_every_button(self):
        from kurokkuwa_launcher.pad_editor import PadEditor
        editor = PadEditor(PadStore(Path(tempfile.mkdtemp()) / "pad.json"), ["launcher", "kurokkuwa"], "kurokkuwa")
        labels = " ".join(r.label for r in editor.rows())
        for button in HARDWARE:
            self.assertIn(button, labels, button)


class OneHandUse(unittest.TestCase):
    """L and R are the trackball's two buttons: with the ball under the thumb a kurokkuwa app is used with one hand. L is A and
    R is B: whatever A confirms or opens, L does; whatever B cancels or closes, R does."""
    def test_l_is_a_and_r_is_b_in_the_launcher_and_kurokkuwa_profiles(self):
        for name, prof in ((n, DEFAULT_PAD[n]) for n in ("launcher", "kurokkuwa")):
            self.assertEqual(prof["base"]["L"], prof["base"]["A"], name)
            self.assertEqual(prof["base"]["R"], prof["base"]["B"], name)

    def test_so_l_and_r_do_the_same_as_a_and_b_in_every_context_of_every_app(self):
        base = DEFAULT_PAD["kurokkuwa"]["base"]
        for app, (actions, contexts) in APPS.items():
            keymap = Keymap(actions, contexts)
            for context in contexts:
                for one_hand, normal in (("L", "A"), ("R", "B")):
                    self.assertEqual(keymap.resolve(context, chord_of(base[one_hand])),
                                     keymap.resolve(context, chord_of(base[normal])), (app, context, one_hand))

    def test_the_viewers_can_be_read_with_one_hand(self):
        """L turns the page forward, R closes; going back is the ball: left at the whole-page size flips back (as the arrows do)."""
        keymap = Keymap(*APPS["explorer"])
        self.assertEqual(keymap.resolve("comic", chord_of(DEFAULT_PAD["kurokkuwa"]["base"]["L"])), "viewer.next")
        self.assertEqual(keymap.resolve("comic", chord_of(DEFAULT_PAD["kurokkuwa"]["base"]["R"])), "viewer.close")
        self.assertEqual(keymap.resolve("comic", "ball+left"), "viewer.pan_left")          # a way back that needs no second hand
        self.assertEqual(keymap.resolve("comic", "ball+right"), "viewer.pan_right")


class EveryKeyDoesSomething(unittest.TestCase):
    def keymaps(self):
        return {app: (Keymap(actions, contexts), contexts) for app, (actions, contexts) in APPS.items()}

    def action_for(self, app, context, button):
        keymap, _ = self.keymaps()[app]
        return keymap.resolve(context, chord_of(DEFAULT_PAD["kurokkuwa"]["base"][button]))

    def test_the_documented_roles(self):
        for (app, context), roles in ROLES.items():
            for button, action in roles.items():
                self.assertEqual(self.action_for(app, context, button), action, f"{app}/{context}: {button}")

    def test_select_leaves_and_a_long_select_closes_and_start_validates(self):
        base, long = DEFAULT_PAD["kurokkuwa"]["base"], DEFAULT_PAD["kurokkuwa"]["long"]
        self.assertEqual((base["SELECT"], long["SELECT"], base["START"]), ("KEY_LEFTCTRL+KEY_LEFTALT+KEY_H", "KEY_LEFTALT+KEY_F4", "KEY_LEFTCTRL+KEY_ENTER"))
        self.assertNotIn("START", long)
        for app, (keymap, contexts) in self.keymaps().items():                      # in a menu, Start finishes a multiple choice
            if "menu" in contexts:
                self.assertEqual(keymap.resolve("menu", chord_of(base["START"])), "ui.validate", app)

    def test_the_back_button_does_something_in_every_context_that_is_not_a_bare_parent(self):
        for app, (keymap, contexts) in self.keymaps().items():
            back = chord_of(DEFAULT_PAD["kurokkuwa"]["base"]["B"])
            for context, spec in contexts.items():
                if spec.parent is None:                                  # "global": nothing to go back from
                    continue
                self.assertIsNotNone(keymap.resolve(context, back), f"{app}/{context}: B does nothing")

    def test_every_button_that_talks_to_the_app_is_used_somewhere(self):
        for app, (keymap, contexts) in self.keymaps().items():
            for button, binding in DEFAULT_PAD["kurokkuwa"]["base"].items():
                if button in COMPOSITOR["kurokkuwa"]:
                    continue
                used = any(keymap.resolve(c, chord_of(binding)) for c in contexts)
                self.assertEqual(used, (app, button) not in UNUSED,
                                 f"{app}: {button} is {'used' if used else 'unused'}; update UNUSED and the docs on purpose")

    def test_only_the_button_that_leaves_sends_keys_the_compositor_takes(self):
        for name, prof in DEFAULT_PAD.items():
            leaving = COMPOSITOR.get(name, {"START"})
            for button, binding in [*prof["base"].items(), *prof["long"].items()]:
                self.assertEqual(chord_of(binding) in RESERVED_CHORDS, button in leaving, (name, button))


class TheDiagnosisToolFollows(unittest.TestCase):
    def test_padcheck_knows_the_current_version_of_the_profile_file(self):
        tool = Path(__file__).resolve().parents[2] / "pi-config" / "bin" / "padcheck"
        if not tool.exists():
            self.skipTest("pi-config is not next to this repository")
        loader = importlib.machinery.SourceFileLoader("padcheck_for_test", str(tool))
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        self.assertEqual(module.PROFILES_VERSION, PAD_VERSION, "padcheck would call a current file old (or an old one current)")
        self.assertEqual(tuple(module.BUTTONS), HARDWARE)


class OldFilesStillWork(unittest.TestCase):
    """The break that cost most time: a profile file saved before a button existed gave that button no key for ever."""
    def load(self, profiles, **extra):
        path = Path(tempfile.mkdtemp()) / "pad.json"
        path.write_text(json.dumps({"profiles": profiles, **extra}))
        return PadStore(path), path

    def test_a_file_with_only_the_first_four_buttons_still_gives_the_newer_ones_their_keys(self):
        four = {"A": "KEY_ENTER", "B": "KEY_ESC", "X": "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H", "Y": "KEY_TAB"}
        for version in ({}, {"version": 1}):
            store, _ = self.load({"launcher": {"layer": None, "base": dict(four), "layer_map": {}},
                                  "default": {"layer": "X", "base": dict(four), "layer_map": {}}}, **version)
            for name in ("launcher", "kurokkuwa"):
                self.assertEqual(store.profiles[name], DEFAULT_PAD[name], (name, version))

    def test_a_version_5_file_gains_the_long_b_and_keeps_everything_else(self):
        saved = {"kurokkuwa": {"base": {"A": "KEY_ENTER", "B": "KEY_ESC", "X": "KEY_TAB"}, "long": {"A": "KEY_F5"}},
                 "app:Some": {"base": {"Y": ""}, "long": {}}}
        store, path = self.load(saved, version=5, long_ms=800)
        self.assertEqual(store.profiles["kurokkuwa"]["long"], {"A": "KEY_F5", "B": "KEY_LEFTCTRL+KEY_ESC"})
        self.assertEqual(store.profiles["kurokkuwa"]["base"], saved["kurokkuwa"]["base"])
        self.assertEqual((store.profiles["app:Some"]["base"], store.long_ms), ({"Y": ""}, 800))
        self.assertEqual(json.loads(path.read_text())["version"], PAD_VERSION)
        self.assertTrue(path.with_name("pad.json.v5.bak").exists())

    def test_a_long_b_or_another_b_chosen_by_the_user_stays(self):
        for prof, wanted in (({"base": {"B": "KEY_ESC"}, "long": {"B": "KEY_F5"}}, {"B": "KEY_F5"}),
                             ({"base": {"B": "KEY_TAB"}, "long": {}}, {})):
            store, _ = self.load({"kurokkuwa": prof}, version=5)
            self.assertEqual(store.profiles["kurokkuwa"]["long"], wanted)

    def test_a_version_6_file_with_the_old_select_and_start_follows_the_new_roles_but_a_choice_stays(self):
        old = {"base": {"A": "KEY_ENTER", "SELECT": "KEY_F1", "START": "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H"},
               "long": {"SELECT": "KEY_LEFTCTRL+KEY_COMMA", "START": "KEY_LEFTALT+KEY_F4", "B": "KEY_LEFTCTRL+KEY_ESC"}}
        store, path = self.load({"kurokkuwa": old}, version=6)
        got = store.profiles["kurokkuwa"]
        self.assertEqual((got["base"]["SELECT"], got["base"]["START"]), ("KEY_LEFTCTRL+KEY_LEFTALT+KEY_H", "KEY_LEFTCTRL+KEY_ENTER"))
        self.assertEqual(got["long"], {"SELECT": "KEY_LEFTALT+KEY_F4", "B": "KEY_LEFTCTRL+KEY_ESC"})
        self.assertTrue(path.with_name("pad.json.v6.bak").exists())
        mine = {"base": {"SELECT": "KEY_F2", "START": "KEY_F3"}, "long": {"SELECT": "KEY_F4", "START": "KEY_F5"}}
        store, _ = self.load({"kurokkuwa": mine}, version=6)
        self.assertEqual(store.profiles["kurokkuwa"]["base"], mine["base"])          # what the user set stays
        self.assertEqual(store.profiles["kurokkuwa"]["long"]["START"], "KEY_F5")

    def test_a_current_file_is_never_rewritten_just_by_being_read(self):
        store, path = self.load({"default": {"base": {"A": "KEY_ENTER"}, "long": {}}}, version=PAD_VERSION)
        before = path.read_text()
        PadStore(path)
        self.assertEqual(path.read_text(), before)
        self.assertNotIn("START", store.profiles["default"]["base"])             # the user's choice (nothing) is respected


if __name__ == "__main__":
    unittest.main()
