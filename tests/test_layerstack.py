"""The shared stack of modal layers."""
import unittest

from kurokkuwa_ui.layerstack import CLOSE, LayerStack


class Fake:
    def __init__(self, name="fake", answer=None, **attrs):
        self.name, self.context, self.answer, self.seen = name, "ctx-" + name, answer, []
        self.__dict__.update(attrs)

    def handle(self, action):
        self.seen.append(action)
        return self.answer

    def draw(self, p):
        pass


class LayerStackTests(unittest.TestCase):
    def test_it_is_a_list_so_apps_and_tests_can_index_and_compare_it(self):
        s = LayerStack()
        self.assertEqual(s, [])
        a = s.push(Fake("a"))
        self.assertIs(s[-1], a)
        self.assertIs(s.top, a)

    def test_the_context_is_the_top_layers_or_the_default(self):
        s = LayerStack()
        self.assertEqual(s.context("home"), "home")
        s.push(Fake("a"))
        s.push(Fake("b"))
        self.assertEqual(s.context("home"), "ctx-b")

    def test_an_empty_stack_asks_for_nothing(self):
        s = LayerStack()
        self.assertFalse(s.wants_raw_keys() or s.accepts_text() or s.is_live())
        self.assertIsNone(s.own_menu())
        self.assertFalse(s.dispatch("x"))

    def test_optional_capabilities_default_to_off(self):
        s = LayerStack([Fake()])
        self.assertFalse(s.wants_raw_keys() or s.accepts_text() or s.is_live())
        self.assertIsNone(s.own_menu())

    def test_capabilities_are_read_from_the_top_layer_only(self):
        typed, raw = [], []
        s = LayerStack([Fake("below", accepts_text=True), Fake("top", wants_raw_keys=True, raw_chord=raw.append,
                                                                 type_text=typed.append, live=True)])
        self.assertTrue(s.wants_raw_keys() and s.is_live())
        self.assertFalse(s.accepts_text())
        s.raw_chord("ctrl+c")
        self.assertEqual(raw, ["ctrl+c"])

    def test_dispatch_gives_the_action_to_the_top_layer_only(self):
        a, b = Fake("a"), Fake("b")
        s = LayerStack([a, b])
        self.assertTrue(s.dispatch("nav.down"))
        self.assertEqual((a.seen, b.seen), ([], ["nav.down"]))
        self.assertEqual(len(s), 2)

    def test_a_layer_answering_close_is_removed_and_its_follow_up_runs_after(self):
        order = []
        top = Fake("top", answer=CLOSE, after_close=lambda: order.append(("after", len(s))))
        s = LayerStack([Fake("below"), top])
        s.dispatch("ui.confirm", on_closed=lambda layer: order.append(("closed", layer.name)))
        self.assertEqual(order, [("closed", "top"), ("after", 1)])        # already gone when its follow-up runs
        self.assertEqual([l.name for l in s], ["below"])

    def test_a_layer_that_marks_itself_closed_goes_even_without_a_close_answer(self):
        s = LayerStack([Fake("a", closed=True)])
        s.dispatch("anything")
        self.assertEqual(s, [])

    def test_layers_below_that_closed_themselves_are_reaped_with_it(self):
        s = LayerStack([Fake("below", closed=True), Fake("top", answer=CLOSE)])
        s.dispatch("x")
        self.assertEqual(s, [])

    def test_reap_removes_every_closed_layer_in_order_and_says_so(self):
        gone = []
        s = LayerStack([Fake("a", closed=True), Fake("b"), Fake("c", closed=True)])
        self.assertTrue(s.reap(on_closed=lambda l: gone.append(l.name)))
        self.assertEqual((gone, [l.name for l in s]), (["a", "c"], ["b"]))
        self.assertFalse(s.reap())

    def test_after_close_may_push_a_layer_without_being_lost(self):
        s = LayerStack()
        s.push(Fake("dialog", answer=CLOSE, after_close=lambda: s.push(Fake("next"))))
        s.dispatch("ok")
        self.assertEqual([l.name for l in s], ["next"])


if __name__ == "__main__":
    unittest.main()
