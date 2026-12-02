"""Weather, quotes, news lines, and the grounding guard. No network."""

from __future__ import annotations

import json
import unittest
from unittest import mock

from pair.mesh.offload import search_timeouts
from pair.routes.search import SEARCH_BUDGET_S, SearchRoutes
from pair.search import lookup as search
from pair.search import providers, retrieve
from pair.search.answer import (
    DIRECT_BUDGET_S,
    DIRECT_READ_S,
    IDENTITY,
    MEMORY_NOTE,
    NO_FACT,
    from_memory,
    ground_reply,
    identity_line,
    news_answer,
    noted_items,
    pack_results,
    pick_place,
    render_quote,
    render_weather,
    settle_search,
)
from pair.search.providers import FORECAST_MISS, QUOTE_MISS, keep_miss, miss
from pair.search.retrieve import lookup_web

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
            ("grounding", NO_FACT),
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
                    else:
                        raise AssertionError(prompt)
            self.assertEqual(
                keep_miss("Fremont weather", None)["answer"], FORECAST_MISS
            )
            self.assertEqual(miss("latest Nvidia stock price"), QUOTE_MISS)
            self.assertEqual(miss("raspberry pi news"), "")
            self.assertNotIn(
                "answer",
                keep_miss(
                    "bench height", {"status": "failed", "sources": [], "context": ""}
                ),
            )
            self.assertGreater(DIRECT_READ_S, search_timeouts()[1])
            self.assertGreater(DIRECT_BUDGET_S, SEARCH_BUDGET_S)
            self.assertGreaterEqual(DIRECT_READ_S, providers.LIVE_BUDGET)
            self.assertGreater(DIRECT_BUDGET_S, DIRECT_READ_S)
            self.assertEqual(search_timeouts()[1], 4.5)
        finally:
            search._resolve = previous

    def test_a_forecast_is_cached_ten_minutes_and_a_miss_says_so(self):
        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        search._WEB_CACHE.clear()
        calls = []

        def fetch(url, opener, timeout, cap, data=None, pooled=True):
            if "open-meteo" not in url:
                raise OSError(url)
            calls.append(timeout)
            self.assertGreater(timeout, search.SEARCH_TIMEOUT)
            self.assertLessEqual(timeout, providers.LIVE_BUDGET + 0.05)
            if "geocoding-api.open-meteo.com" in url:
                return json.dumps(_GEO).encode(), "application/json"
            if "api.open-meteo.com" in url:
                return json.dumps(_FORECAST).encode(), "application/json"
            raise AssertionError(url)

        try:
            with (
                mock.patch.object(providers, "_fetch", fetch),
                mock.patch.object(retrieve, "web_results", return_value=[]),
            ):
                cold = lookup_web("Fremont weather")
                self.assertEqual(cold["answer"], _WEATHER)
                self.assertEqual(len(calls), 2)
                self.assertEqual(
                    search._WEB_CACHE["|fremont weather"][1], providers.WEATHER_TTL
                )
                self.assertEqual(lookup_web("Fremont weather")["answer"], _WEATHER)
                self.assertEqual(len(calls), 2)

                def boom(*args, **kwargs):
                    raise TimeoutError("tls")

                with mock.patch.object(providers, "_fetch", boom):
                    failed = lookup_web("Oakland weather")
            self.assertEqual(failed["status"], "failed")
            self.assertEqual(
                keep_miss("Oakland weather", failed)["answer"], FORECAST_MISS
            )
        finally:
            search._resolve = previous
            search._WEB_CACHE.clear()

    def test_weather_pools_its_tls_session(self):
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
                return "application/json" if name == "Content-Type" else default

        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        saved = search._PinnedHTTPSConnection
        search._PinnedHTTPSConnection = _FakeConn
        search._SESSIONS.clear()
        try:
            for page in ("1", "2"):
                search._session_get(
                    "https://api.open-meteo.com/v1/forecast?a=" + page, 7, 100
                )
            self.assertEqual(_Hold.made, 1)
        finally:
            search._PinnedHTTPSConnection = saved
            search._resolve = previous
            search._SESSIONS.clear()

    def test_weather_retries_once_and_prewarms(self):
        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        try:
            for fails, expected in ((1, _WEATHER), (2, "")):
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

                    search._WEB_CACHE.clear()
                    with (
                        mock.patch.object(providers, "_fetch", fetch),
                        mock.patch.object(retrieve, "web_results", return_value=[]),
                    ):
                        found = lookup_web("Fremont weather")
                    self.assertEqual(found.get("answer", ""), expected)
            seen = []

            def warm(url, timeout, cap):
                seen.append(url)
                return b"{}", "application/json"

            with mock.patch.object(providers, "_session_get", warm):
                providers.prewarm_sessions()
            self.assertEqual(
                sorted(
                    host
                    for host in ("geocoding-api.open-meteo.com", "api.open-meteo.com")
                    if any(host in url for url in seen)
                ),
                ["api.open-meteo.com", "geocoding-api.open-meteo.com"],
            )
        finally:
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
        self.assertEqual(ground_reply("It fell in 1989.", note), NO_FACT)
        self.assertTrue(
            ground_reply("- Claude Monet\n- Edgar Degas", note).startswith(
                "- Claude Monet\n- Edgar Degas"
            )
        )


class FromMemory(unittest.TestCase):
    def test_a_search_with_no_notes_answers_from_the_draft_and_says_so(self):
        failed = {"status": "failed", "sources": [], "context": ""}
        got, _ = settle_search(failed, 100, None, lambda: "Probably Lima.")
        self.assertEqual(got, "Probably Lima.\n\n" + MEMORY_NOTE)
        self.assertEqual(from_memory(""), NO_FACT)

    def test_a_turn_with_no_draft_is_left_to_the_model(self):
        failed = {"status": "failed", "sources": [], "context": ""}
        self.assertIsNone(settle_search(failed, 100, None)[0])

    def test_notes_beat_the_draft(self):
        note = {"status": "ok", "sources": [], "context": "Lima is the capital."}
        self.assertIsNone(settle_search(note, 100, None, lambda: "Cusco")[0])
        self.assertEqual(ground_reply("NONE.", {**note, "prompt_note": "x"}), NO_FACT)


class GroundNotes(unittest.TestCase):
    def test_notes_are_kept_when_the_wording_is_not_exact(self):
        """A bare NONE is reread once. List names match notes by token, not phrase."""

        class Handler(SearchRoutes):
            calls = 0
            second = ""

            def _draft_text(self):
                return "Unsourced draft."

            def _reread(self, note):
                self.calls += 1
                return self.second

        rows = (
            (
                "NONE",
                "Saramago, Jose wrote the later novels.",
                "Jose Saramago wrote the later novels.",
                False,
                "Jose Saramago wrote the later novels.",
                1,
            ),
            (
                "NONE.",
                "A page about kiln temperatures.",
                "NONE",
                True,
                "Unsourced draft.",
                1,
            ),
            (
                "- Rudyard Kipling\n- Gabriel Garcia\n- Unrelated Person",
                "Kipling, Rudyard. García, Gabriel.",
                "",
                False,
                "- Rudyard Kipling\n- Gabriel Garcia",
                0,
            ),
        )
        for reply, notes, second, memory, prefix, reads in rows:
            handler = Handler()
            handler.second = second
            note = {
                "status": "ok",
                "sources": [],
                "context": notes,
                "prompt_note": notes,
            }
            got = handler._ground(reply, note)
            with self.subTest(reply=reply):
                self.assertEqual(handler.calls, reads)
                self.assertTrue(got.startswith(prefix), got)
                if memory:
                    self.assertIn(MEMORY_NOTE, got)
                else:
                    self.assertNotIn(MEMORY_NOTE, got)
