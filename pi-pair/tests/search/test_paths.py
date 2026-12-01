"""Which path each kind of question takes, and that its results reach the prompt.

Each table is the whole contract for one mechanism; none of the rows names a
thing the code has been taught.
"""

from __future__ import annotations

import unittest
from unittest import mock

from pair.model.knobs import search_note_limit
from pair.search import retrieve
from pair.search.passages import best, canon_url, chunks, unique
from pair.search.providers import answers_alone, select
from pair.search.retrieve import lookup_web
from pair.turn import route as route_module
from pair.turn.intent import decide
from pair.turn.shape import fit_messages, prompt_tokens
from tests.search.test_search import _many_html, _Resp


class Paths(unittest.TestCase):
    def test_each_question_class_reaches_its_provider_or_the_web(self):
        for line, want, alone in (
            ("weather in Paris", "weather", True),
            ("AAPL stock price", "quote", True),
            ("convert 100 usd to eur", "currency", True),
            ("5 miles to km", "units", True),
            ("what time is it in Tokyo", "time", True),
            ("who is Ada Lovelace", "wikipedia", False),
            ("why is the sky blue", "", False),
        ):
            with self.subTest(line):
                names = [p.name for p in select(line)]
                self.assertEqual(want in names, bool(want), names)
                self.assertEqual(answers_alone(line), alone)

    def test_each_line_is_decided_onto_local_chart_or_search(self):
        world = mock.Mock(return_value=(route_module.WORLD, "why is the sky blue"))
        for line, local, chart, search in (
            ("what is 17% of 340", True, "", False),
            ("chart chips 3, pretzels 5", True, "", False),
            ("chart the populations of the 5 largest cities", False, True, True),
            ("why is the sky blue", False, "", True),
        ):
            with self.subTest(line):
                got = decide(line, forced=True, route=world)
                self.assertEqual(
                    (bool(got.local), bool(got.chart), got.search),
                    (local, bool(chart), search),
                )

    def test_a_final_provider_answers_without_starting_a_web_search(self):
        with mock.patch.object(retrieve, "web_results") as web:
            found = lookup_web("5 miles to km", opener=None)
        web.assert_not_called()
        self.assertEqual(found["trace"]["answered"], "units")


class Passages(unittest.TestCase):
    PAGES = {
        0: "Home. Menu. Hamlet is a tragedy written by William Shakespeare around 1600. It is long.",
        1: "Cookie notice. Hamlet is a tragedy written by William Shakespeare around 1600. Other plays exist.",
        2: "The Eiffel Tower is 330 metres tall and stands in Paris.",
    }

    def test_the_relevant_sentence_is_kept_once_and_the_rest_is_not(self):
        got = best("who wrote hamlet", self.PAGES, 500)
        kept = [text for rows in got.values() for _score, text in rows]
        self.assertEqual(len(kept), 1)
        self.assertIn("Shakespeare", kept[0])

    def test_the_budget_is_a_hard_cap_and_a_page_is_never_whole(self):
        long = " ".join(
            f"The hamlet fact number {i} is about hamlet." for i in range(80)
        )
        got = best("hamlet facts", {0: long, 1: long + " more"}, 200)
        self.assertLessEqual(
            sum(len(t) for rows in got.values() for _s, t in rows), 200
        )
        self.assertTrue(all(len(c) <= 320 for c in chunks(long)))

    def test_the_same_page_and_the_same_text_arrive_once(self):
        text = "a long enough snippet that says the very same thing twice over"
        rows = [
            {
                "url": "https://www.example.com/a/?utm_source=x",
                "title": "A",
                "snippet": text,
            },
            {
                "url": "http://example.com/a#top",
                "title": "A",
                "snippet": "other words entirely here",
            },
            {"url": "https://example.org/b", "title": "B", "snippet": text},
            {
                "url": "https://example.net/c",
                "title": "C",
                "snippet": "something quite different about cats",
            },
        ]
        self.assertEqual(canon_url(rows[0]["url"]), canon_url(rows[1]["url"]))
        self.assertEqual([r["title"] for r in unique(rows)], ["A", "C"])


class Reach(unittest.TestCase):
    PAGE = (
        "<html><body><p>Menu Home About.</p>"
        "<p>The Zeta bridge opened to traffic in 1931 after six years of work.</p>"
        "<p>Visit our shop for gifts and cards.</p></body></html>"
    )

    def test_the_passage_that_answers_reaches_the_notes_with_a_trace(self):
        def opener(request, timeout=None):
            if "lite.duckduckgo.com/lite" in request.full_url:
                return _Resp(_many_html())
            return _Resp(self.PAGE)

        found = lookup_web("when did the Zeta bridge open", opener=opener, deep=True)
        self.assertIn("opened to traffic in 1931", found["context"])
        self.assertNotIn("gifts and cards", found["context"])
        self.assertGreater(found["trace"]["passages"], 0)
        self.assertEqual(
            found["trace"]["providers"],
            [p.name for p in select("when did the Zeta bridge open")],
        )

    def test_a_repeat_question_is_served_from_the_cache_without_fetching(self):
        calls = []

        def web(*args, **kwargs):
            calls.append(args)
            return [{"title": "T", "url": "https://example.com/x", "snippet": "a fact"}]

        with mock.patch.object(retrieve, "web_results", web):
            retrieve.lookup_web("cache probe one", limit=3)
            again = retrieve.lookup_web("cache probe one", limit=3)
        self.assertEqual(len(calls), 1)
        self.assertTrue(again["trace"]["cache"])

    def test_each_mode_has_its_own_hard_note_budget(self):
        self.assertLess(search_note_limit(), search_note_limit(pro=True))

    def test_the_prompt_size_grows_with_its_rows(self):
        one = prompt_tokens([{"content": "x" * 400}])
        self.assertGreater(prompt_tokens([{"content": "x" * 400}] * 2), one)


class Budget(unittest.TestCase):
    def test_the_question_outlives_recent_turns_and_recent_outlive_older(self):
        rows = [{"role": "system", "content": "You are a helper."}]
        for i in range(8):
            rows += [
                {"role": "user", "content": f"turn {i} " + "word " * 120},
                {"role": "assistant", "content": f"reply {i} " + "word " * 120},
            ]
        rows.append({"role": "user", "content": "the final question"})
        kept = [r["content"] for r in fit_messages(rows, {"num_ctx": 1024})]
        self.assertEqual(kept[-1], "the final question")
        firsts = [int(c.split()[1]) for c in kept if c.startswith("turn ")]
        self.assertTrue(firsts)
        self.assertNotIn(0, firsts)
        self.assertEqual(firsts, sorted(firsts))
        self.assertEqual(max(firsts), 7)


if __name__ == "__main__":
    unittest.main()
