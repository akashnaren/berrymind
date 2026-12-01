"""Weather, quotes, news lines, and the grounding guard. No network."""

from __future__ import annotations

import json
import unittest

from pair.mesh.offload import search_timeouts
from pair.routes.search import SEARCH_BUDGET_S
from pair.search import lookup as search
from pair.search.answer import (
    DIRECT_BUDGET_S,
    DIRECT_READ_S,
    FORECAST_MISS,
    IDENTITY,
    LOOKUP_MISS,
    MEMORY_NOTE,
    NO_FACT,
    STRUCTURED_BUDGET,
    capital_qid,
    direct_miss,
    extract_fact,
    from_memory,
    ground_reply,
    identity_line,
    keep_direct_miss,
    news_answer,
    news_token_cap,
    noted_items,
    pack_results,
    pick_place,
    quote_miss,
    render_capital,
    render_quote,
    render_weather,
    settle_search,
)
from pair.search.lookup import lookup_web
from pair.search.plan import understand

_GEO = {
    "results": [
        {
            "name": "Fremont",
            "population": 26000,
            "admin1": "Nebraska",
            "country_code": "US",
            "latitude": 41.43,
            "longitude": -96.5,
        },
        {
            "name": "Fremont",
            "population": 230000,
            "admin1": "California",
            "country_code": "US",
            "latitude": 37.55,
            "longitude": -121.99,
        },
    ]
}
_FORECAST = {
    "current": {"temperature_2m": 62.4, "weather_code": 2},
    "daily": {
        "time": ["2026-11-30"],
        "temperature_2m_max": [68.2],
        "temperature_2m_min": [51.4],
        "precipitation_probability_max": [10],
    },
}
_YAHOO = {
    "chart": {
        "result": [
            {
                "meta": {
                    "symbol": "NVDA",
                    "shortName": "NVIDIA Corporation",
                    "regularMarketPrice": 152.55,
                    "chartPreviousClose": 150.49,
                    "regularMarketChangePercent": 1.369,
                    "regularMarketTime": 1796072401,
                    "exchangeTimezoneName": "America/New_York",
                    "priceHint": 2,
                }
            }
        ]
    }
}
_BTC = {
    "chart": {
        "result": [
            {
                "meta": {
                    "symbol": "BTC-USD",
                    "shortName": "Bitcoin USD",
                    "regularMarketPrice": 90432.1,
                    "chartPreviousClose": 89000,
                    "regularMarketChangePercent": 1.61,
                    "regularMarketTime": 1796072401,
                    "exchangeTimezoneName": "UTC",
                    "priceHint": 2,
                }
            }
        ]
    }
}
_NEWS = """<?xml version="1.0"?>
<rss><channel>
<item>
<title>Pi 5 board ships - The Verge</title>
<link>https://news.google.com/rss/articles/pi-1</link>
<source url="https://www.theverge.com/pi-5">The Verge</source>
<pubDate>Mon, 30 Nov 2026 15:04:00 GMT</pubDate>
<description>The board is in stores.</description>
</item>
<item>
<title>Pi 5 board ships - The Verge</title>
<link>https://news.google.com/rss/articles/pi-2</link>
<source url="https://www.theverge.com/pi-5-b">The Verge</source>
<pubDate>Mon, 30 Nov 2026 15:10:00 GMT</pubDate>
<description>Same story, second copy.</description>
</item>
<item>
<title>Cluster notes - Raspberry Pi</title>
<link>https://news.google.com/rss/articles/pi-3</link>
<source url="https://www.raspberrypi.com/news/cluster">Raspberry Pi</source>
<pubDate>Sun, 29 Nov 2026 12:00:00 GMT</pubDate>
<description>A small cluster writeup.</description>
</item>
</channel></rss>
"""
_WEATHER = (
    "Fremont, California: 62°F and partly cloudy. "
    "Today: high 68°F, low 51°F, 10% chance of rain. (Open-Meteo)"
)
_AU_SEARCH = {
    "search": [
        {
            "id": "Q3235",
            "label": "Australian Capital Territory",
            "description": "territory of Australia",
        },
        {
            "id": "Q408",
            "label": "Australia",
            "description": "country in Oceania",
        },
    ]
}
_AU_CLAIMS = {
    "claims": {"P36": [{"mainsnak": {"datavalue": {"value": {"id": "Q3114"}}}}]}
}
_AU_LABEL = {"entities": {"Q3114": {"labels": {"en": {"value": "Canberra"}}}}}
_NVDA = (
    "NVDA is $152.55, up $2.06 (1.37%), as of Nov 30, 2026 4:00 PM EST. (Yahoo Finance)"
)
_BTC_LINE = (
    "BTC-USD is $90,432.10, up $1,432.10 (1.61%), as of Nov 30, 2026 9:00 PM UTC. "
    "(Yahoo Finance)"
)


class _Resp:
    def __init__(self, body, status=200):
        self._body = body.encode() if isinstance(body, str) else body
        self.status = status
        self.headers = {"Content-Type": "application/json"}

    def read(self, n=-1):
        if n is None or n < 0:
            data, self._body = self._body, b""
        else:
            data, self._body = self._body[:n], self._body[n:]
        return data

    def close(self):
        return None


def _fixture_opener(request, timeout=None):
    url = request.full_url
    if "geocoding-api.open-meteo.com" in url:
        return _Resp(json.dumps(_GEO))
    if "api.open-meteo.com" in url:
        return _Resp(json.dumps(_FORECAST))
    if "finance/search" in url:
        found = "BTC-USD" if "q=bitcoin" in url else "NVDA"
        name = "Bitcoin USD" if found == "BTC-USD" else "NVIDIA Corporation"
        kind = "CRYPTOCURRENCY" if found == "BTC-USD" else "EQUITY"
        return _Resp(
            json.dumps(
                {
                    "quotes": [
                        {"symbol": "X=F", "quoteType": "FUTURE", "shortname": name},
                        {
                            "symbol": found,
                            "quoteType": kind,
                            "shortname": name,
                            "score": 50000,
                        },
                    ]
                }
            )
        )
    if "finance.yahoo.com/v8/finance/chart/NVDA" in url:
        return _Resp(json.dumps(_YAHOO))
    if "finance.yahoo.com/v8/finance/chart/BTC-USD" in url:
        return _Resp(json.dumps(_BTC))
    if "news.google.com" in url:
        return _Resp(_NEWS)
    if "wikidata.org" in url:
        if "wbsearchentities" in url:
            return _Resp(json.dumps(_AU_SEARCH))
        if "wbgetclaims" in url and "Q408" in url:
            return _Resp(json.dumps(_AU_CLAIMS))
        if "ids=Q3114" in url:
            return _Resp(json.dumps(_AU_LABEL))
        return _Resp("no", status=404)
    if "wikipedia.org/w/rest.php" in url:
        return _Resp(
            json.dumps({"pages": [{"key": "Australia", "title": "Australia"}]})
        )
    if "wikipedia.org/api/rest_v1/page/summary/" in url:
        return _Resp(
            json.dumps(
                {
                    "title": "Australia",
                    "extract": (
                        "Australia, officially the Commonwealth of Australia, "
                        "is a country in Oceania. Sydney is its largest city. "
                        "Its capital is Canberra."
                    ),
                    "content_urls": {
                        "desktop": {"page": "https://en.wikipedia.org/wiki/Australia"}
                    },
                }
            )
        )
    if "stooq.com" in url:
        return _Resp("no", status=404)
    raise AssertionError(url)


class DirectAnswers(unittest.TestCase):
    def test_weather_price_news_and_grounding(self):
        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        opener = _fixture_opener

        place = pick_place(_GEO["results"], "Fremont")
        news = pack_results(
            [
                {
                    "title": "Pi 5 board ships",
                    "url": "https://www.theverge.com/pi-5",
                    "source": "The Verge",
                    "date": "Nov 30, 2026 15:04 UTC",
                    "snippet": "The board is in stores.",
                },
                {
                    "title": "Pi 5 board ships",
                    "url": "https://www.theverge.com/pi-5-b",
                    "source": "The Verge",
                    "date": "Nov 30",
                    "snippet": "Same story, second copy.",
                },
                {
                    "title": "Cluster notes",
                    "url": "https://www.raspberrypi.com/news/cluster",
                    "source": "Raspberry Pi",
                    "date": "Nov 29",
                    "snippet": "A small cluster writeup.",
                },
            ],
            3,
        )
        note = {
            "status": "ok",
            "context": news["context"],
            "prompt_note": news["context"],
            "sources": news["sources"],
        }
        invented = (
            "NVDA closed at $50.25, then $48.60 and $52.10.\n"
            "Note: The dates and prices are from the provided sources."
        )
        cases = (
            ("Fremont weather", _WEATHER),
            ("latest Nvidia stock price", _NVDA),
            ("bitcoin price", _BTC_LINE),
            (
                "raspberry pi news",
                "- Pi 5 board ships (The Verge, Nov 30): The board is in stores.\n"
                "- Cluster notes (Raspberry Pi, Nov 29): A small cluster writeup.",
            ),
            (
                "quote miss",
                "I couldn't get a live quote right now.\n"
                "- Pi 5 board ships (The Verge, Nov 30)\n"
                "- Cluster notes (Raspberry Pi, Nov 29)",
            ),
            (
                "grounding",
                "- Pi 5 board ships (The Verge, Nov 30)\n"
                "- Cluster notes (Raspberry Pi, Nov 29)",
            ),
            ("who are you?", IDENTITY),
        )
        try:
            for prompt, expected in cases:
                with self.subTest(prompt):
                    if prompt == "Fremont weather":
                        self.assertEqual(render_weather(place, _FORECAST), expected)
                        found = lookup_web(prompt, opener=opener)
                        self.assertEqual(found["answer"], expected)
                        self.assertEqual(found["sources"][0]["source"], "Open-Meteo")
                    elif prompt == "latest Nvidia stock price":
                        self.assertEqual(
                            render_quote(_YAHOO["chart"]["result"][0]["meta"]),
                            expected,
                        )
                        self.assertEqual(
                            lookup_web(prompt, opener=opener)["answer"], expected
                        )
                    elif prompt == "bitcoin price":
                        self.assertEqual(
                            lookup_web(prompt, opener=opener)["answer"], expected
                        )
                    elif prompt == "raspberry pi news":
                        self.assertEqual(
                            "\n".join(news["context"].splitlines()[1:]), expected
                        )
                        self.assertNotIn("news.google.com", news["context"])
                        self.assertEqual(len(news["sources"]), 2)
                        found = lookup_web(prompt, opener=opener)
                        self.assertEqual(
                            found["answer"],
                            "- Pi 5 board ships (The Verge, Nov 30)\n"
                            "- Cluster notes (Raspberry Pi, Nov 29)",
                        )
                        self.assertEqual(found["answer"], news_answer(found["sources"]))
                        self.assertNotIn("news.google.com", found["answer"])
                        self.assertNotIn("(Source, date)", found["answer"])
                        self.assertNotIn("news.google.com", found["context"])
                        self.assertEqual(
                            found["sources"][0]["url"].split("/")[2], "www.theverge.com"
                        )
                        titles = [item["title"] for item in found["sources"]]
                        self.assertEqual(titles.count("Pi 5 board ships"), 1)
                    elif prompt == "quote miss":
                        self.assertEqual(quote_miss(news["sources"]), expected)
                    elif prompt == "grounding":
                        self.assertEqual(ground_reply(invented, note), expected)
                        kept = ground_reply(
                            "- Pi 5 board ships (The Verge, Nov 30)", note
                        )
                        self.assertEqual(kept, "- Pi 5 board ships (The Verge, Nov 30)")
                    elif prompt == "who are you?":
                        self.assertEqual(identity_line(prompt), expected)
                        self.assertEqual(identity_line("who are you"), expected)
                        self.assertEqual(identity_line("Hi!"), "")
                        self.assertFalse(understand(prompt).structured)
                    else:
                        raise AssertionError(prompt)
            self.assertEqual(
                news_token_cap("raspberry pi news", {"status": "ok"}, 256), 120
            )
            self.assertEqual(
                news_token_cap("What is the latest news?", {"status": "failed"}, 256),
                256,
            )
            self.assertEqual(
                keep_direct_miss("Fremont weather", None)["answer"], FORECAST_MISS
            )
            self.assertEqual(
                direct_miss("latest Nvidia stock price").startswith("I couldn't"), True
            )
            self.assertEqual(direct_miss("raspberry pi news"), "")
            self.assertNotIn(
                "answer",
                keep_direct_miss(
                    "bench height", {"status": "failed", "sources": [], "context": ""}
                ),
            )
            self.assertGreater(DIRECT_READ_S, search_timeouts()[1])
            self.assertGreater(DIRECT_BUDGET_S, SEARCH_BUDGET_S)
            self.assertEqual(STRUCTURED_BUDGET, 7.0)
            self.assertGreaterEqual(DIRECT_READ_S, STRUCTURED_BUDGET)
            self.assertGreater(DIRECT_BUDGET_S, DIRECT_READ_S)
            self.assertEqual(search_timeouts()[1], 3.0)
        finally:
            search._resolve = previous

    def test_fact_cache_and_direct_miss(self):
        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        rows = (
            (
                "What is the capital of Australia?",
                "The capital of Australia is Canberra. (Wikidata)",
            ),
            ("Fremont weather", _WEATHER),
        )
        try:
            for prompt, expected in rows:
                with self.subTest(prompt):
                    found = lookup_web(prompt, opener=_fixture_opener)
                    self.assertEqual(found["answer"], expected)
                    if "capital" in prompt:
                        self.assertNotIn("Sydney", found["answer"])
                        self.assertNotIn("Territory", found["answer"])
                        self.assertEqual(
                            found["sources"][0]["url"],
                            "https://www.wikidata.org/wiki/Q3114",
                        )
                        self.assertFalse(understand("What is 2+2?").structured)
            search._web_put(
                "Fremont weather",
                {
                    "status": "ok",
                    "sources": [],
                    "context": _WEATHER,
                    "answer": _WEATHER,
                },
            )
            real = search._fetch

            def boom(*args, **kwargs):
                raise AssertionError("warm fetch")

            search._fetch = boom
            try:
                warm = lookup_web("Fremont weather")
            finally:
                search._fetch = real
                search._WEB_CACHE.clear()
            self.assertEqual(warm["answer"], _WEATHER)
            extract = extract_fact(
                "capital of Australia",
                "Sydney is its largest city. Its capital is Canberra.",
            )
            self.assertEqual(extract, "Its capital is Canberra.")
        finally:
            search._resolve = previous

    def test_capital_table_and_weather_keep(self):
        self.assertEqual(
            render_capital("Japan", "Tokyo", "Wikidata"),
            "The capital of Japan is Tokyo. (Wikidata)",
        )
        for text, kind, entity in (
            ("capital of Australia", "capital", "Australia"),
            ("Capital of California", "capital", "California"),
            ("capital of the United States", "capital", "United States"),
        ):
            plan = understand(text)
            self.assertEqual((plan.kind, plan.entity), (kind, entity), text)
        self.assertNotEqual(understand("president of France").kind, "capital")
        self.assertEqual(
            capital_qid(
                {
                    "claims": {
                        "P36": [
                            {
                                "rank": "normal",
                                "mainsnak": {"datavalue": {"value": {"id": "Q262438"}}},
                            },
                            {
                                "rank": "preferred",
                                "mainsnak": {"datavalue": {"value": {"id": "Q1490"}}},
                            },
                        ]
                    }
                }
            ),
            "Q1490",
        )

        seen = []

        def wiki_only(request, timeout=None):
            url = request.full_url
            seen.append(url)
            if "wikidata.org" in url:
                return _Resp("no", status=404)
            if "wikipedia.org/w/rest.php" in url:
                self.assertIn("q=Australia", url)
                self.assertNotIn("capital", url.lower())
                return _Resp(
                    json.dumps({"pages": [{"key": "Australia", "title": "Australia"}]})
                )
            if "wikipedia.org/api/rest_v1/page/summary/" in url:
                return _Resp(
                    json.dumps(
                        {
                            "title": "Australia",
                            "extract": (
                                "Sydney is its largest city. Its capital is Canberra."
                            ),
                            "content_urls": {
                                "desktop": {
                                    "page": "https://en.wikipedia.org/wiki/Australia"
                                }
                            },
                        }
                    )
                )
            raise AssertionError(url)

        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        search._WEB_CACHE.clear()
        try:
            fallback = lookup_web("What is the capital of Australia?", opener=wiki_only)
            self.assertEqual(fallback["answer"], LOOKUP_MISS)
            self.assertNotIn("Canberra", fallback["answer"])
            self.assertFalse(any("wikipedia.org" in url for url in seen))
            self.assertTrue(any("wbsearchentities" in url for url in seen))

            calls = []

            def fetch(url, opener, timeout, cap, data=None, pooled=True):
                calls.append(timeout)
                self.assertGreater(timeout, search.SEARCH_TIMEOUT)
                self.assertLessEqual(timeout, STRUCTURED_BUDGET + 0.05)
                if "geocoding-api.open-meteo.com" in url:
                    return json.dumps(_GEO).encode(), "application/json"
                if "api.open-meteo.com" in url:
                    return json.dumps(_FORECAST).encode(), "application/json"
                raise AssertionError(url)

            real = search._fetch
            search._fetch = fetch
            try:
                cold = lookup_web("Fremont weather")
                self.assertEqual(cold["answer"], _WEATHER)
                self.assertEqual(len(calls), 2)
                self.assertEqual(
                    search._WEB_CACHE["weather|fremont weather"][1], search.WEATHER_TTL
                )
                warm = lookup_web("Fremont weather")
                self.assertEqual(warm["answer"], _WEATHER)
                self.assertEqual(len(calls), 2)

                def boom(*args, **kwargs):
                    raise TimeoutError("tls")

                search._fetch = boom
                miss = lookup_web("Oakland weather")
            finally:
                search._fetch = real
            self.assertEqual(miss["answer"], FORECAST_MISS)
            self.assertLessEqual(
                search._WEB_CACHE["weather|oakland weather"][1], search._WEB_FAIL_TTL
            )

            class _Hold:
                made = 0

            class _Sock:
                def settimeout(self, timeout):
                    self.timeout = timeout

            class _FakeConn:
                def __init__(self, host, timeout=None, *, pin, context=None):
                    _Hold.made += 1
                    self.timeout = timeout
                    self.sock = None

                def request(self, method, path, headers=None):
                    if self.sock is None:
                        self.sock = _Sock()

                def getresponse(self):
                    return _FakeResp()

                def close(self):
                    self.sock = None

            class _FakeResp:
                status = 200

                def read(self, n=-1):
                    return b"{}"

                def getheader(self, name, default=""):
                    if name == "Content-Type":
                        return "application/json"
                    return default

            saved = search._PinnedHTTPSConnection
            search._PinnedHTTPSConnection = _FakeConn
            search._SESSIONS.clear()
            try:
                search._session_get(
                    "https://api.open-meteo.com/v1/forecast?a=1", 7, 100
                )
                search._session_get(
                    "https://api.open-meteo.com/v1/forecast?a=2", 7, 100
                )
                self.assertEqual(_Hold.made, 1)
            finally:
                search._PinnedHTTPSConnection = saved
                search._SESSIONS.clear()
        finally:
            search._resolve = previous
            search._WEB_CACHE.clear()

    def test_weather_retries_once_and_prewarms(self):
        previous = search._resolve
        real_fetch = search._fetch
        real_get = search._session_get
        search._resolve = lambda host: ["8.8.8.8"]
        search._WEB_CACHE.clear()
        try:
            for fails, expected in ((1, _WEATHER), (2, FORECAST_MISS)):
                with self.subTest(fails=fails):
                    state = {"n": 0}

                    def fetch(
                        url,
                        opener,
                        timeout,
                        cap,
                        data=None,
                        pooled=True,
                        fails=fails,
                        state=state,
                    ):
                        if "geocoding-api.open-meteo.com" in url:
                            state["n"] += 1
                            if state["n"] <= fails:
                                raise TimeoutError("tls")
                            return json.dumps(_GEO).encode(), "application/json"
                        if "api.open-meteo.com" in url:
                            return json.dumps(_FORECAST).encode(), "application/json"
                        raise AssertionError(url)

                    search._fetch = fetch
                    search._WEB_CACHE.clear()
                    found = lookup_web("Fremont weather")
                    self.assertEqual(found["answer"], expected)
            seen = []

            def warm(url, timeout, cap):
                seen.append(url)
                return b"{}", "application/json"

            search._session_get = warm
            search.prewarm_sessions()
            self.assertEqual(
                sorted(
                    host
                    for host in ("geocoding-api.open-meteo.com", "api.open-meteo.com")
                    if any(host in url for url in seen)
                ),
                ["api.open-meteo.com", "geocoding-api.open-meteo.com"],
            )
        finally:
            search._fetch = real_fetch
            search._session_get = real_get
            search._resolve = previous
            search._WEB_CACHE.clear()


class NotedItems(unittest.TestCase):
    NOTES = "Page 1: Claude Monet; \u00c9douard Manet; Edgar Degas; Login"

    def test_a_list_keeps_distinct_items_the_notes_name(self):
        for reply, expected in (
            (
                "- Claude Monet\n- Edouard Manet - fog\n- Claude Monet\n- Pablo Picasso",
                "- Claude Monet\n- Edouard Manet",
            ),
            (
                "Painters: Edgar Degas, Claude Monet, Van Gogh",
                "- Edgar Degas\n- Claude Monet",
            ),
            ("- Claude Monet\n- Pablo Picasso", NO_FACT),
            ("- Pablo Picasso\n- Salvador Dali", NO_FACT),
        ):
            with self.subTest(reply):
                self.assertEqual(noted_items(reply, self.NOTES), expected)

    def test_a_page_title_is_not_an_item(self):
        notes = self.NOTES + "; The Best Painters Of All Time"
        reply = "- The Best Painters Of All Time\n- Edgar Degas\n- Claude Monet"
        self.assertEqual(
            noted_items(reply, notes, ["The Best Painters Of All Time - Blog"]),
            "- Edgar Degas\n- Claude Monet",
        )

    def test_a_reply_the_notes_cannot_back_is_a_miss_not_source_titles(self):
        note = {
            "status": "ok",
            "sources": [{"title": "Five painters", "url": "https://example.com/p"}],
            "prompt_note": self.NOTES,
        }
        self.assertEqual(ground_reply("It fell in 1989.", note, news=False), NO_FACT)
        self.assertIn(
            "Five painters", ground_reply("It fell in 1989.", note, news=True)
        )
        self.assertTrue(
            ground_reply("- Claude Monet\n- Edgar Degas", note, news=False).startswith(
                "- Claude Monet\n- Edgar Degas"
            )
        )


class FromMemory(unittest.TestCase):
    def test_a_search_with_no_notes_answers_from_the_draft_and_says_so(self):
        failed = {"status": "failed", "sources": [], "context": ""}
        got, _ = settle_search("q", failed, 100, None, lambda: "Probably Lima.")
        self.assertEqual(got, "Probably Lima.\n\n" + MEMORY_NOTE)
        self.assertEqual(from_memory(""), NO_FACT)

    def test_a_turn_with_no_draft_is_left_to_the_model(self):
        failed = {"status": "failed", "sources": [], "context": ""}
        self.assertIsNone(settle_search("q", failed, 100, None)[0])

    def test_notes_beat_the_draft(self):
        note = {"status": "ok", "sources": [], "context": "Lima is the capital."}
        self.assertIsNone(settle_search("q", note, 100, None, lambda: "Cusco")[0])
        self.assertEqual(
            ground_reply("NONE.", {**note, "prompt_note": "x"}, False), NO_FACT
        )
