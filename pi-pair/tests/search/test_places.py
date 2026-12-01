"""Place and ticker resolution picks by signals in the responses, not by name.

The made-up places below are in no table anywhere. Wikidata and Yahoo are mocked
so each row shows which signal decided: carrying the property, sitelink count,
quote type, or a name match.
"""

from __future__ import annotations

import json
import unittest
from urllib.parse import parse_qs, urlparse

from pair.search import lookup as search
from pair.search.answer import (
    LOOKUP_MISS,
    capital_place,
    fact_subject,
    fact_topic,
    follow_query,
    quote_ask,
)
from pair.search.lookup import lookup_web
from tests.search.test_answer import _Resp


def _claim(**value):
    return [{"mainsnak": {"datavalue": {"value": value}}}]


# Wikidata: search hits per query, then the property each entity carries.
HITS = {
    "ZL": ["Q1", "Q2", "Q3"],
    "Zorland": ["Q3"],
    "Nowhere": ["Q1"],
    "Vell": ["Q5", "Q6"],
    "Brightport": ["Q8"],
    "BP": ["Q9", "Q8"],
}
LABELS = {
    "Q8": "Brightport",
    "Q1": "Zorish",
    "Q2": "Zorland",
    "Q3": "Zorland Union",
    "Q9": "Bpex",
}
PROPS = {
    ("Q2", "P36"): _claim(id="Q20"),
    ("Q3", "P36"): _claim(id="Q30"),
    ("Q5", "P36"): _claim(id="Q50"),
    ("Q6", "P36"): _claim(id="Q60"),
    ("Q8", "P625"): _claim(latitude=12.5, longitude=-45.25),
}
SITELINKS = {"Q2": 12, "Q3": 240, "Q5": 40, "Q6": 40}
CITIES = {"Q20": "Smallton", "Q30": "Bigburg", "Q50": "Fiveville", "Q60": "Sixville"}

# What a person types, the place we search for, and the capital that wins.
CAPITALS = (
    ("What is capital of ZL", "ZL", "Bigburg"),
    ("What's the capital of Zorland?", "Zorland", "Bigburg"),
    ("capital city of Vell", "Vell", "Fiveville"),
    ("Vell capital", "Vell", "Fiveville"),
)


def wikidata(query: dict):
    action = query["action"][0]
    if action == "wbsearchentities":
        ids = HITS.get(query["search"][0], [])
        rows = [{"id": i, "label": LABELS.get(i, i)} for i in ids]
        return {"search": rows}
    if action == "wbgetclaims":
        key = (query["entity"][0], query["property"][0])
        return {"claims": {key[1]: PROPS[key]} if key in PROPS else {}}
    if action == "wbgetentities" and "sitelinks" in query["props"][0]:
        ids = query["ids"][0].split("|")
        return {
            "entities": {
                i: {"sitelinks": {f"w{n}": {} for n in range(SITELINKS.get(i, 0))}}
                for i in ids
            }
        }
    ids = query["ids"][0].split("|")
    return {"entities": {i: {"labels": {"en": {"value": CITIES[i]}}} for i in ids}}


# Yahoo search: hits in score order. Only a tradable hit named like the ask counts.
YAHOO = {
    "Zorp": [
        {"symbol": "ZRP=F", "quoteType": "FUTURE", "shortname": "Zorp futures"},
        {"symbol": "OTHR", "quoteType": "EQUITY", "shortname": "Other Corp"},
        {"symbol": "ZRPC", "quoteType": "EQUITY", "shortname": "Zorp Corp."},
    ],
    "quibcoin": [
        {"symbol": "QBC-USD", "quoteType": "CRYPTOCURRENCY", "shortname": "Quibcoin"}
    ],
}


def opener(request, timeout=None):
    url = urlparse(request.full_url)
    query = parse_qs(url.query)
    if "wikidata.org" in url.netloc:
        body = wikidata(query)
    elif "geocoding-api" in url.netloc:
        body = {"results": []}
    elif "api.open-meteo.com" in url.netloc:
        OPENED.append((query["latitude"][0], query["longitude"][0]))
        body = {
            "current": {"temperature_2m": 70, "weather_code": 0},
            "daily": {
                "temperature_2m_max": [75, 80],
                "temperature_2m_min": [60, 61],
                "precipitation_probability_max": [0, 40],
            },
        }
    elif url.path.endswith("/rest.php/v1/search/page"):
        title = query["q"][0].split()[-1].capitalize()
        body = {"pages": [{"key": title, "title": title}]}
    elif "/api/rest_v1/page/summary/" in url.path:
        body = PAGES[url.path.rsplit("/", 1)[1]]
    elif url.path.endswith("/finance/search"):
        body = {"quotes": YAHOO.get(query["q"][0], [])}
    elif "/v8/finance/chart/" in url.path:
        symbol = url.path.rsplit("/", 1)[1]
        meta = {
            "symbol": symbol,
            "regularMarketPrice": 10.0,
            "chartPreviousClose": 9.0,
            "regularMarketTime": 1796072401,
            "exchangeTimezoneName": "UTC",
        }
        body = {"chart": {"result": [{"meta": meta}]}}
    else:
        raise AssertionError(request.full_url)
    return _Resp(json.dumps(body))


OPENED: list[tuple[str, str]] = []
LONG = "Quibs are small. " + "They hum a lot, and that is all we know. " * 30
PAGES = {
    "Quibs": {"title": "Quib", "extract": LONG, "content_urls": {}},
    "Mercury": {
        "title": "Mercury",
        "type": "disambiguation",
        "extract": "Mercury may refer to:",
    },
    "Zebra": {"title": "Stripes", "extract": "A pattern of parallel bands."},
}


class Places(unittest.TestCase):
    def setUp(self):
        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        self.addCleanup(setattr, search, "_resolve", previous)
        OPENED.clear()

    def test_capital_picks_the_hit_with_a_capital_then_the_most_sitelinks(self):
        for prompt, place, city in CAPITALS:
            with self.subTest(prompt):
                self.assertEqual(capital_place(fact_subject(prompt)), place)
                answer = lookup_web(prompt, opener=opener)["answer"]
                self.assertEqual(
                    answer, f"The capital of {place} is {city}. (Wikidata)"
                )

    def test_a_hit_without_a_capital_falls_through_to_general_search(self):
        for prompt in ("capital of Nowhere", "what is venture capital"):
            with self.subTest(prompt):
                self.assertEqual(lookup_web(prompt, opener=opener).get("answer"), None)

    def test_weather_place_unknown_to_the_geocoder_uses_its_wikidata_coordinate(self):
        found = lookup_web("weather in Brightport", opener=opener)
        self.assertEqual(found["sources"][0]["title"], "Brightport")
        self.assertEqual(OPENED, [("12.5", "-45.25")])
        today = lookup_web("weather in Brightport today", opener=opener)["answer"]
        tomorrow = lookup_web("weather in Brightport tomorrow", opener=opener)["answer"]
        self.assertIn("Today: high 75°F, low 60°F, 0% chance", today)
        self.assertEqual(
            tomorrow,
            "Brightport tomorrow: high 80°F, low 61°F, 40% chance of rain. (Open-Meteo)",
        )
        lookup_web("weather in BP", opener=opener)
        self.assertEqual(OPENED[-1], ("12.5", "-45.25"))

    def test_company_names_resolve_through_yahoo_search(self):
        self.assertEqual(quote_ask("What's the Zorp stock price?"), "Zorp")
        self.assertEqual(quote_ask("what is the capital of France"), None)
        for prompt, symbol in (
            ("Zorp stock price", "ZRPC"),
            ("price of quibcoin", "QBC-USD"),
            ("MSFT stock price", "MSFT"),
        ):
            with self.subTest(prompt):
                answer = lookup_web(prompt, opener=opener)["answer"]
                self.assertTrue(answer.startswith(symbol + " is $10"), answer)

    def test_general_facts_ground_on_the_wikipedia_lead_or_not_at_all(self):
        found = lookup_web("fun fact about quibs", opener=opener)
        self.assertEqual(found["status"], "ok")
        self.assertNotIn("answer", found)
        self.assertEqual(found["sources"][0]["source"], "Wikipedia")
        self.assertLessEqual(len(found["context"]), search.TOPIC_CAP + 40)
        self.assertTrue(found["context"].startswith("- Quib: Quibs are small. They"))
        self.assertTrue(found["context"].endswith(". (Wikipedia)"))
        for prompt in ("tell me about mercury", "what is a zebra"):
            with self.subTest(prompt):
                self.assertIsNone(search._direct(prompt, opener, 3, 1e12))

    def test_fact_topic_separates_facts_from_everything_else(self):
        for prompt, topic in (
            ("fun fact about owls", "owls"),
            ("How does a transistor work?", "transistor work"),
            ("who invented the telephone", "invented telephone"),
        ):
            self.assertEqual(fact_topic(prompt), topic)
        for prompt in (
            "write a poem about owls",
            "what is 12*4",
            "what do you think of my plan",
            "weather in Oakland today",
            "what is the latest news",
            "hello there",
        ):
            self.assertEqual(fact_topic(prompt), "", prompt)

    def test_follow_ups_swap_the_slot_of_the_previous_question(self):
        for prompt, before, rewritten in (
            (
                "and Zorland?",
                "What is the capital of Vell?",
                "What is the capital of Zorland",
            ),
            (
                "what about Brightport",
                "weather in Vell today",
                "weather in Brightport today",
            ),
            (
                "what about tomorrow",
                "weather in Vell today",
                "weather in Vell tomorrow",
            ),
            ("and Zorp?", "Quibcoin stock price", "Zorp stock price"),
            (
                "how about Zorland",
                "who is the mayor of Vell",
                "who is the mayor of Zorland",
            ),
            ("and then some", "fun fact about owls", ""),
            ("Zorland", "What is the capital of Vell?", ""),
        ):
            with self.subTest(prompt):
                self.assertEqual(follow_query(prompt, before), rewritten)

    def test_miss_text_names_no_source(self):
        def down(request, timeout=None):
            raise OSError("offline")

        miss = lookup_web("What is capital of ZL", opener=down)
        self.assertEqual(miss["answer"], LOOKUP_MISS)
        self.assertEqual(LOOKUP_MISS, "I couldn't look that up right now.")


if __name__ == "__main__":
    unittest.main()
