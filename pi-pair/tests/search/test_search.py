"""Parser and fetch limits for the miss lookup. No live network."""

from __future__ import annotations

import json
import unittest
from unittest import mock
from urllib.error import URLError

import pair.search.lookup as search
from pair.search.html_text import (
    page_headings,
    parse_ddg_page,
    parse_hn_search,
    parse_news_rss,
    parse_wiki_search,
)
from pair.search.lookup import (
    DEFAULT_RESULTS,
    MAX_RESULTS,
    PAGE_READ_CAP,
    SEARCH_TIMEOUT,
    _fetch,
    _public_http,
    lookup_web,
)

FIXTURE = """
<html><body>
<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fbench&amp;rut=1">Bench note</a>
<a class="result__snippet" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fbench">a short snippet about the bench</a>
<a class="result__a" href="https://example.com/login">Sign in</a>
<a class="result__snippet">please sign in</a>
<a class="result__a" href="http://127.0.0.1/secret">Local</a>
<a class="result__snippet">hidden</a>
<a class="result__a" href="https://example.com/other">Other</a>
<a class="result__snippet">second public snippet</a>
</body></html>
"""

PAGE = "<html><head><style>.x{}</style></head><body><p>Bench page body text.</p><a href='https://example.com/next'>more</a><script>secret()</script></body></html>"


def _many_html() -> str:
    """Twelve public hits, with login and private links that must not take a slot."""
    rows = []
    for i in range(12):
        if i == 4:
            rows.append(
                '<a class="result__a" href="https://example.com/login">Sign in</a>'
            )
            rows.append('<a class="result__snippet">please sign in</a>')
            rows.append('<a class="result__a" href="http://10.0.0.8/secret">Local</a>')
            rows.append('<a class="result__snippet">hidden</a>')
        rows.append(
            f'<a class="result__a" href="https://example.com/p{i}">Title {i}</a>'
        )
        rows.append(f'<a class="result__snippet">snippet {i} about the bench</a>')
    return "<html><body>" + "".join(rows) + "</body></html>"


class _Resp:
    def __init__(self, body, status=200, headers=None):
        self._body = body.encode() if isinstance(body, str) else body
        self.status = status
        self.headers = headers or {"Content-Type": "text/html; charset=utf-8"}
        self.given = 0

    def read(self, n=-1):
        if n is None or n < 0:
            data, self._body = self._body, b""
        else:
            data, self._body = self._body[:n], self._body[n:]
        self.given += len(data)
        return data

    def close(self):
        return None


class SearchParse(unittest.TestCase):
    def setUp(self):
        self._resolve = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]

    def tearDown(self):
        search._resolve = self._resolve

    def test_parses_snippets_and_fetches_one_public_page(self):
        fetched = []

        def opener(request, timeout=None):
            url = request.full_url
            fetched.append(url)
            if "lite.duckduckgo.com/lite" in url:
                return _Resp(FIXTURE)
            if url == "https://example.com/bench":
                return _Resp(PAGE)
            raise AssertionError(url)

        result = lookup_web("tall bench review", opener=opener)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["sources"][0]["title"], "Bench note")
        self.assertEqual(result["sources"][0]["url"], "https://example.com/bench")
        self.assertIn("a short snippet about the bench", result["context"])
        self.assertNotIn("Bench page body text.", result["context"])
        self.assertNotIn("Text from the first page", result["context"])
        self.assertNotIn("secret()", result["context"])
        self.assertNotIn("https://example.com/login", json.dumps(result["sources"]))
        self.assertNotIn("127.0.0.1", json.dumps(result))
        pages = [
            url
            for url in fetched
            if "duckduckgo.com" not in url and "rest.php" not in url
        ]
        self.assertEqual(pages, [])
        self.assertEqual(
            [item["url"] for item in result["sources"]],
            ["https://example.com/bench", "https://example.com/other"],
        )

    def test_login_wall_drops_page_text(self):
        def opener(request, timeout=None):
            if "lite.duckduckgo.com/lite" in request.full_url:
                return _Resp(FIXTURE)
            wall = "<html><body><h1>Sign in</h1><label>Password</label>secret bench fact</body></html>"
            return _Resp(wall)

        result = lookup_web("bench", opener=opener)
        self.assertEqual(result["status"], "ok")
        self.assertIn("a short snippet about the bench", result["context"])
        self.assertNotIn("secret bench fact", result["context"])
        self.assertNotIn("Text from the first page", result["context"])

    def test_opener_error_is_failed(self):
        def opener(request, timeout=None):
            raise OSError("down")

        result = lookup_web("anything new", opener=opener)
        self.assertEqual(result, {"status": "failed", "sources": [], "context": ""})

    def test_instant_answer_when_html_is_empty(self):
        def opener(request, timeout=None):
            if "lite.duckduckgo.com/lite" in request.full_url:
                return _Resp("<html></html>")
            if "api.duckduckgo.com" in request.full_url:
                body = json.dumps(
                    {
                        "Heading": "Bench",
                        "AbstractText": "a short snippet about the bench",
                        "AbstractURL": "https://example.com/bench",
                    }
                )
                return _Resp(body, headers={"Content-Type": "application/json"})
            raise AssertionError(request.full_url)

        result = lookup_web("bench height", opener=opener)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["sources"][0]["url"], "https://example.com/bench")
        self.assertIn("a short snippet about the bench", result["context"])
        self.assertNotIn("Text from the first page", result["context"])

    def test_default_keeps_three_snippets_and_skips_the_page(self):
        self.assertEqual(DEFAULT_RESULTS, 3)
        self.assertGreaterEqual(MAX_RESULTS, DEFAULT_RESULTS)
        self.assertLessEqual(MAX_RESULTS, 10)
        calls = []

        def opener(request, timeout=None):
            url = request.full_url
            calls.append((url, timeout))
            if "lite.duckduckgo.com/lite" in url:
                return _Resp(_many_html())
            raise AssertionError(url)

        result = lookup_web("bench height", opener=opener)
        urls = [item["url"] for item in result["sources"]]
        self.assertEqual(len(urls), DEFAULT_RESULTS)
        self.assertEqual(
            urls, [f"https://example.com/p{i}" for i in range(DEFAULT_RESULTS)]
        )
        self.assertIn(
            f"snippet {DEFAULT_RESULTS - 1} about the bench", result["context"]
        )
        self.assertNotIn(
            f"snippet {DEFAULT_RESULTS} about the bench", result["context"]
        )
        self.assertNotIn("example.com/login", json.dumps(result))
        self.assertNotIn("10.0.0.8", json.dumps(result))
        pages = [
            (url, timeout) for url, timeout in calls if "duckduckgo.com" not in url
        ]
        self.assertEqual(pages, [])
        search_calls = [timeout for url, timeout in calls if "duckduckgo.com" in url]
        self.assertEqual(search_calls, [SEARCH_TIMEOUT])
        self.assertLessEqual(len(result["context"]), 720)
        self.assertNotIn("Text from the first page", result["context"])

    def test_hard_cap_and_explicit_limit(self):
        def opener(request, timeout=None):
            if "lite.duckduckgo.com/lite" in request.full_url:
                return _Resp(_many_html())
            return _Resp("<html><body>page</body></html>")

        capped = lookup_web("bench", opener=opener, limit=MAX_RESULTS + 25)
        self.assertEqual(len(capped["sources"]), MAX_RESULTS)
        self.assertLessEqual(len(capped["sources"]), 10)
        self.assertIn("snippet 9 about the bench", capped["context"])
        self.assertNotIn("snippet 10 about the bench", capped["context"])

        six = lookup_web("bench", opener=opener, limit=6)
        self.assertEqual(
            [item["url"] for item in six["sources"]],
            [f"https://example.com/p{i}" for i in range(6)],
        )
        self.assertEqual(len(lookup_web("bench", opener=opener, limit=0)["sources"]), 1)
        self.assertEqual(
            len(lookup_web("bench", opener=opener, limit="8")["sources"]),
            DEFAULT_RESULTS,
        )

    def test_instant_topics_honor_the_same_cap(self):
        topics = []
        for i in range(15):
            if i == 2:
                topics.append(
                    {"FirstURL": "https://example.com/login", "Text": "sign in"}
                )
                topics.append("not a topic")
                continue
            topics.append(
                {
                    "FirstURL": f"https://example.com/t{i}",
                    "Text": f"instant topic {i} about the bench",
                }
            )

        def opener(request, timeout=None):
            url = request.full_url
            if "lite.duckduckgo.com/lite" in url:
                return _Resp("<html></html>", headers={"Content-Type": "text/html"})
            if "api.duckduckgo.com" in url:
                body = json.dumps(
                    {
                        "Heading": "Bench",
                        "AbstractText": "a short snippet about the bench",
                        "AbstractURL": "https://example.com/bench",
                        "RelatedTopics": topics,
                    }
                )
                return _Resp(body, headers={"Content-Type": "application/json"})
            if url == "https://example.com/bench":
                return _Resp("<html><body>from instant</body></html>")
            raise AssertionError(url)

        result = lookup_web("bench height", opener=opener)
        urls = [item["url"] for item in result["sources"]]
        self.assertEqual(len(urls), DEFAULT_RESULTS)
        self.assertEqual(urls[0], "https://example.com/bench")
        self.assertNotIn("https://example.com/login", urls)
        self.assertEqual(len(urls), len(set(urls)))

        capped = lookup_web("bench height", opener=opener, limit=40)
        self.assertEqual(len(capped["sources"]), MAX_RESULTS)
        self.assertNotIn(
            "https://example.com/login", [item["url"] for item in capped["sources"]]
        )

    def test_pi_timeouts_stay_one_fetch(self):
        self.assertEqual(SEARCH_TIMEOUT, 3)
        self.assertEqual(search.TOTAL_BUDGET, 4.0)
        self.assertLessEqual(SEARCH_TIMEOUT, search.TOTAL_BUDGET)

    def test_page_reads_block_private_ranges_and_cap_the_body(self):
        blocked = (
            "http://10.1.2.3/secret",
            "http://127.0.0.1/secret",
            "http://169.254.1.1/secret",
            "http://100.64.0.1/secret",
            "http://100.127.255.9/secret",
            "http://[::ffff:10.1.2.3]/secret",
        )
        for url in blocked:
            self.assertFalse(_public_http(url), url)
        self.assertTrue(_public_http("https://example.com/bench"))
        self.assertTrue(_public_http("https://8.8.8.8/dns"))

        rows = []
        for url in blocked:
            rows.append(f'<a class="result__a" href="{url}">Hidden</a>')
            rows.append('<a class="result__snippet">do not fetch</a>')
        rows.append('<a class="result__a" href="https://example.com/ok">Public</a>')
        rows.append('<a class="result__snippet">visible snippet</a>')
        html = "<html><body>" + "".join(rows) + "</body></html>"
        fetched = []
        page = _Resp(b"P" * (PAGE_READ_CAP + 8000))

        def opener(request, timeout=None):
            url = request.full_url
            fetched.append(url)
            if "lite.duckduckgo.com/lite" in url:
                return _Resp(html)
            if url == "https://example.com/ok":
                return page
            raise AssertionError(url)

        result = lookup_web("bench height", opener=opener)
        self.assertEqual(
            [item["url"] for item in result["sources"]], ["https://example.com/ok"]
        )
        blob = json.dumps(result)
        for marker in (
            "10.1.2.3",
            "127.0.0.1",
            "169.254.1.1",
            "100.64.0.1",
            "100.127.255.9",
        ):
            self.assertNotIn(marker, blob)
        self.assertEqual(
            [url for url in fetched if "duckduckgo.com" not in url],
            [],
        )
        self.assertNotIn("Text from the first page", result["context"])

        def redirect(request, timeout=None):
            url = request.full_url
            fetched.append(url)
            if "lite.duckduckgo.com/lite" in url:
                body = (
                    '<html><body><a class="result__a" href="https://example.com/go">Go</a>'
                    '<a class="result__snippet">out</a></body></html>'
                )
                return _Resp(body)
            if url == "https://example.com/go":
                return _Resp(
                    "",
                    status=302,
                    headers={
                        "Location": "http://100.64.8.8/secret",
                        "Content-Type": "text/html",
                    },
                )
            raise AssertionError(url)

        fetched.clear()
        hopped = lookup_web("bench height", opener=redirect)
        self.assertNotIn("100.64.8.8", json.dumps(hopped))
        self.assertNotIn("Text from the first page", hopped["context"])
        self.assertFalse(any("100.64.8.8" in url for url in fetched))

    def test_hostname_resolving_to_private_or_tailscale_is_rejected(self):
        records = {
            "inside.example": ["10.1.2.3"],
            "tailscale.example": ["100.64.1.5"],
            "loop.example": ["127.0.0.1"],
            "link.example": ["169.254.4.4"],
            "split.example": ["8.8.8.8", "10.0.0.9"],
            "v6split.example": ["1.1.1.1", "fd7a:115c:a1e0::1"],
        }

        def resolve(host):
            if host in records:
                return list(records[host])
            if host in ("lite.duckduckgo.com", "api.duckduckgo.com"):
                return ["8.8.8.8"]
            raise AssertionError(host)

        search._resolve = resolve
        for name in records:
            self.assertFalse(_public_http(f"https://{name}/secret"), name)
        calls = []

        def opener(request, timeout=None):
            calls.append(request.full_url)
            if "lite.duckduckgo.com/lite" in request.full_url:
                body = (
                    '<html><body><a class="result__a" href="https://inside.example/hid">Hidden</a>'
                    '<a class="result__snippet">no</a>'
                    '<a class="result__a" href="https://tailscale.example/ts">Tail</a>'
                    '<a class="result__snippet">no</a></body></html>'
                )
                return _Resp(body)
            if "api.duckduckgo.com" in request.full_url:
                return _Resp("{}", headers={"Content-Type": "application/json"})
            raise AssertionError(request.full_url)

        result = lookup_web("bench height", opener=opener)
        self.assertEqual(result["sources"], [])
        self.assertEqual(result["status"], "failed")
        self.assertTrue(calls)
        self.assertTrue(all("duckduckgo.com" in url for url in calls))

    def test_public_hostname_is_allowed_and_connection_is_pinned(self):
        def resolve(host):
            if host == "public.example":
                return ["1.1.1.1", "2606:4700:4700::1111"]
            if host == "lite.duckduckgo.com":
                return ["8.8.8.8"]
            if host == "missing.example":
                return []
            raise AssertionError(host)

        search._resolve = resolve
        self.assertTrue(_public_http("https://public.example/bench"))
        self.assertFalse(_public_http("https://missing.example/bench"))
        seen = []

        def opener(request, timeout=None):
            seen.append((request.full_url, request.pinned_ip))
            if "lite.duckduckgo.com/lite" in request.full_url:
                body = (
                    '<html><body><a class="result__a" href="https://public.example/bench">Bench</a>'
                    '<a class="result__snippet">a short snippet about the bench</a></body></html>'
                )
                return _Resp(body)
            if request.full_url == "https://public.example/bench":
                return _Resp("<html><body>from the pinned page</body></html>")
            raise AssertionError(request.full_url)

        result = lookup_web("bench height", opener=opener)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["sources"][0]["url"], "https://public.example/bench")
        self.assertNotIn("from the pinned page", result["context"])
        self.assertEqual(
            seen,
            [
                ("https://lite.duckduckgo.com/lite/?q=bench+height", "8.8.8.8"),
            ],
        )

        created = []

        def create(address, timeout=None, source_address=None):
            created.append(address)
            raise OSError("stop")

        def boom(*_args, **_kwargs):
            raise AssertionError("re-resolved")

        for url, pin, port in (
            ("https://public.example/x", "1.1.1.1", 443),
            ("http://public.example/x", "1.1.1.1", 80),
        ):
            created.clear()
            with (
                mock.patch("socket.getaddrinfo", boom),
                mock.patch("socket.create_connection", create),
            ):
                with self.assertRaises(OSError):
                    _fetch(url, None, 1, 64)
            self.assertEqual(created, [(pin, port)], url)

    def test_redirect_rechecks_resolved_addresses(self):
        def resolve(host):
            return {
                "lite.duckduckgo.com": ["8.8.8.8"],
                "public.example": ["1.1.1.1"],
                "evil.example": ["10.9.9.9"],
                "tail.example": ["100.64.0.2"],
                "next.example": ["9.9.9.9"],
            }[host]

        search._resolve = resolve
        seen = []

        def opener(request, timeout=None):
            seen.append((request.full_url, getattr(request, "pinned_ip", "")))
            if "lite.duckduckgo.com/lite" in request.full_url:
                body = (
                    '<html><body><a class="result__a" href="https://public.example/go">Go</a>'
                    '<a class="result__snippet">out</a></body></html>'
                )
                return _Resp(body)
            if request.full_url == "https://public.example/go":
                target = (
                    "https://evil.example/secret"
                    if not seen_tail["on"]
                    else "https://tail.example/secret"
                )
                return _Resp(
                    "",
                    status=302,
                    headers={"Location": target, "Content-Type": "text/html"},
                )
            if request.full_url == "https://next.example/ok":
                return _Resp("<html><body>second hop</body></html>")
            raise AssertionError(request.full_url)

        seen_tail = {"on": False}
        blocked = lookup_web("bench height", opener=opener)
        self.assertNotIn("10.9.9.9", json.dumps(blocked))
        self.assertNotIn("Text from the first page", blocked["context"])
        self.assertNotIn("https://evil.example/secret", [url for url, _pin in seen])
        self.assertNotIn("https://public.example/go", [url for url, _pin in seen])
        self.assertTrue(all("duckduckgo.com" in url for url, _pin in seen))

        seen.clear()
        seen_tail["on"] = True
        tail = lookup_web("bench height", opener=opener)
        self.assertNotIn("100.64.0.2", json.dumps(tail))
        self.assertFalse(any("tail.example" in url for url, _pin in seen))

        def follow(request, timeout=None):
            seen.append((request.full_url, request.pinned_ip))
            if "lite.duckduckgo.com/lite" in request.full_url:
                body = (
                    '<html><body><a class="result__a" href="https://public.example/go">Go</a>'
                    '<a class="result__snippet">out</a></body></html>'
                )
                return _Resp(body)
            if request.full_url == "https://public.example/go":
                return _Resp(
                    "",
                    status=302,
                    headers={
                        "Location": "https://next.example/ok",
                        "Content-Type": "text/html",
                    },
                )
            if request.full_url == "https://next.example/ok":
                return _Resp("<html><body>second hop</body></html>")
            raise AssertionError(request.full_url)

        seen.clear()
        hopped = lookup_web("bench height", opener=follow)
        self.assertNotIn("second hop", hopped["context"])
        self.assertTrue(all("duckduckgo.com" in url for url, _pin in seen))

    def test_pin_prefers_ipv4_and_ipv6_connect_failure_falls_back(self):
        def resolve(host):
            return {
                "wiki.example": ["2620:0:863:ed1a::1", "1.1.1.1"],
                "v6only.example": ["2620:0:863:ed1a::1", "2606:4700:4700::1111"],
            }[host]

        search._resolve = resolve
        self.assertEqual(search._pin_for("https://wiki.example/w"), "1.1.1.1")
        seen = []

        def opener(request, timeout=None):
            seen.append(request.pinned_ip)
            if ":" in request.pinned_ip:
                raise URLError(OSError("no route"))
            return _Resp("ok")

        body, _ctype = _fetch("https://wiki.example/w", opener, 1, 64)
        self.assertEqual(body, b"ok")
        self.assertEqual(seen, ["1.1.1.1"])

        seen.clear()

        def v6(request, timeout=None):
            seen.append(request.pinned_ip)
            if request.pinned_ip == "2620:0:863:ed1a::1":
                raise URLError(OSError("no route"))
            return _Resp("second")

        body, _ctype = _fetch("https://v6only.example/w", v6, 1, 64)
        self.assertEqual(body, b"second")
        self.assertEqual(seen, ["2620:0:863:ed1a::1", "2606:4700:4700::1111"])


def _keep(href: str) -> str:
    return href if str(href).startswith("https://") else ""


_NEWS = """<?xml version="1.0"?>
<rss><channel>
<item>
<title>Nvidia shares rise - Reuters</title>
<link>https://news.google.com/rss/articles/nvda-1</link>
<pubDate>Mon, 30 Nov 2026 15:04:00 GMT</pubDate>
<description>&lt;a href="https://news.google.com/rss/articles/nvda-1"&gt;NVDA last 142.10&lt;/a&gt;</description>
</item>
<item>
<title>Chip rally - AP</title>
<link>https://news.google.com/rss/articles/nvda-2</link>
<pubDate>Mon, 30 Nov 2026 14:00:00 GMT</pubDate>
<description>Broader chip shares moved.</description>
</item>
</channel></rss>
"""

_WIKI = json.dumps(
    {
        "pages": [
            {
                "key": "Raspberry_Pi",
                "title": "Raspberry Pi",
                "excerpt": 'A series of small <span class="searchmatch">computers</span>.',
            },
            {"key": "", "title": "", "excerpt": "skip"},
        ]
    }
)

_HN = json.dumps(
    {
        "hits": [
            {
                "title": "Raspberry Pi 5 notes",
                "url": "https://example.com/pi5",
                "story_text": "The new board shipped.",
                "created_at": "2026-11-29T12:00:00.000Z",
                "objectID": "11",
            },
            {
                "title": "Pi cluster",
                "url": "",
                "story_text": "",
                "created_at": "2026-11-28T08:30:00Z",
                "objectID": "22",
            },
        ]
    }
)

_LITE = """
<a class="result-link" href="https://example.com/nvda">NVDA quote</a>
<td class="result-snippet">Last close 141.20</td>
<a class="result-link" href="https://example.com/login">Sign in</a>
<td class="result-snippet">please sign in</td>
<a class="result-link" href="https://example.com/nvda-news">NVDA news</a>
<td class="result-snippet">Shares were higher.</td>
"""


class FeedParsers(unittest.TestCase):
    def test_each_feed_body_becomes_sources(self):
        cases = (
            (
                "news",
                parse_news_rss,
                _NEWS,
                "https://news.google.com/rss/articles/nvda-1",
                "NVDA last 142.10",
                "Nov 30, 2026 15:04 UTC",
            ),
            (
                "wiki",
                parse_wiki_search,
                _WIKI,
                "https://en.wikipedia.org/wiki/Raspberry_Pi",
                "A series of small computers.",
                "",
            ),
            (
                "hn",
                parse_hn_search,
                _HN,
                "https://example.com/pi5",
                "The new board shipped.",
                "Nov 29, 2026 12:00 UTC",
            ),
            (
                "ddg",
                parse_ddg_page,
                _LITE,
                "https://example.com/nvda",
                "Last close 141.20",
                "",
            ),
        )
        for name, parser, body, url, snippet, stamp in cases:
            rows = parser(body, 5, _keep, 120, 240)
            self.assertGreaterEqual(len(rows), 1, name)
            self.assertEqual(rows[0]["url"], url, name)
            self.assertIn(snippet, rows[0]["snippet"], name)
            if name == "news":
                self.assertEqual(rows[0].get("date"), "Nov 30")
                self.assertNotIn("15:04", rows[0]["snippet"])
            elif stamp:
                self.assertIn(stamp, rows[0]["snippet"], name)
            self.assertNotIn("<", rows[0]["snippet"], name)
        chopped = _NEWS[: _NEWS.rfind("</item>") + len("</item>")] + "<item><title>Cut"
        self.assertEqual(len(parse_news_rss(chopped, 5, _keep, 120, 240)), 2)
        wiki = parse_wiki_search(_WIKI, 5, _keep, 120, 240)
        self.assertEqual(len(wiki), 1)
        hn = parse_hn_search(_HN, 5, _keep, 120, 240)
        self.assertEqual(hn[1]["url"], "https://news.ycombinator.com/item?id=22")

    def test_lookup_uses_fixture_feeds_for_the_two_live_queries(self):
        previous = search._resolve
        search._resolve = lambda host: ["8.8.8.8"]

        def opener(request, timeout=None):
            self.assertEqual(request.get_header("User-agent"), search.USER_AGENT)
            self.assertLessEqual(timeout, SEARCH_TIMEOUT)
            url = request.full_url
            if "news.google.com/rss/search" in url:
                return _Resp(_NEWS, headers={"Content-Type": "application/rss+xml"})
            if "lite.duckduckgo.com" in url:
                return _Resp(_LITE)
            if "hn.algolia.com" in url:
                return _Resp(_HN, headers={"Content-Type": "application/json"})
            if "wikipedia.org" in url:
                return _Resp(_WIKI, headers={"Content-Type": "application/json"})
            raise AssertionError(url)

        try:
            for query in ("latest Nvidia stock price", "raspberry pi news"):
                result = lookup_web(query, opener=opener)
                self.assertEqual(result["status"], "ok", query)
                blob = json.dumps(result)
                self.assertNotIn("example.com/login", blob)
                self.assertIn("Nov 30", result["context"])
                self.assertNotIn("news.google.com", result["context"])
                if "stock" in query:
                    self.assertTrue(result["answer"].startswith("I couldn't"))
                    self.assertNotIn("$", result["answer"])
                    self.assertLessEqual(len(result["sources"]), 2)
                else:
                    self.assertGreaterEqual(len(result["sources"]), 3, query)
                    hosts = {item["url"].split("/")[2] for item in result["sources"]}
                    self.assertGreaterEqual(len(hosts), 2, query)
        finally:
            search._resolve = previous


class PageReads(unittest.TestCase):
    LIST_PAGE = (
        "<html><body><h1>Five painters</h1><h2>1. Claude Monet</h2>"
        "<h2>2. Edgar Degas</h2><script><h2>hidden</h2></script>"
        "<h3>Login</h3><p>text</p></body></html>"
    )

    def test_headings_carry_the_items_without_their_numbers(self):
        self.assertEqual(
            page_headings(self.LIST_PAGE, 200),
            "Five painters | Claude Monet | Edgar Degas | Login",
        )
        self.assertEqual(page_headings(self.LIST_PAGE, 20), "Five painters | Clau")

    def test_retrieval_reads_pages_in_one_round_after_one_search(self):
        calls = []

        def opener(request, timeout=None):
            url = request.full_url
            calls.append(url)
            if "lite.duckduckgo.com/lite" in url:
                return _Resp(_many_html())
            return _Resp(self.LIST_PAGE)

        found = lookup_web("painters", opener=opener, deep=True)
        searches = [url for url in calls if "duckduckgo.com" in url]
        self.assertEqual(len(searches), 1)
        self.assertIn("Claude Monet", found["context"])
        self.assertEqual(len(found["sources"]), DEFAULT_RESULTS)
        self.assertNotIn(
            "Claude Monet", lookup_web("painters x", opener=opener)["context"]
        )


class NamedSourceBesideSearch(unittest.TestCase):
    """A named source answers only when the web pages agree, or say nothing."""

    _FOUND = {
        "status": "ok",
        "sources": [
            {"title": "Vietnam", "url": "https://w.example/v", "source": "Wikidata"}
        ],
        "context": "x",
        "answer": "The capital of Vietnam is Hanoi. (Wikidata)",
    }
    _PAGE = {"title": "Vietnam", "url": "https://a.example/v", "snippet": "{}"}

    def _lookup(self, text, rows, found=None):
        with (
            mock.patch.object(search, "_direct", return_value=found or self._FOUND),
            mock.patch.object(search, "_collect", return_value=rows) as collect,
        ):
            return search.lookup_web(text, opener=object()), collect

    def test_the_answer_stands_when_the_pages_say_it(self):
        rows = [{**self._PAGE, "snippet": "Hanoi is the capital."}]
        found, _ = self._lookup("capital of Vietnam", rows)
        self.assertEqual(found, self._FOUND)

    def test_the_answer_stands_when_there_are_no_pages(self):
        found, _ = self._lookup("capital of Vietnam", [])
        self.assertEqual(found, self._FOUND)

    def test_the_pages_win_when_they_never_say_it(self):
        rows = [{**self._PAGE, "snippet": "Saigon is the largest city."}]
        found, _ = self._lookup("capital of Vietnam", rows)
        self.assertNotIn("answer", found)
        self.assertEqual(found["sources"][0]["url"], "https://a.example/v")

    def test_a_wikipedia_lead_is_one_more_source_not_the_answer(self):
        lead = {
            "status": "ok",
            "sources": [
                {
                    "title": "Vietnam (country overview)",
                    "url": "https://w.example/v",
                    "source": "Wikipedia",
                }
            ],
            "context": "Vietnam is a country.",
            "answer": "Vietnam is a country. (Wikipedia)",
        }
        rows = [{**self._PAGE, "snippet": "Hanoi is the capital."}]
        found, _ = self._lookup("capital of Vietnam", rows, lead)
        self.assertNotIn("answer", found)
        self.assertEqual(len(found["sources"]), 2)

    def test_a_failed_live_lookup_falls_to_the_pages(self):
        failed = {
            "status": "failed",
            "sources": [],
            "context": "",
            "answer": "no quote",
        }
        rows = [{**self._PAGE, "snippet": "It costs $499."}]
        found, collect = self._lookup("Apple stock price", rows, failed)
        self.assertNotIn("answer", found)
        collect.assert_called_once()

    def test_a_live_answer_does_not_wait_for_the_pages(self):
        live = {"status": "ok", "sources": [], "context": "", "answer": "49F"}
        found, collect = self._lookup("weather in Portland", [], live)
        self.assertEqual(found["answer"], "49F")
        collect.assert_not_called()
