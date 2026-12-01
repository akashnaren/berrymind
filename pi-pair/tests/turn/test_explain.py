"""General explanations stay short. Other turns keep their level budget."""

from __future__ import annotations

import unittest

from pair.turn.shape import (
    EFFORT_HINT,
    EXPLAIN_HINT,
    EXPLAIN_PREDICT,
    LIST_HINT,
    concise_explanation,
    explanation_limit,
    shape_messages,
    structure_hint,
)

_ROWS = (
    ("Explain what a Raspberry Pi is", "medium", 256, True, EXPLAIN_PREDICT),
    ("What is photosynthesis?", "medium", 256, True, EXPLAIN_PREDICT),
    ("How does a transistor work?", "low", 96, True, 96),
    ("Explain recursion in detail", "medium", 256, False, 256),
    ("Explain what a Raspberry Pi is", "high", 512, False, 512),
    ("What is 2+2?", "medium", 256, False, 256),
    ("latest Nvidia stock price", "medium", 256, False, 256),
    ("What is the latest news?", "medium", 256, False, 256),
    ("hi", "medium", 256, False, 256),
    ("What are the top 5 programming languages?", "medium", 256, False, 256),
    ("Explain the steps to boil an egg", "medium", 256, False, 256),
    ("Explain what a Raspberry Pi is", "", 256, False, 256),
)


class ExplainBudget(unittest.TestCase):
    def test_explanations_are_three_to_five_sentences(self):
        for prompt, effort, budget, short, cap in _ROWS:
            with self.subTest(prompt=prompt, effort=effort):
                self.assertEqual(concise_explanation(prompt, effort), short)
                self.assertEqual(explanation_limit(prompt, budget, effort), cap)
                shaped = shape_messages(
                    [{"role": "user", "content": prompt}], prompt, effort=effort
                )
                tail = shaped[-1]["content"]
                if short:
                    self.assertIn(EXPLAIN_HINT, tail)
                    self.assertNotIn(EFFORT_HINT[effort], tail)
                elif effort in EFFORT_HINT and effort != "high":
                    self.assertIn(EFFORT_HINT[effort], tail)
                    self.assertNotIn(EXPLAIN_HINT, tail)
                if effort == "high":
                    self.assertIn(EFFORT_HINT["high"], tail)

    def test_a_list_request_gets_a_list_hint(self):
        for prompt in (
            "List three owl facts",
            "Give me 5 tips for sleep",
            "bullet points on Rome",
        ):
            self.assertEqual(structure_hint(prompt), LIST_HINT, prompt)
        for prompt in ("Explain recursion", "Make a flowchart of login"):
            self.assertNotEqual(structure_hint(prompt), LIST_HINT, prompt)
