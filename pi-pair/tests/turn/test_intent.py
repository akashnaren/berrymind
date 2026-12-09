"""One table for the turn intent. Search, cards, and chat stay on this decision."""

from __future__ import annotations

import unittest

from pair.turn.intent import decide

# prompt, forced, prior, intent, search, images
_ROWS = (
    ("Hello", True, False, "chat", False, False),
    ("hi there", True, False, "chat", False, False),
    ("thanks", True, False, "chat", False, False),
    ("who are you", True, False, "chat", False, False),
    ("good morning", False, False, "chat", False, False),
    ("what is photosynthesis", True, False, "knowledge", True, False),
    ("what is photosynthesis", False, False, "knowledge", False, False),
    ("explain recursion", True, False, "knowledge", True, False),
    ("fun fact about owls", True, False, "open", True, False),
    ("write a poem about owls", True, False, "open", False, False),
    ("what do you think of my plan", True, False, "open", False, False),
    ("What is 2+2?", True, False, "knowledge", False, False),
    ("latest Nvidia stock price", True, False, "fresh", True, False),
    ("weather in Fremont today", True, False, "fresh", True, False),
    ("weather in Fremont today", False, False, "fresh", False, False),
    ("search for raspberry pi news", False, False, "fresh", True, False),
    ("read this image text", True, False, "tool", False, True),
    ("make it shorter", True, True, "followup", False, False),
    ("make it shorter", True, False, "followup", False, False),
    ("how does a transistor work", True, False, "knowledge", True, False),
)


class IntentTable(unittest.TestCase):
    def test_rows(self):
        self.assertGreaterEqual(len(_ROWS), 15)
        for prompt, forced, prior, intent, search, images in _ROWS:
            choice = decide(prompt, forced=forced, prior=prior)
            self.assertEqual(choice.intent, intent, prompt)
            self.assertEqual(choice.search, search, prompt)
            self.assertEqual(choice.images, images, prompt)
            self.assertEqual(choice.mode, "flash", prompt)
            if intent in {"chat", "followup"}:
                self.assertFalse(choice.search, prompt)
