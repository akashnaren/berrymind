"""Providers sit behind one interface. Retrieval runs those that can answer
beside the web search and falls back to the web when they fail or are slow."""

from __future__ import annotations

import json
import os
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

from pair.search import lookup, providers, retrieve
from pair.search.answer import pick_symbol
from pair.search.providers import Provider
from pair.search.retrieve import lookup_web
from tests.search.test_search import _LITE, _NEWS, _Resp

_JSON = {"Content-Type": "application/json"}
_RSS = {"Content-Type": "application/rss+xml"}
_YAHOO = {
    "Zorp": [
        {
            "symbol": "ZRPC",
            "quoteType": "EQUITY",
            "shortname": "Zorp Corp.",
            "score": 5e4,
        }
    ]
}
_PAGE = {
    "title": "Quib",
    "extract": "Quibs are small. They hum a lot.",
    "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/Quib"}},
}


def opener(request, timeout=None):
    url = urlparse(request.full_url)
    query = parse_qs(url.query)
    if "geocoding-api" in url.netloc:
        found = {
            "latitude": 1,
            "longitude": 2,
            "name": "Oakland",
            "population": 4e5,
            "timezone": "America/Los_Angeles",
        }
        body = {"results": [{**found, "feature_code": "PPLA2", "country_code": "US"}]}
    elif "api.open-meteo.com" in url.netloc:
        body = {
            "current": {"temperature_2m": 70, "weather_code": 0},
            "daily": {
                "temperature_2m_max": [75],
                "temperature_2m_min": [60],
                "precipitation_probability_max": [0],
            },
        }
    elif url.path.endswith("/finance/search"):
        body = {"quotes": _YAHOO.get(query["q"][0], [])}
    elif "/v8/finance/chart/" in url.path:
        meta = {
            "symbol": url.path.rsplit("/", 1)[1],
            "regularMarketPrice": 10.0,
            "chartPreviousClose": 9.0,
            "regularMarketTime": 1796072401,
            "exchangeTimezoneName": "UTC",
        }
        body = {"chart": {"result": [{"meta": meta}]}}
    elif url.path.endswith("/v1/currencies"):
        body = {"USD": "United States Dollar", "EUR": "Euro", "JPY": "Japanese Yen"}
    elif url.path.endswith("/v1/latest"):
        body = {"date": "2026-01-02", "rates": {query["symbols"][0]: 2.0}}
    elif "nominatim" in url.netloc:
        hit = {"lat": "35.5", "lon": "-120.25", "display_name": "Quibland, Earth"}
        body = [hit]
    elif url.path.endswith("/rest.php/v1/search/page"):
        body = {"pages": [{"key": "Quib", "title": "Quib"}]}
    elif "/api/rest_v1/page/summary/" in url.path:
        body = _PAGE
    elif "news.google.com" in url.netloc:
        return _Resp(_NEWS, headers=_RSS)
    elif "lite.duckduckgo.com" in url.netloc:
        return _Resp(_LITE)
    else:
        raise OSError(request.full_url)
    return _Resp(json.dumps(body), headers=_JSON)


def _stub(name, confidence=0.9, found=None, final=False, timeout=1.0, delay=0.0):
    calls = []

    def fetch(query, op, deadline):
        calls.append(query)
        time.sleep(delay)
        if isinstance(found, Exception):
            raise found
        return found

    provider = Provider(name, lambda q: confidence, fetch, timeout, final=final)
    return provider, calls


def _answer(text):
    return {"status": "ok", "sources": [], "context": text, "answer": text}


def _web(rows):
    return mock.patch.object(retrieve, "web_results", return_value=rows)


_ROW = {"title": "Page", "url": "https://a.example/p", "snippet": "from the web"}


class Fetchers(unittest.TestCase):
    def setUp(self):
        previous = lookup._resolve
        lookup._resolve = lambda host: ["8.8.8.8"]
        self.addCleanup(setattr, lookup, "_resolve", previous)

    def test_each_provider_answers_from_its_own_source(self):
        providers._CURRENCIES.update(at=-1e9, names={})
        providers._NOMINATIM["at"] = 0.0
        for prompt, start in (
            ("weather in Oakland", "Oakland"),
            ("Zorp stock price", "ZRPC is $10"),
            ("raspberry pi news", "- "),
            ("convert 100 usd to eur", "100 USD = 2.00 EUR"),
            ("5 miles to km", "5 mi = 8.04672 km"),
            ("what time is it in Oakland", "It is"),
            ("where is Quibland", "Quibland: 35.5000°N, 120.2500°W"),
        ):
            with self.subTest(prompt):
                found = lookup_web(prompt, opener=opener)
                said = found.get("answer") or found["context"]
                self.assertIn(start, said)

    def test_a_wikipedia_lead_is_a_source_beside_the_web_results(self):
        found = lookup_web("tell me about the Quib", opener=opener)
        self.assertNotIn("answer", found)
        self.assertEqual(
            found["sources"][0]["url"], "https://en.wikipedia.org/wiki/Quib"
        )
        self.assertIn("Quibs are small.", found["context"])
        self.assertGreater(len(found["sources"]), 1)

    def test_a_bare_number_names_no_entity(self):
        for text, want in (
            ("list 5 classic films", ""),
            ("who is Tom Hanks", "Tom Hanks"),
            ("what is Windows 11", "Windows 11"),
        ):
            with self.subTest(text):
                self.assertEqual(providers._entity(text), want)

    def test_a_ticker_that_spells_a_common_word_is_not_a_match(self):
        def hit(symbol, kind, name, score):
            return {
                "symbol": symbol,
                "quoteType": kind,
                "shortname": name,
                "score": score,
            }

        milk = {"quotes": [hit("MILK", "ETF", "Pacer US Cash Cows Bond ETF", 1e7)]}
        coin = {"quotes": [hit("ETH-USD", "CRYPTOCURRENCY", "Ethereum USD", 78315)]}
        for payload, ask, symbol in (
            (milk, "milk", ""),
            (milk, "MILK", "MILK"),
            (coin, "ethereum", "ETH-USD"),
        ):
            with self.subTest(ask):
                self.assertEqual(pick_symbol(payload, ask), symbol)


class Registry(unittest.TestCase):
    def use(self, *items):
        patch = mock.patch.object(providers, "REGISTRY", tuple(items))
        patch.start()
        self.addCleanup(patch.stop)

    def test_providers_are_picked_by_confidence_pinned_or_disabled(self):
        sure, _ = _stub("sure", 0.9)
        weak, _ = _stub("weak", 0.2)
        self.use(sure, weak)
        names = lambda *a: [p.name for p in providers.select("q", *a)]  # noqa: E731
        self.assertEqual(names(), ["sure"])
        self.assertEqual(names(["weak"]), ["weak"])
        self.assertEqual(names(["nope", 7, None]), ["sure"])
        self.assertEqual(names(["nope", "weak"]), ["weak"])
        with mock.patch.dict(os.environ, {"PI_PAIR_SOURCES_OFF": "sure"}):
            self.assertEqual(names(), [])
            self.assertEqual(names(["sure"]), [])

    def test_a_final_answer_wins_and_the_web_is_not_waited_on(self):
        live, _ = _stub("live", found=_answer("49F"), final=True)
        self.use(live)
        with _web([_ROW]):
            self.assertEqual(lookup_web("q", opener=object())["answer"], "49F")

    def test_a_failing_provider_falls_back_to_the_web(self):
        for found in (None, OSError("down"), {"status": "failed", "sources": []}):
            bad, calls = _stub("bad", found=found, final=True)
            self.use(bad)
            with self.subTest(repr(found)), _web([_ROW]):
                result = lookup_web("q", opener=object(), deep=False)
                self.assertEqual(result["sources"][0]["url"], _ROW["url"])
                self.assertEqual(len(calls), 1)

    def test_a_slow_provider_is_cut_off_at_its_timeout(self):
        slow, _ = _stub("slow", found=_answer("late"), final=True, timeout=0.1, delay=1)
        self.use(slow)
        started = time.monotonic()
        with _web([_ROW]):
            result = lookup_web("q", opener=object(), deep=False)
        self.assertLess(time.monotonic() - started, 0.8)
        self.assertNotIn("answer", result)

    def test_a_provider_that_is_not_confident_is_not_called(self):
        weak, calls = _stub("weak", 0.1, found=_answer("x"), final=True)
        self.use(weak)
        with _web([_ROW]):
            self.assertNotIn("answer", lookup_web("q", opener=object(), deep=False))
            self.assertEqual(calls, [])
            pinned = lookup_web("q2", opener=object(), sources=["weak"])
            self.assertEqual(pinned["answer"], "x")

    def test_a_provider_page_joins_the_results_and_no_answer_is_made_for_it(self):
        page = {
            "status": "ok",
            "sources": [{"title": "Lead", "url": "https://w.example/l"}],
            "context": "A lead.",
        }
        lead, _ = _stub("lead", found=page)
        self.use(lead)
        with _web([_ROW]):
            result = lookup_web("q", opener=object(), deep=False)
        self.assertNotIn("answer", result)
        self.assertEqual(
            [s["url"] for s in result["sources"]], ["https://w.example/l", _ROW["url"]]
        )

    def test_a_pinned_lookup_does_not_share_a_cache_row(self):
        one, _ = _stub("one", 0.0, found=_answer("pinned"), final=True)
        self.use(one)
        with _web([_ROW]):
            self.assertNotIn("answer", lookup_web("cache row test"))
            self.assertEqual(
                lookup_web("cache row test", sources=["one"])["answer"], "pinned"
            )


if __name__ == "__main__":
    unittest.main()
