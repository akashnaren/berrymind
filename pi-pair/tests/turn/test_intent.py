"""The turn decision: search unless the line is a closed local task."""

from __future__ import annotations

import unittest
from unittest import mock

from pair.turn import route as route_module
from pair.turn.intent import ASK, CHAT, FOLLOW, TOOL, decide
from pair.turn.route import CHAT as LABEL_CHAT
from pair.turn.route import TASK, WORLD, label, route, standalone
from pair.turn.shape import ATTACH_MARK

# model word, label
_WORDS = (
    ("smalltalk", "chat"),
    ("Smalltalk.", "chat"),
    ("edit", "task"),
    ("question", "world"),
    ("Question: top 5 films", "world"),
    ("summarize", "world"),
    ("", "world"),
)
# model rewrite, line, previous user turn, question
_OVERLAP = (
    (
        "how many legs does a spider have",
        "and this weekend?",
        "weather in Oslo",
        "weather in Oslo and this weekend?",
    ),
    (
        "what is the weather in Oslo this weekend",
        "and this weekend?",
        "weather in Oslo",
        "what is the weather in Oslo this weekend",
    ),
)
# model rewrite, line, question
_REWRITES = (
    ("What is the capital of Korea?", "and Korea?", "What is the capital of Korea?"),
    ("When was *1984* published?", "when was it", "When was 1984 published?"),
    ("word " * 40, "and Korea?", "and Korea?"),
    ("one\ntwo", "and Korea?", "and Korea?"),
    ("", "and Korea?", "and Korea?"),
)


def _sorted(label: str, question: str = ""):
    return lambda line, before, answer: (label, question or line)


class RouteWords(unittest.TestCase):
    def test_a_word_is_a_label_and_unclear_is_world(self):
        for reply, want in _WORDS:
            self.assertEqual(label(reply), want, reply)

    def test_a_rewrite_is_kept_only_when_it_is_one_short_question(self):
        for reply, line, want in _REWRITES:
            self.assertEqual(standalone(reply, line), want, reply)

    def test_a_rewrite_needs_a_content_word_from_the_turn(self):
        for reply, line, before, want in _OVERLAP:
            self.assertEqual(standalone(reply, line, before), want, reply)

    def test_a_failed_call_is_a_search(self):
        with mock.patch.object(route_module, "ask", side_effect=OSError("down")):
            self.assertEqual(
                route({}, "ollama", "m", "top 5", "", ""), (WORLD, "top 5")
            )

    def test_only_a_world_line_with_an_earlier_turn_is_rewritten(self):
        replies = iter(["what is the capital of Denmark", "question"])
        calls = []
        with mock.patch.object(
            route_module, "ask", lambda *args: calls.append(args[3]) or next(replies)
        ):
            got = route(
                {}, "ollama", "m", "and Denmark?", "capital of Sweden", "Stockholm."
            )
        self.assertEqual(got, (WORLD, "what is the capital of Denmark"))
        self.assertIn("capital of Sweden", calls[0][-1]["content"])
        with mock.patch.object(route_module, "ask", return_value="question") as only:
            route({}, "ollama", "m", "top 5 films", "", "")
            route({}, "ollama", "m", "hi", "", "")
        self.assertEqual(only.call_count, 2)
        with mock.patch.object(route_module, "ask", return_value="smalltalk") as closed:
            self.assertEqual(
                route({}, "ollama", "m", "thanks", "hi", "Hi!"), (CHAT, "thanks")
            )
        self.assertEqual(closed.call_count, 2)


class Decisions(unittest.TestCase):
    def test_label_to_decision(self):
        rows = (
            (_sorted(LABEL_CHAT), False, CHAT, False),
            (_sorted(TASK), False, ASK, False),
            (_sorted(TASK), True, FOLLOW, False),
            (_sorted(WORLD), False, ASK, True),
        )
        for sort, prior, intent, search in rows:
            choice = decide("any line", forced=True, prior=prior, route=sort)
            self.assertEqual((choice.intent, choice.search), (intent, search))

    def test_a_world_turn_searches_the_standalone_question(self):
        choice = decide(
            "and Denmark?",
            forced=True,
            prior=True,
            before="capital of Sweden",
            answer="Stockholm.",
            route=_sorted(WORLD, "capital of Denmark"),
        )
        self.assertEqual(choice.query, "capital of Denmark")

    def test_search_off_never_searches(self):
        self.assertFalse(
            decide("top 5 films", forced=False, route=_sorted(WORLD)).search
        )

    def test_arithmetic_and_attachments_are_closed_without_the_model(self):
        def never(*args):
            raise AssertionError("no model call")

        self.assertFalse(decide("What is 2+2?", forced=True, route=never).search)
        attached = decide(f"read this{ATTACH_MARK}text", forced=True, route=never)
        self.assertEqual(
            (attached.intent, attached.images, attached.search), (TOOL, True, False)
        )

    def test_no_route_means_the_search_control_decides(self):
        self.assertTrue(decide("top 5 films", forced=True).search)
        self.assertFalse(decide("top 5 films", forced=False).search)


if __name__ == "__main__":
    unittest.main()
