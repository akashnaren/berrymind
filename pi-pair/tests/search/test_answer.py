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
    direct_miss,
    extract_fact,
    fact_subject,
    ground_reply,
    identity_line,
    keep_direct_miss,
    news_answer,
    news_token_cap,
    pack_results,
    pick_place,
    quote_miss,
    render_quote,
    render_weather,
)
from pair.search.lookup import lookup_web

_GEO = {
    "results": [
        {
            "name": "Fremont",
            "admin1": "Nebraska",
            "country_code": "US",
            "latitude": 41.43,
            "longitude": -96.5,
        },
        {
            "name": "Fremont",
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
    if "finance.yahoo.com/v8/finance/chart/NVDA" in url:
        return _Resp(json.dumps(_YAHOO))
    if "finance.yahoo.com/v8/finance/chart/BTC-USD" in url:
        return _Resp(json.dumps(_BTC))
    if "news.google.com" in url:
        return _Resp(_NEWS)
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
                        self.assertEqual(fact_subject(prompt), "")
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
            self.assertEqual(search_timeouts()[1], 3.0)
        finally:
            search._resolve = previous

    def test_fact_cache_and_direct_miss(self):
        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]
        rows = (
            (
                "What is the capital of Australia?",
                "Its capital is Canberra. (Wikipedia)",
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
                        self.assertEqual(
                            found["sources"][0]["url"],
                            "https://en.wikipedia.org/wiki/Australia",
                        )
                        self.assertEqual(fact_subject("What is 2+2?"), "")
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
