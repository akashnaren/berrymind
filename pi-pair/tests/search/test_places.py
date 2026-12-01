"""Capital and place aliases resolve to the entity Wikidata and Open-Meteo know."""

from __future__ import annotations

import unittest

from pair.search import lookup as search
from pair.search.answer import (
    LOOKUP_MISS,
    capital_place,
    fact_subject,
    quote_symbols,
    weather_place,
)
from pair.search.lookup import lookup_web

CAPITALS = (
    ("What is capital of USA", "United States"),
    ("What's the capital of US?", "United States"),
    ("what is the capital of the U.S.A.", "United States"),
    ("capital of United States", "United States"),
    ("What is the capital of the USA?", "United States"),
    ("capital of America", "United States"),
    ("What is the capital of the UK", "United Kingdom"),
    ("capital of U.K.", "United Kingdom"),
    ("What is the capital of Britain?", "United Kingdom"),
    ("capital of the UAE", "United Arab Emirates"),
    ("capital city of Germany", "Germany"),
    ("Texas capital", "Texas"),
    ("What is the capital of Australia?", "Australia"),
)
NOT_CAPITALS = ("what is venture capital", "what is the president of France")


class Places(unittest.TestCase):
    def test_capital_phrasings_and_aliases(self):
        for prompt, place in CAPITALS:
            with self.subTest(prompt):
                self.assertEqual(capital_place(fact_subject(prompt)), place)
        for prompt in NOT_CAPITALS:
            with self.subTest(prompt):
                self.assertEqual(capital_place(fact_subject(prompt)), "")

    def test_weather_and_stock_aliases(self):
        for prompt, place in (
            ("weather in NYC", "New York"),
            ("weather in SF", "San Francisco"),
            ("What's the weather in LA?", "Los Angeles"),
            ("weather in Oakland", "Oakland"),
        ):
            with self.subTest(prompt):
                self.assertEqual(weather_place(prompt), place)
        self.assertEqual(quote_symbols("Apple stock price")[0], "AAPL")
        self.assertEqual(quote_symbols("Tesla stock price")[0], "TSLA")

    def test_miss_text_names_no_source(self):
        def down(url, opener, timeout, cap, data=None):
            raise OSError("offline")

        previous = search._fetch
        search._fetch = down
        search._WEB_CACHE.clear()
        try:
            miss = lookup_web("What is capital of USA")
        finally:
            search._fetch = previous
            search._WEB_CACHE.clear()
        self.assertEqual(miss["answer"], LOOKUP_MISS)
        self.assertEqual(LOOKUP_MISS, "I couldn't look that up right now.")


if __name__ == "__main__":
    unittest.main()
