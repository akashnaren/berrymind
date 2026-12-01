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
from pair.search.answer import LOOKUP_MISS, pick_symbol
from pair.search.lookup import lookup_web
from pair.search.plan import understand
from tests.search.test_answer import _Resp


def _claim(kind="wikibase-entityid", **value):
    return [{"mainsnak": {"datavalue": {"type": kind, "value": value}}}]


def _dated(amount, when):
    quantity = {"amount": amount, "unit": "1"}
    return {
        "rank": "normal",
        "mainsnak": {"datavalue": {"type": "quantity", "value": quantity}},
        "qualifiers": {"P585": [{"datavalue": {"value": {"time": when}}}]},
    }


# Wikidata: search hits per query, then the property each entity carries.
HITS = {
    "ZL": ["Q1", "Q2", "Q3"],
    "Zorland": ["Q3"],
    "Nowhere": ["Q1"],
    "Vell": ["Q5", "Q6"],
    "Brightport": ["Q8"],
    "BP": ["Q9", "Q8"],
    "LA": ["Q10", "Q11"],
    "Mount Quib": ["Q41", "Q40"],
    "Zorpco": ["Q42"],
    "Vell war": ["Q43"],
    "Quibland": ["Q44"],
    "Sweden": ["Q34", "Q35"],
}
# Property search: id and label, in Wikidata's order.
PROP_HITS = {
    "height": [("P2048", "height"), ("P2044", "elevation above sea level")],
    "depth": [("P4511", "vertical depth")],
    "elevation": [("P2044", "elevation above sea level")],
    "population": [("P1539", "female population"), ("P1082", "population")],
    "found": [("P571", "inception"), ("P112", "founded by")],
    "end time": [("P582", "end time")],
    "president": [("P6", "head of government")],
    "currency": [("P38", "currency")],
}
# Geocoder candidates by name: a village called La, then what "LA" is an alias of.
PLACES = {
    "LA": [
        {"name": "La", "feature_code": "PPL", "country_code": "KH", "population": 0}
    ],
    "Lostburg": [
        {
            "name": "Lostburg",
            "latitude": 33.0,
            "longitude": -118.0,
            "feature_code": "PPLA2",
            "country_code": "US",
            "population": 3000000,
        },
        {
            "name": "Lostburg",
            "feature_code": "PPL",
            "country_code": "FR",
            "population": 900,
        },
    ],
    "Laoland": [
        {
            "name": "Laoland",
            "feature_code": "PCLI",
            "country_code": "LA",
            "population": 7000000,
        }
    ],
}
LABELS = {
    "Q8": "Brightport",
    "Q1": "Zorish",
    "Q2": "Zorland",
    "Q3": "Zorland Union",
    "Q9": "Bpex",
    "Q10": "Lostburg",
    "Q11": "Laoland",
    "Q40": "Mount Quib",
    "Q41": "Quib Mountains",
    "Q42": "Zorpco",
    "Q43": "Vell war",
    "Q44": "Quibland",
    "Q34": "Sweden",
    "Q35": "Swedish Crown",
}
PROPS = {
    ("Q2", "P36"): _claim(id="Q20"),
    ("Q3", "P36"): _claim(id="Q30"),
    ("Q5", "P36"): _claim(id="Q50"),
    ("Q6", "P36"): _claim(id="Q60"),
    ("Q8", "P625"): _claim(latitude=12.5, longitude=-45.25),
    ("Q10", "P625"): _claim(latitude=33.0, longitude=-118.0),
    ("Q40", "P2044"): _claim(
        "quantity", amount="+4200", unit="http://www.wikidata.org/entity/Q11573"
    ),
    ("Q42", "P112"): _claim(id="Q60") + _claim(id="Q50"),
    ("Q43", "P582"): _claim("time", time="+1945-09-02T00:00:00Z", precision=11),
    ("Q34", "P38"): _claim(id="Q36"),
    ("Q35", "P38"): _claim(id="Q37"),
    ("Q44", "P1539"): _claim("quantity", amount="+1", unit="1"),
    ("Q44", "P1082"): [
        _dated("+500", "+2001-00-00T00:00:00Z"),
        _dated("+900", "+2020-00-00T00:00:00Z"),
        _dated("+700", "+2010-00-00T00:00:00Z"),
    ],
}
SITELINKS = {
    "Q2": 12,
    "Q3": 240,
    "Q5": 40,
    "Q6": 40,
    "Q40": 5,
    "Q41": 90,
    "Q34": 50,
    "Q35": 500,
}
CITIES = {
    "Q20": "Smallton",
    "Q30": "Bigburg",
    "Q50": "Fiveville",
    "Q60": "Sixville",
    "Q11573": "metre",
    "P2044": "elevation above sea level",
    "P112": "founded by",
    "P582": "end time",
    "P1082": "population",
    "Q40": "Mount Quib",
    "Q42": "Zorpco",
    "Q43": "Vell war",
    "Q44": "Quibland",
    "Q34": "Sweden",
    "P38": "currency",
    "Q36": "Swedish krona",
    "Q37": "Crown",
}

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
        if query["type"][0] == "property":
            found = PROP_HITS.get(query["search"][0], [])
            return {"search": [{"id": i, "label": label} for i, label in found]}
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


def geocode(query: dict):
    return {
        "results": [
            {"latitude": 1, "longitude": 2, **r}
            for r in PLACES.get(query["name"][0], [])
        ]
    }


# Yahoo search: hits in score order. Only a tradable hit named like the ask counts.
YAHOO = {
    "Zorp": [
        {"symbol": "ZRP=F", "quoteType": "FUTURE", "shortname": "Zorp futures"},
        {
            "symbol": "OTHR",
            "quoteType": "EQUITY",
            "shortname": "Other Corp",
            "score": 50000,
        },
        {
            "symbol": "ZRPC",
            "quoteType": "EQUITY",
            "shortname": "Zorp Corp.",
            "score": 50000,
        },
    ],
    "quibcoin": [
        {
            "symbol": "QBC-USD",
            "quoteType": "CRYPTOCURRENCY",
            "shortname": "Quibcoin",
            "score": 50000,
        }
    ],
}


def opener(request, timeout=None):
    url = urlparse(request.full_url)
    query = parse_qs(url.query)
    if "wikidata.org" in url.netloc:
        body = wikidata(query)
    elif "geocoding-api" in url.netloc:
        body = geocode(query)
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
        body = {
            "pages": WIKI_SEARCH.get(query["q"][0].lower())
            or [{"key": title, "title": title}]
        }
    elif url.netloc == "en.wikipedia.org" and url.path.endswith("/w/api.php"):
        title = query["titles"][0]
        body = {"query": {"pages": {"1": {"title": title, **INTROS[title]}}}}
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


# Wikipedia search hits in the order search returns them: the near-miss first.
WIKI_SEARCH = {
    "owls": [
        {"key": "OWLS", "title": "OWLS", "description": "Aviation mnemonic"},
        {"key": "Barn_owl", "title": "Barn owl", "description": "Index of animals"},
        {"key": "Owl", "title": "Owl", "description": "Birds of prey"},
    ],
    "distance of Vell": [
        {"key": "Far_side_of_Vell", "title": "Far side of Vell"},
        {"key": "Vell", "title": "Vell"},
        {"key": "Vell_(disambiguation)", "title": "Vell (disambiguation)"},
    ],
    "speed of light": [
        {"key": "Faster-than-light", "title": "Faster-than-light"},
        {"key": "Speed_of_light", "title": "Speed of light"},
    ],
}
INTROS = {
    "Vell": {
        "extract": "Vell is a moon. It orbits at an average distance of 384,400 km from its world."
    },
    "Speed_of_light": {
        "extract": "The speed of light is a constant. The speed of light in vacuum is exactly 299792458 m/s."
    },
}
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
    "Owl": {"title": "Owl", "extract": "Owls are birds of prey. They hunt at night."},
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
                self.assertEqual(understand(prompt).entity, place)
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

    def test_a_small_geocoder_hit_defers_to_what_wikidata_says_the_alias_names(self):
        found = lookup_web("weather in LA", opener=opener)
        self.assertEqual(found["sources"][0]["title"], "Lostburg")
        self.assertEqual(OPENED[-1], ("33.0", "-118.0"))

    def test_attributes_come_from_the_entity_claims_by_label_search(self):
        for prompt, answer in (
            (
                "how tall is Mount Quib",
                "Mount Quib - elevation above sea level: 4,200 metre. (Wikidata)",
            ),
            (
                "height of Mount Quib",
                "Mount Quib - elevation above sea level: 4,200 metre. (Wikidata)",
            ),
            (
                "depth of Mount Quib",
                "Mount Quib - elevation above sea level: 4,200 metre. (Wikidata)",
            ),
            (
                "elevation of Mount Quib",
                "Mount Quib - elevation above sea level: 4,200 metre. (Wikidata)",
            ),
            (
                "who founded Zorpco",
                "Zorpco - founded by: Sixville, Fiveville. (Wikidata)",
            ),
            (
                "when did the Vell war end",
                "Vell war - end time: 2 September 1945. (Wikidata)",
            ),
            ("population of Quibland", "Quibland - population: 900. (Wikidata)"),
        ):
            with self.subTest(prompt):
                self.assertEqual(lookup_web(prompt, opener=opener)["answer"], answer)

    def test_a_property_that_only_an_alias_names_is_not_used_for_who_or_when(self):
        plan = understand("who is the president of Vell")
        self.assertIsNone(search._attribute(plan, opener, 1e12))

    def test_a_topic_page_is_the_plain_entity_not_an_acronym_or_index_page(self):
        found = lookup_web("fun fact about Owls", opener=opener)
        self.assertEqual(found["sources"][0]["title"], "Owl")
        self.assertTrue(found["answer"].startswith("Owls are birds of prey."))

    def test_an_attribute_follows_the_subject_entity_then_the_property(self):
        for prompt, answer in (
            ("currency of Sweden", "Sweden - currency: Swedish krona. (Wikidata)"),
            (
                "what currency does Sweden use",
                "Sweden - currency: Swedish krona. (Wikidata)",
            ),
        ):
            with self.subTest(prompt):
                self.assertEqual(lookup_web(prompt, opener=opener)["answer"], answer)

    def test_a_measure_wikidata_lacks_comes_from_the_page_that_is_the_subject(self):
        for prompt, sentence in (
            (
                "distance to the Vell",
                "It orbits at an average distance of 384,400 km from its world. (Wikipedia)",
            ),
            (
                "how fast is light",
                "The speed of light in vacuum is exactly 299792458 m/s. (Wikipedia)",
            ),
        ):
            with self.subTest(prompt):
                found = lookup_web(prompt, opener=opener)
                self.assertEqual(found["answer"], sentence)
                self.assertEqual(found["sources"][0]["source"], "Wikipedia")

    def test_company_names_resolve_through_yahoo_search(self):
        plan = understand("What's the Zorp stock price?")
        self.assertEqual((plan.kind, plan.entity), ("quote", "Zorp"))
        self.assertNotEqual(understand("what is the capital of France").kind, "quote")
        for prompt, symbol in (
            ("Zorp stock price", "ZRPC"),
            ("price of quibcoin", "QBC-USD"),
            ("MSFT stock price", "MSFT"),
        ):
            with self.subTest(prompt):
                answer = lookup_web(prompt, opener=opener)["answer"]
                self.assertTrue(answer.startswith(symbol + " is $10"), answer)

    def test_a_ticker_that_spells_a_common_word_is_not_a_match(self):
        def hit(symbol, kind, name, score):
            return {
                "symbol": symbol,
                "quoteType": kind,
                "shortname": name,
                "score": score,
            }

        milk = {
            "quotes": [
                hit("MILK", "ETF", "Pacer US Cash Cows Bond ETF", 1e7),
                hit("DC=F", "FUTURE", "Class III Milk Futures", 30022),
                hit("ULTJ.JK", "EQUITY", "Ultrajaya Milk Industry & Trading", 20160),
            ]
        }
        coin = {
            "quotes": [
                hit("ETH-USD", "CRYPTOCURRENCY", "Ethereum USD", 78315),
                hit("ETHA", "ETF", "iShares Ethereum Trust ETF", 22742),
            ]
        }
        index = {"quotes": [hit("^GSPC", "INDEX", "S&P 500", 295558)]}
        faint = {"quotes": [hit("ZZ", "EQUITY", "Zed Corp", 100)]}
        for payload, ask, symbol in (
            (milk, "milk", ""),
            (milk, "MILK", "MILK"),
            (coin, "ethereum", "ETH-USD"),
            (index, "S&P 500", "^GSPC"),
            (faint, "Zed", ""),
        ):
            with self.subTest(ask):
                self.assertEqual(pick_symbol(payload, ask), symbol)
        self.assertEqual(understand("how much is ethereum").kind, "quote")
        self.assertEqual(understand("how much is 5+5").kind, "direct")

    def test_general_facts_ground_on_the_wikipedia_lead_or_not_at_all(self):
        said = lookup_web("fun fact about Quibs", opener=opener)
        self.assertTrue(said["answer"].startswith("Quibs are small. They hum"))
        self.assertLessEqual(len(said["answer"]), 330 + 14)
        found = lookup_web("explain Quibs", opener=opener)
        self.assertEqual(found["status"], "ok")
        self.assertNotIn("answer", found)
        self.assertEqual(found["sources"][0]["source"], "Wikipedia")
        self.assertLessEqual(len(found["context"]), search.TOPIC_CAP + 40)
        self.assertTrue(found["context"].startswith("- Quib: Quibs are small. They"))
        self.assertTrue(found["context"].endswith(". (Wikipedia)"))
        for prompt in ("tell me about mercury", "what is a zebra"):
            with self.subTest(prompt):
                self.assertIsNone(search._direct(understand(prompt), opener, 3, 1e12))

    def test_understand_separates_topics_from_everything_else(self):
        for prompt, kind in (
            ("fun fact about Owls", "topic"),
            ("fun fact about owls", "web"),
            ("How does a transistor work?", "web"),
            ("what are the top 5 movies", "web"),
            ("best movies of 2025", "web"),
            ("who invented the telephone", "fact"),
            ("write a poem about owls", "web"),
            ("what is 12*4", "direct"),
            ("what do you think of my plan", "web"),
            ("weather in Oakland today", "weather"),
            ("what is the latest news", "news"),
            ("hello there", "web"),
        ):
            self.assertEqual(understand(prompt).kind, kind, prompt)

    def test_follow_ups_swap_the_slot_of_the_previous_question(self):
        for prompt, before, rewritten in (
            ("and Zorland?", "What is the capital of Vell?", "capital|Zorland"),
            ("what about Brightport", "weather in Vell today", "weather|Brightport"),
            ("what about tomorrow", "weather in Vell today", "weather|Vell|1"),
            ("and Zorp?", "Quibcoin stock price", "quote|Zorp"),
            ("and then some", "fun fact about owls", "web|"),
            ("Zorland", "What is the capital of Vell?", "web|"),
        ):
            with self.subTest(prompt):
                plan = understand(prompt, before)
                got = f"{plan.kind}|{plan.entity}" + (
                    f"|{plan.day}" if plan.day else ""
                )
                if rewritten.startswith("web|"):
                    self.assertEqual(plan.query, prompt)
                else:
                    self.assertEqual(got, rewritten)

    def test_a_reference_resolves_against_the_last_list_or_points_at_nothing(self):
        said = "Here:\n1. **Alien** (1979) - a film\n2. Brazil - another\n3. Dune"
        for line, answer, rewritten in (
            ("who directed the first one", said, "who directed Alien"),
            ("who directed the last one", said, "who directed Dune"),
            ("who directed the fifth one", said, ""),
            ("who directed that one", said, ""),
            ("who directed that one", "- Alien", "who directed Alien"),
            ("who directed the first one", "Nothing listed.", ""),
            (
                "who directed the first one",
                "It names *Alien*, *Brazil*.",
                "who directed Alien",
            ),
        ):
            with self.subTest(line, answer=answer):
                plan = understand(line, "", answer)
                self.assertEqual(plan.query, rewritten or line)
                self.assertEqual(plan.closed, not rewritten)

    def test_miss_text_names_no_source(self):
        def down(request, timeout=None):
            raise OSError("offline")

        miss = lookup_web("What is capital of ZL", opener=down)
        self.assertEqual(miss["answer"], LOOKUP_MISS)
        self.assertEqual(LOOKUP_MISS, "I couldn't look that up right now.")


if __name__ == "__main__":
    unittest.main()
