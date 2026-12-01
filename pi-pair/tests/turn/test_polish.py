"""Local answers, source citing, sentence limits, page ranking, hedged fetches.

Each table is the whole contract for one mechanism; none of the rows names a
thing the code has been taught.
"""

from __future__ import annotations

import time
import unittest

from pair.search import lookup as search
from pair.search.answer import (
    cite_sources,
    explains,
    extract_fact,
    limit_sentences,
    pick_place,
    rank_pages,
)
from pair.turn.calc import answer as calc_answer
from pair.turn.chart import reply as chart_reply
from pair.turn.shape import (
    SMALLTALK,
    SMALLTALK_SHOTS,
    SMALLTALK_TEMPERATURE,
    smalltalk_messages,
    structure_hint,
)


class Local(unittest.TestCase):
    def test_arithmetic_is_evaluated_without_the_model(self):
        for text, expected in (
            ("17% of 340", "17% of 340 = 57.8"),
            ("what is 17% of 340?", "17% of 340 = 57.8"),
            ("What's 15 percent of 80", "15% of 80 = 12"),
            ("what is 12*4", "12*4 = 48"),
            ("calculate 2^10", "2^10 = 1024"),
            ("how much is 1,200 / 4", "1200 / 4 = 300"),
            ("what is 2024-01-05", None),
            ("what is 5 plus 5", None),
            ("what is the speed of light", None),
            ("call 555-1234", None),
            ("what is 1/0", None),
        ):
            with self.subTest(text):
                self.assertEqual(calc_answer(text), expected)

    def test_a_chart_with_its_data_is_built_not_generated(self):
        table = "```plot\n| label | value |\n| --- | --- |\n{rows}\n```"
        for text, expected in (
            (
                "chart of north 2 and south 4",
                table.format(rows="| north | 2 |\n| south | 4 |"),
            ),
            (
                "plot a bar chart of picnic foods with apples at 2 and bread at 4",
                table.format(rows="| apples | 2 |\n| bread | 4 |"),
            ),
            ("graph apples: 3, pears: 5, kiwis 1", None),
            ("plot sin(x)", "```plot\nsin(x)\n```"),
            ("graph y = x^2", "```plot\nx^2\n```"),
            ("plot the weather", None),
            ("make a chart of sales", None),
        ):
            with self.subTest(text):
                got = chart_reply(text)
                if text.startswith("graph apples"):
                    self.assertIn("| kiwis | 1 |", got or "")
                else:
                    self.assertEqual(got, expected)


class Prompts(unittest.TestCase):
    def test_small_talk_replies_to_the_act_with_fixed_examples_and_low_temperature(
        self,
    ):
        rows = smalltalk_messages("thanks")
        self.assertEqual(rows[0], {"role": "system", "content": SMALLTALK})
        self.assertIn("thanks gets a welcome", SMALLTALK)
        self.assertEqual(len(rows), 2 + 2 * len(SMALLTALK_SHOTS))
        self.assertEqual(rows[-1], {"role": "user", "content": "thanks"})
        self.assertLessEqual(SMALLTALK_TEMPERATURE, 0.3)

    def test_explanations_ask_for_three_to_five_sentences(self):
        self.assertIn("three to five", structure_hint("how does a fridge work") or "")
        self.assertIsNone(structure_hint("hello"))
        for text, expected in (
            ("how does a fridge work", True),
            ("why is the sky blue", True),
            ("explain recursion", True),
            ("what is a zebra", False),
            ("who founded Microsoft", False),
        ):
            self.assertEqual(explains(text), expected, text)

    def test_an_explanation_keeps_at_most_five_whole_sentences(self):
        six = " ".join(f"Sentence {n} here." for n in range(1, 7))
        five = " ".join(f"Sentence {n} here." for n in range(1, 6))
        listed = "- one.\n- two.\n- three.\n- four.\n- five.\n- six."
        for text, expected in (
            (six, five),
            (five, five),
            ("Short.", "Short."),
            (listed, listed),
        ):
            self.assertEqual(limit_sentences(text), expected)


class Cited(unittest.TestCase):
    NOTE = {
        "status": "ok",
        "sources": [
            {
                "title": "Milk prices fall",
                "source": "DairyReporter",
                "date": "2026-11-30",
            },
            {"title": "Dairy outlook", "url": "https://www.example.org/x"},
        ],
    }

    def test_retrieved_notes_are_summarized_with_sources_not_dropped(self):
        headlines = "- Milk prices fall (DairyReporter)\n- Dairy outlook (https://www.example.org/x)"
        for reply, expected in (
            ("", headlines),
            ("I couldn't find that.", headlines),
            (
                "Milk prices are falling.",
                "Milk prices are falling.\n\nSources: DairyReporter, example.org",
            ),
            (
                "Per DairyReporter, milk prices are falling.",
                "Per DairyReporter, milk prices are falling.",
            ),
        ):
            with self.subTest(reply):
                self.assertEqual(cite_sources(reply, self.NOTE), expected)
        direct = {**self.NOTE, "answer": "AAPL is $1."}
        self.assertEqual(cite_sources("x", direct), "x")
        self.assertEqual(cite_sources("x", {"status": "failed"}), "x")


class Ranking(unittest.TestCase):
    def test_the_title_that_is_the_subject_beats_a_near_page(self):
        def page(title, description=""):
            return {"title": title, "description": description}

        for subject, phrase, pages, expected, *asked in (
            (
                "owls",
                "",
                [
                    page("OWLS", "Aviation mnemonic"),
                    page("Barn owl", "Index of animals"),
                    page("Owl"),
                ],
                "Owl",
            ),
            (
                "Moon",
                "distance of Moon",
                [
                    page("Far side of the Moon"),
                    page("Moon"),
                    page("Moon (disambiguation)"),
                ],
                "Moon",
            ),
            (
                "light",
                "speed of light",
                [page("Faster-than-light"), page("Speed of light")],
                "Speed of light",
            ),
            (
                "Apple",
                "",
                [
                    {"title": "Apple Inc.", "excerpt": "Founded in 1976 by Jobs"},
                    {"title": "Apple", "excerpt": "Edible fruit"},
                ],
                "Apple Inc.",
                "who founded Apple",
            ),
            ("NASA", "", [page("Nasa (name)"), page("NASA")], "NASA"),
            ("Crown", "", [page("List of crowns"), page("Crown")], "Crown"),
        ):
            query = asked[0] if asked else ""
            with self.subTest(subject):
                self.assertEqual(
                    rank_pages(pages, subject, phrase, query)["title"], expected
                )

    def test_a_measure_prefers_the_sentence_with_a_number_and_unit(self):
        extract = (
            "The speed of light is a constant. "
            "The speed of light in vacuum is 299792458 m/s. "
            "Speed matters."
        )
        self.assertEqual(
            extract_fact("speed of light", extract, True),
            "The speed of light in vacuum is 299792458 m/s.",
        )
        self.assertEqual(
            extract_fact("speed of light", extract, False),
            "The speed of light is a constant.",
        )


class Geocoding(unittest.TestCase):
    @staticmethod
    def town(name, country, region, population, code="PPL"):
        return {
            "name": name,
            "country_code": country,
            "country": {
                "US": "United States",
                "FR": "France",
                "GB": "United Kingdom",
                "IT": "Italy",
            }[country],
            "admin1": region,
            "population": population,
            "feature_code": code,
            "latitude": 1.0,
            "longitude": 2.0,
        }

    def test_the_biggest_settlement_wins_anywhere_and_the_us_only_breaks_close_ties(
        self,
    ):
        paris_fr = self.town("Paris", "FR", "Ile-de-France", 2_100_000, "PPLC")
        paris_tx = self.town("Paris", "US", "Texas", 25_000)
        london_uk = self.town("London", "GB", "England", 8_900_000, "PPLC")
        london_ky = self.town("London", "US", "Kentucky", 8_000)
        big_us = self.town("Springfield", "US", "Missouri", 169_000)
        big_uk = self.town("Springfield", "GB", "Essex", 120_000)
        far_us = self.town("Springfield", "US", "Ohio", 58_000)
        hill = {
            "name": "Parish",
            "feature_code": "HLL",
            "latitude": 1.0,
            "longitude": 2.0,
        }
        venice_it = self.town("Venice", "IT", "Veneto", 51_000, "PPLA")
        venice_ca = self.town("Venice", "US", "California", 41_000)
        for asked, rows, expected in (
            ("Venice", [venice_ca, venice_it], venice_it),
            ("Paris", [paris_tx, paris_fr], paris_fr),
            ("Paris", [paris_fr, paris_tx], paris_fr),
            ("London", [london_ky, london_uk], london_uk),
            ("Springfield", [big_uk, big_us], big_us),
            ("Springfield", [far_us, big_uk], big_uk),
            ("Paris, Texas", [paris_fr, paris_tx], paris_tx),
            ("Paris France", [paris_tx, paris_fr], paris_fr),
            ("Paris", [hill, paris_tx], paris_tx),
            ("Paris", [], None),
        ):
            with self.subTest(asked, rows=len(rows)):
                self.assertEqual(pick_place(rows, asked), expected)


class Hedge(unittest.TestCase):
    def setUp(self):
        self.real = search._fetch
        self.hedge = search.HEDGE_S
        search.HEDGE_S = 0.05
        self.addCleanup(setattr, search, "_fetch", self.real)
        self.addCleanup(setattr, search, "HEDGE_S", self.hedge)

    def test_a_hung_first_try_loses_to_the_second(self):
        seen = []

        def fetch(url, opener, timeout, cap, data=None, pooled=True):
            seen.append(pooled)
            if pooled:
                time.sleep(2)
                return b"slow", "x"
            return b"fast", "x"

        search._fetch = fetch
        started = time.monotonic()
        body, _ctype = search._fetch_retry("https://x/", None, time.monotonic() + 5)
        self.assertEqual(body, b"fast")
        self.assertLess(time.monotonic() - started, 1.5)
        self.assertEqual(seen, [True, False])

    def test_a_failed_first_try_is_retried_at_once_and_two_failures_raise(self):
        def flaky(url, opener, timeout, cap, data=None, pooled=True):
            if pooled:
                raise TimeoutError("tls")
            return b"ok", "x"

        search._fetch = flaky
        body, _ctype = search._fetch_retry("https://x/", None, time.monotonic() + 5)
        self.assertEqual(body, b"ok")

        def dead(url, opener, timeout, cap, data=None, pooled=True):
            raise TimeoutError("tls")

        search._fetch = dead
        with self.assertRaises(TimeoutError):
            search._fetch_retry("https://x/", None, time.monotonic() + 5)


if __name__ == "__main__":
    unittest.main()
