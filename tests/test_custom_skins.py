import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from kurokkuwa_ui import skin as skin_module
from kurokkuwa_ui.skin import make_skin, skin_keys
from kurokkuwa_ui.skins.custom import load_custom_skins


class CustomSkinTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.before = dict(skin_module._REGISTRY)
        self.addCleanup(lambda: (skin_module._REGISTRY.clear(), skin_module._REGISTRY.update(self.before)))

    def write(self, name, spec):
        (self.dir / name).write_text(json.dumps(spec) if not isinstance(spec, str) else spec)

    def test_a_json_skin_is_a_new_look_made_of_an_existing_one(self):
        skin_keys()  # make sure the built-ins are registered
        self.write("a.json", {"key": "midnight", "label": "Midnight", "base": "silkscreen", "default_variant": "violet",
                              "variants": {"violet": {"from": "orange", "accent": "#B18CFF"}, "plain": {}}})
        self.assertEqual(load_custom_skins(self.dir), [])
        self.assertIn("midnight", skin_keys())
        s = make_skin("midnight")
        self.assertEqual((s.label, s.variant, s.palette.accent), ("Midnight", "violet", (0xB1, 0x8C, 0xFF)))
        self.assertEqual(make_skin("midnight", "plain").palette.accent, make_skin("silkscreen", "orange").palette.accent)
        self.assertEqual(make_skin("silkscreen").palette.accent, (0xFF, 0x5A, 0x1F))  # the base is untouched

    def test_bad_files_are_reported_and_skipped(self):
        skin_keys()
        self.write("not-json.json", "{")
        self.write("no-base.json", {"key": "x", "base": "nope", "variants": {"a": {}}})
        self.write("bad-colour.json", {"key": "y", "base": "swiss", "variants": {"a": {"accent": "red"}}})
        self.write("clash.json", {"key": "swiss", "base": "swiss", "variants": {"a": {}}})
        self.write("empty.json", {"key": "z", "base": "swiss", "variants": {}})
        problems = load_custom_skins(self.dir)
        self.assertEqual(len(problems), 5)
        self.assertEqual(sorted(skin_keys()), sorted(self.before))

    def test_missing_folder_is_fine(self):
        self.assertEqual(load_custom_skins(self.dir / "nope"), [])


if __name__ == "__main__":
    unittest.main()
