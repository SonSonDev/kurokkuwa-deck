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

from zettai_core.keymap import RESERVED_CHORDS, Keymap, normalize_chord
from zettai_launcher import actions as launcher_actions
from zettai_launcher.pad import BINDING_RE, BUTTONS, DEFAULT_PAD, PAD_VERSION, PadStore
from zettai_explorer import actions as explorer_actions
from zettai_silentfill import actions as silentfill_actions

HARDWARE = ("A", "B", "X", "Y", "L", "R", "SELECT", "START")            # what the uConsole has (measured, docs/ETAT-INTERFACES.md)
LABWC_BUTTON = "X"                                                      # Ctrl+Alt+H is taken by the compositor: the launcher's home
APPS = {"explorer": (explorer_actions.ACTIONS, explorer_actions.CONTEXTS),
        "launcher": (launcher_actions.ACTIONS, launcher_actions.CONTEXTS),
        "silentfill": (silentfill_actions.ACTIONS, silentfill_actions.CONTEXTS)}
SERVICE = Path(__file__).resolve().parents[2] / "pi-config" / "bin" / "gamepad-keys"       # the sibling repository

NAMES = {"leftctrl": "ctrl", "leftalt": "alt", "leftshift": "shift", "esc": "escape"}


def chord_of(binding: str) -> str:
    """'KEY_LEFTALT+KEY_LEFT' -> 'alt+left': the chord an application receives for a button's key."""
    return normalize_chord("+".join(NAMES.get(p[4:].lower(), p[4:].lower()) for p in binding.split("+")))


# What a button does where (app, context) -> {button: action}. Only the roles worth pinning; the rest is covered by the rules below.
ROLES = {
    ("explorer", "browser"): {"A": "browser.open", "L": "browser.back", "R": "browser.forward", "Y": "app.menu", "SELECT": "app.help",
                              "START": "pick.confirm"},
    ("explorer", "viewer"): {"L": "viewer.prev", "R": "viewer.next", "B": "viewer.close"},
    ("explorer", "comic"): {"L": "viewer.prev", "R": "viewer.next", "B": "viewer.close"},
    ("explorer", "player"): {"L": "player.prev", "R": "player.next", "START": "player.toggle", "B": "player.close"},
    ("explorer", "gallery"): {"A": "gallery.open", "L": "gallery.prev_section", "R": "gallery.next_section"},
    ("explorer", "folders"): {"A": "folders.toggle"},
    ("launcher", "home"): {"A": "home.launch", "L": "home.theme_prev", "R": "home.theme_next", "SELECT": "app.help"},
    ("silentfill", "items"): {"A": "items.open", "SELECT": "app.help"},
}
# (app, button) pairs that have no action anywhere in that app today. Strict both ways: adding an action for one of them, or
# losing one of the others, fails the test, so the docs are updated on purpose.
UNUSED = {("launcher", "START"), ("silentfill", "START"), ("silentfill", "L"), ("silentfill", "R")}


class EveryLinkKnowsEveryButton(unittest.TestCase):
    def test_the_launcher_profiles_list_exactly_the_buttons_of_the_device(self):
        self.assertEqual(tuple(BUTTONS), HARDWARE)

    def test_every_default_profile_binds_every_button_with_a_valid_key(self):
        for name, prof in DEFAULT_PAD.items():
            self.assertEqual(set(prof["base"]), set(HARDWARE), name)
            for button, binding in prof["base"].items():
                self.assertRegex(binding, BINDING_RE, (name, button))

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
        for button, binding in DEFAULT_PAD["default"]["base"].items():
            for key in binding.split("+"):
                self.assertIsNotNone(getattr(module.ec, key, None), (button, key))   # a key the service can really send

    def test_the_pad_editor_offers_every_button(self):
        from zettai_launcher.pad_editor import PadEditor
        editor = PadEditor(PadStore(Path(tempfile.mkdtemp()) / "pad.json"), ["launcher", "default"], "default")
        labels = " ".join(r.label for r in editor.rows())
        for button in HARDWARE:
            self.assertIn(button, labels, button)


class EveryKeyDoesSomething(unittest.TestCase):
    def keymaps(self):
        return {app: (Keymap(actions, contexts), contexts) for app, (actions, contexts) in APPS.items()}

    def action_for(self, app, context, button):
        keymap, _ = self.keymaps()[app]
        return keymap.resolve(context, chord_of(DEFAULT_PAD["default"]["base"][button]))

    def test_the_documented_roles(self):
        for (app, context), roles in ROLES.items():
            for button, action in roles.items():
                self.assertEqual(self.action_for(app, context, button), action, f"{app}/{context}: {button}")

    def test_the_help_button_works_in_every_context_of_every_app(self):
        for app, (keymap, contexts) in self.keymaps().items():
            for context in contexts:
                self.assertEqual(keymap.resolve(context, chord_of(DEFAULT_PAD["default"]["base"]["SELECT"])), "app.help", (app, context))

    def test_the_back_button_does_something_in_every_context_that_is_not_a_bare_parent(self):
        for app, (keymap, contexts) in self.keymaps().items():
            back = chord_of(DEFAULT_PAD["default"]["base"]["B"])
            for context, spec in contexts.items():
                if spec.parent is None:                                  # "global": nothing to go back from
                    continue
                self.assertIsNotNone(keymap.resolve(context, back), f"{app}/{context}: B does nothing")

    def test_every_button_is_used_somewhere_in_each_app_except_the_ones_listed(self):
        for app, (keymap, contexts) in self.keymaps().items():
            for button in HARDWARE:
                if button == LABWC_BUTTON:
                    continue
                chord = chord_of(DEFAULT_PAD["default"]["base"][button])
                used = any(keymap.resolve(c, chord) for c in contexts)
                self.assertEqual(used, (app, button) not in UNUSED,
                                 f"{app}: {button} is {'used' if used else 'unused'}; update UNUSED and the docs on purpose")

    def test_no_button_sends_a_key_the_compositor_would_swallow_except_home(self):
        for button, binding in DEFAULT_PAD["default"]["base"].items():
            if button != LABWC_BUTTON:
                self.assertNotIn(chord_of(binding), RESERVED_CHORDS, button)
        self.assertIn(chord_of(DEFAULT_PAD["default"]["base"][LABWC_BUTTON]), RESERVED_CHORDS)


class OldFilesStillWork(unittest.TestCase):
    """The break that cost most time: a profile file saved before a button existed gave that button no key for ever."""
    def load(self, profiles, **extra):
        path = Path(tempfile.mkdtemp()) / "pad.json"
        path.write_text(json.dumps({"profiles": profiles, **extra}))
        return PadStore(path), path

    def test_a_file_with_only_the_first_four_buttons_still_gives_every_button_a_key(self):
        four = {"A": "KEY_ENTER", "B": "KEY_ESC", "X": "KEY_LEFTCTRL+KEY_LEFTALT+KEY_H", "Y": "KEY_TAB"}
        for version in ({}, {"version": 1}):
            store, _ = self.load({"launcher": {"layer": None, "base": dict(four), "layer_map": {}},
                                  "default": {"layer": "X", "base": dict(four), "layer_map": {}},
                                  "app:Player": {"layer": None, "base": {"A": "KEY_SPACE"}, "layer_map": {}}}, **version)
            for name in ("launcher", "default"):
                self.assertEqual(set(store.profiles[name]["base"]), set(HARDWARE), (name, version))
            self.assertTrue({"L", "R", "SELECT", "START"} <= set(store.profiles["app:Player"]["base"]), version)   # an app profile may
            self.assertEqual(store.profiles["app:Player"]["base"]["A"], "KEY_SPACE")                               # leave others out

    def test_a_current_file_is_never_rewritten_just_by_being_read(self):
        store, path = self.load({"default": {"layer": None, "base": {"A": "KEY_ENTER"}, "layer_map": {}}}, version=PAD_VERSION)
        before = path.read_text()
        PadStore(path)
        self.assertEqual(path.read_text(), before)
        self.assertNotIn("START", store.profiles["default"]["base"])             # the user's choice (nothing) is respected


if __name__ == "__main__":
    unittest.main()
