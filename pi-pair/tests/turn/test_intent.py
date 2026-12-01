"""The grounding decision, by behavior class: local, attribute, retrieve."""

from __future__ import annotations

import unittest

from pair.turn.intent import ATTRIBUTE, LOCAL, RETRIEVE, decide

# Closed tasks never reach the world. One thing plus one property tries its
# resolver first. Everything else about the world retrieves when Search is on.
_ROWS = (
    # prompt, forced, grounding
    ("hi there", True, LOCAL),
    ("who are you", True, LOCAL),
    ("write a poem about owls", True, LOCAL),
    ("what do you think of my plan", True, LOCAL),
    ("I loved a film last night", True, LOCAL),
    ("What is 2+2?", True, LOCAL),
    ("capital of Vietnam", True, ATTRIBUTE),
    ("capital of Vietnam", False, ATTRIBUTE),
    ("how tall is Denali", True, ATTRIBUTE),
    ("weather in Fremont today", True, ATTRIBUTE),
    ("weather in Fremont today", False, LOCAL),
    ("latest Nvidia stock price", True, ATTRIBUTE),
    ("Who is Barack Obama", True, ATTRIBUTE),
    ("what is photosynthesis", True, RETRIEVE),
    ("what is photosynthesis", False, LOCAL),
    ("how a lock works", True, RETRIEVE),
    ("who is leading the league", True, RETRIEVE),
    ("5 films about space", True, RETRIEVE),
    ("what are the largest cities", True, RETRIEVE),
    ("best films of 2025", True, RETRIEVE),
    ("latest news about the bank", True, RETRIEVE),
    ("search for raspberry pi news", False, RETRIEVE),
)
# prompt, previous user line, previous answer, grounding, resolved line
_FOLLOW = (
    (
        "and Denmark?",
        "capital of Sweden",
        "Stockholm.",
        ATTRIBUTE,
        "capital of Denmark",
    ),
    ("and then?", "what changed", "A short note.", LOCAL, "and then?"),
    ("make it shorter", "what changed", "A short note.", LOCAL, "make it shorter"),
    (
        "who directed the second one",
        "5 films",
        "- Alien\n- Brazil (1985)\n- Dune",
        ATTRIBUTE,
        "who directed Brazil",
    ),
    ("tell me about that one", "5 films", "- Alien", ATTRIBUTE, "tell me about Alien"),
    ("who directed the first one", "I loved a film", "It was great.", LOCAL, ""),
)


class GroundingTable(unittest.TestCase):
    def test_rows(self):
        for prompt, forced, grounding in _ROWS:
            choice = decide(prompt, forced=forced)
            self.assertEqual(choice.grounding, grounding, prompt)
            self.assertEqual(choice.search, grounding != LOCAL, prompt)
            self.assertEqual(choice.mode, "flash", prompt)

    def test_follow_ups_resolve_before_grounding(self):
        for prompt, before, answer, grounding, line in _FOLLOW:
            choice = decide(
                prompt, forced=True, prior=True, before=before, answer=answer
            )
            self.assertEqual(choice.grounding, grounding, prompt)
            if line:
                self.assertEqual(choice.plan.query, line, prompt)
            else:
                self.assertEqual(choice.plan.query, prompt, prompt)

    def test_images_take_the_tool_path(self):
        choice = decide("read this image text", forced=True)
        self.assertTrue(choice.images)
        self.assertEqual(choice.grounding, LOCAL)


if __name__ == "__main__":
    unittest.main()
