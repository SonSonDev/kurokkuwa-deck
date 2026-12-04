import tempfile
import unittest
from pathlib import Path

from kurokkuwa_explorer import reading as r


class LoadTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)

    def write(self, name, data):
        p = self.d / name
        p.write_bytes(data if isinstance(data, bytes) else data.encode())
        return p

    def test_plain_text_and_line_endings(self):
        t = r.load_text(self.write("a.txt", "one\r\ntwo\rthree\nfour"))
        self.assertEqual(t.lines, ("one", "two", "three", "four"))
        self.assertFalse(t.truncated or t.binary)

    def test_binary_is_detected(self):
        self.assertTrue(r.load_text(self.write("b.bin", b"abc\x00def")).binary)

    def test_latin1_falls_back(self):
        t = r.load_text(self.write("l.txt", "café".encode("latin-1")))
        self.assertEqual((t.lines, t.encoding), (("café",), "latin-1"))

    def test_big_files_are_cut_without_breaking_a_character(self):
        p = self.write("big.txt", "é" * 100)
        t = r.load_text(p, limit=51)                                   # 51 bytes: cuts the 26th "é" in two
        self.assertTrue(t.truncated)
        self.assertEqual(t.encoding, "utf-8")
        self.assertEqual(t.lines, ("é" * 25,))

    def test_missing_file(self):
        self.assertNotEqual(r.load_text(self.d / "nope").error, "")

    def test_empty_file(self):
        self.assertEqual(r.load_text(self.write("e.txt", "")).lines, ("",))


class WrapTests(unittest.TestCase):
    measure = staticmethod(len)

    def test_short_lines_are_untouched(self):
        self.assertEqual(r.wrap_line("hello", 10, self.measure), ["hello"])
        self.assertEqual(r.wrap_line("", 10, self.measure), [""])

    def test_breaks_at_spaces(self):
        self.assertEqual(r.wrap_line("the quick brown fox jumps", 10, self.measure), ["the quick", "brown fox", "jumps"])

    def test_breaks_inside_a_long_word(self):
        self.assertEqual(r.wrap_line("abcdefghijklmnop", 6, self.measure), ["abcdef", "ghijkl", "mnop"])

    def test_nothing_is_lost_and_every_piece_fits(self):
        text = "word " * 40 + "x" * 50
        pieces = r.wrap_line(text, 17, self.measure)
        self.assertTrue(all(len(p) <= 17 for p in pieces))
        self.assertEqual("".join(pieces).replace(" ", ""), text.replace(" ", ""))

    def test_a_width_smaller_than_a_character_still_terminates(self):
        self.assertEqual("".join(r.wrap_line("abc", 0, self.measure)), "abc")
        self.assertEqual("".join(r.wrap_line("abc", 1, lambda s: len(s) * 5)), "abc")


class MarkdownTests(unittest.TestCase):
    def test_blocks(self):
        md = ["# Title", "", "Some **bold** and `code` and [a link](http://x).", "## Sub", "- one", "  - nested", "1. first", "> quoted",
              "---", "```", "# not a heading", "```", "### Small"]
        out = r.render_markdown(md)
        kinds = [(m.kind, m.text) for m in out]
        self.assertEqual(kinds[0], ("h1", "Title"))
        self.assertEqual(kinds[2], ("text", "Some bold and code and a link."))
        self.assertEqual(kinds[3], ("h2", "Sub"))
        self.assertEqual((out[4].kind, out[4].marker, out[4].indent), ("bullet", "•", 0))
        self.assertEqual(out[5].indent, 1)
        self.assertEqual((out[6].kind, out[6].marker), ("number", "1."))
        self.assertEqual(out[7].kind, "quote")
        self.assertEqual(out[8].kind, "rule")
        self.assertEqual((out[9].kind, out[9].text), ("code", "# not a heading"))
        self.assertEqual(out[10].kind, "h3")

    def test_underscores_inside_words_are_left_alone(self):
        self.assertEqual(r.strip_inline("snake_case_name and *em*"), "snake_case_name and em")


if __name__ == "__main__":
    unittest.main()
