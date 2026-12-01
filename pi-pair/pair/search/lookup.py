"""Local public lookup for a canned-map miss. Stdlib only. No API key.

pi4 calls this when pi2's search HTTP is down. pi2's /v1/search calls it directly.
Neither path decodes. Feed parsing lives in html_text. Address pinning stays here.

Fresh lines ask Google News and DuckDuckGo lite. A topic asks Wikipedia and
DuckDuckGo lite. A technical line also asks Hacker News. The instant-answer
API is only used when those feeds return nothing. Every hop uses the same
honest user agent. Each feed fetch is capped at 3s and the set at 4s.
Weather and quotes may use 7s, and a forecast is kept for 10 minutes.
"""

from __future__ import annotations

import http.client
import json
import re
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from concurrent.futures import TimeoutError as FuturesTimeout
from ipaddress import ip_address, ip_network
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urljoin, urlparse
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    Request,
    build_opener,
)

from pair.search.answer import (
    FORECAST_MISS,
    LOOKUP_MISS,
    STRUCTURED_BUDGET,
    capital_qid,
    claim_values,
    coordinates,
    entity_label,
    extract_fact,
    lead_sentences,
    name_words,
    needs_longer_lookup,
    news_answer,
    pack_results,
    pick_entity,
    pick_place,
    pick_symbol,
    quote_from_stooq,
    quote_from_yahoo,
    quote_miss,
    rank_pages,
    render_attribute,
    render_capital,
    render_quote,
    render_weather,
    settled,
    stems,
    value_refs,
)
from pair.search.html_text import (
    page_headings,
    parse_ddg_page,
    parse_hn_search,
    parse_news_rss,
)
from pair.search.plan import MEASURES, Plan, news_query, understand

NEWS_URL = "https://news.google.com/rss/search"
WIKI_URL = "https://en.wikipedia.org/w/rest.php/v1/search/page"
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
WIKI_API = "https://en.wikipedia.org/w/api.php"
HN_URL = "https://hn.algolia.com/api/v1/search"
DDG_LITE = "https://lite.duckduckgo.com/lite/"
DDG_HTML = "https://html.duckduckgo.com/html/"
INSTANT_URL = "https://api.duckduckgo.com/"
# Height, depth and altitude are one dimension; Wikidata stores them as the
# signed "elevation above sea level" when the item has no property of its own.
VERTICAL_SIBLING = {
    "depth": "elevation",
    "height": "elevation",
    "altitude": "elevation",
}
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
YAHOO_SEARCH = "https://query1.finance.yahoo.com/v1/finance/search"
STOOQ_URL = "https://stooq.com/q/l/"
WIKIDATA_URL = "https://www.wikidata.org/w/api.php"
USER_AGENT = "BerryMind/1.0 (+https://github.com/akashnaren/berrymind)"
# One feed fetch. The whole set has to finish inside the turn budget.
SEARCH_TIMEOUT = 3
TOTAL_BUDGET = 4.0
HEDGE_S = 1.5
QUERY_CAP = 240
DEFAULT_RESULTS = 3
MAX_RESULTS = 10
TITLE_CAP = 120
SNIPPET_CAP = 240
PAGE_READ_CAP = 32000
PAGE_CAP = 160000
PAGE_READ_S = 1.8
HEADINGS_CAP = 100
LEAD_CAP = 130
ENTITY_CAP = 400000
TOPIC_CAP = 520
MAX_REDIRECTS = 2
# CGNAT, including Tailscale. Python 3.12 does not mark this range private.
_CGNAT = ip_network("100.64.0.0/10")
_LOGIN = {"login", "signin", "sign-in", "auth"}
_FRESH = frozenset(
    {
        "latest",
        "news",
        "today",
        "tonight",
        "yesterday",
        "weather",
        "forecast",
        "price",
        "prices",
        "stock",
        "stocks",
        "score",
        "scores",
        "current",
        "breaking",
    }
)
_TECH = frozenset(
    {
        "github",
        "python",
        "linux",
        "kernel",
        "npm",
        "rust",
        "javascript",
        "typescript",
        "compiler",
        "programming",
        "stackoverflow",
        "raspberry",
        "code",
        "bug",
        "cve",
    }
)
_WORD = re.compile(r"[a-z0-9]+")


class _NoFollow(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _PinnedHTTPConnection(http.client.HTTPConnection):
    """Connect to the address checked at resolve time. Do not look the name up again."""

    def __init__(
        self, host, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, *, pin: str, **kwargs
    ):
        self._pin = pin
        super().__init__(host, timeout=timeout, **kwargs)

    def connect(self):
        if not self._pin:
            raise OSError("unpinned host")
        saved = self.host
        self.host = self._pin
        try:
            super().connect()
        finally:
            self.host = saved


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Same pin as HTTP. The TLS name stays the original host."""

    def __init__(
        self, host, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, *, pin: str, **kwargs
    ):
        self._pin = pin
        super().__init__(host, timeout=timeout, **kwargs)

    def connect(self):
        if not self._pin:
            raise OSError("unpinned host")
        saved = self.host
        self.host = self._pin
        try:
            http.client.HTTPConnection.connect(self)
        finally:
            self.host = saved
        server_hostname = self._tunnel_host or saved
        self.sock = self._context.wrap_socket(
            self.sock, server_hostname=server_hostname
        )


class _PinHTTP(HTTPHandler):
    def http_open(self, req):
        pin = getattr(req, "pinned_ip", "") or ""

        def factory(host, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, **kwargs):
            return _PinnedHTTPConnection(host, timeout=timeout, pin=pin, **kwargs)

        return self.do_open(factory, req)


class _PinHTTPS(HTTPSHandler):
    def https_open(self, req):
        pin = getattr(req, "pinned_ip", "") or ""

        def factory(host, timeout=socket._GLOBAL_DEFAULT_TIMEOUT, **kwargs):
            return _PinnedHTTPSConnection(host, timeout=timeout, pin=pin, **kwargs)

        return self.do_open(factory, req, context=self._context)


_OPENER = build_opener(_NoFollow(), _PinHTTP(), _PinHTTPS())
_WEB_LOCK = threading.Lock()
_WEB_CACHE: dict[str, tuple[float, float, dict]] = {}
_WEB_MAX = 48
_WEB_OK_TTL = 90.0
_WEB_FAIL_TTL = 15.0
# A forecast that landed. The miss stays on the short failure TTL.
WEATHER_TTL = 600.0
_SSL = ssl.create_default_context()
_SESSION_GUARD = threading.Lock()
_SESSION_LOCKS: dict[tuple, threading.RLock] = {}
_SESSIONS: dict[tuple, http.client.HTTPSConnection] = {}
_SESSION_MAX = 8


def _cache_key(text: str) -> str:
    """The folded query and the kind of lookup it runs, so kinds never share a row."""
    return understand(text).cache_kind + "|" + text.casefold()


def _web_get(text: str) -> dict | None:
    text = _cache_key(text)
    now = time.monotonic()
    with _WEB_LOCK:
        row = _WEB_CACHE.get(text)
        if row is None:
            return None
        stored, ttl, payload = row
        if now - stored > ttl:
            _WEB_CACHE.pop(text, None)
            return None
        return json.loads(json.dumps(payload))


def _web_put(text: str, payload: dict, ttl: float | None = None) -> None:
    text = _cache_key(text)
    if ttl is None:
        ttl = _WEB_OK_TTL if payload.get("status") == "ok" else _WEB_FAIL_TTL
    with _WEB_LOCK:
        if len(_WEB_CACHE) >= _WEB_MAX and text not in _WEB_CACHE:
            _WEB_CACHE.clear()
        _WEB_CACHE[text] = (
            time.monotonic(),
            ttl,
            json.loads(json.dumps(payload)),
        )


def _failed() -> dict:
    return {"status": "failed", "sources": [], "context": ""}


def _result_limit(limit: int | None) -> int:
    """Default is a handful of links. Callers cannot ask past the hard cap."""
    if limit is None or isinstance(limit, bool) or not isinstance(limit, int):
        return DEFAULT_RESULTS
    if limit < 1:
        return 1
    if limit > MAX_RESULTS:
        return MAX_RESULTS
    return limit


def _address_blocked(ip) -> bool:
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    if ip.version == 4 and ip in _CGNAT:
        return True
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _literal_ip(host: str):
    try:
        return ip_address(host)
    except ValueError:
        return None


def _resolve(host: str) -> list[str]:
    """A and AAAA records. Tests replace this. An error is an empty list."""
    try:
        infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return []
    found: list[str] = []
    for info in infos:
        addr = str(info[4][0]).split("%", 1)[0]
        if addr and addr not in found:
            found.append(addr)
    return found


def _pins_for(url: str) -> list[str]:
    """Checked addresses, IPv4 first. Empty when any record is private or lookup fails."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        return []
    host = (parsed.hostname or "").lower().rstrip(".")
    if (
        not host
        or host == "localhost"
        or host.endswith(".local")
        or host.endswith(".localhost")
    ):
        return []
    literal = _literal_ip(host)
    if literal is not None:
        if _address_blocked(literal):
            return []
        return [str(literal)]
    addresses = _resolve(host)
    if not addresses:
        return []
    chosen: list[str] = []
    for addr in addresses:
        try:
            ip = ip_address(addr)
        except ValueError:
            return []
        if _address_blocked(ip):
            return []
        if addr not in chosen:
            chosen.append(addr)
    chosen.sort(key=lambda item: ip_address(item).version)
    return chosen


def _pin_for(url: str) -> str | None:
    """Preferred checked address, or None when any record is private or lookup fails."""
    pins = _pins_for(url)
    return pins[0] if pins else None


def _ipv6_pin(pin: str) -> bool:
    try:
        return ip_address(pin).version == 6
    except ValueError:
        return False


def _open_pinned(url: str, build, opener, timeout: float):
    """Open on the preferred pin. An IPv6 connect failure tries the next address.

    HTTPError is a response. An IPv4 connect failure stops the walk.
    """
    pins = _pins_for(url)
    if not pins:
        raise ValueError("blocked url")
    last = None
    for index, pin in enumerate(pins):
        request = build()
        request.pinned_ip = pin
        try:
            return _open(request, timeout, opener)
        except HTTPError as error:
            return error
        except (OSError, URLError) as error:
            last = error
            if not _ipv6_pin(pin) or index + 1 == len(pins):
                raise
    raise last or OSError("unpinned host")


def _public_http(url: str) -> bool:
    return _pin_for(url) is not None


def _login_url(url: str) -> bool:
    parts = [part for part in (urlparse(url).path or "").lower().split("/") if part]
    return any(part in _LOGIN for part in parts)


def _unwrap(href: str) -> str:
    href = (href or "").strip()
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    host = (parsed.netloc or "").lower()
    if "duckduckgo.com" in host and parsed.path.startswith("/l/"):
        target = (parse_qs(parsed.query).get("uddg") or [""])[0]
        href = target.strip()
        if href.startswith("//"):
            href = "https:" + href
    if "duckduckgo.com" in (urlparse(href).netloc or "").lower():
        return ""  # an ad redirect or the engine itself, not a result
    if not _public_http(href) or _login_url(href):
        return ""
    return href


def _header(headers, name: str) -> str:
    if headers is None or not hasattr(headers, "get"):
        return ""
    value = headers.get(name)
    if value is None:
        value = headers.get(name.lower())
    return str(value or "")


def _read_capped(response, cap: int) -> bytes:
    try:
        first = response.read(min(4096, cap))
    except TypeError:
        data = response.read()
        return data[:cap] if isinstance(data, bytes) else b""
    chunks = [first]
    total = len(first)
    while first and total < cap:
        first = response.read(min(4096, cap - total))
        if not first:
            break
        chunks.append(first)
        total += len(first)
    return b"".join(chunks)


def _close(response) -> None:
    close = getattr(response, "close", None)
    if close:
        close()


def _open(request, timeout: float, opener):
    if opener is not None:
        return opener(request, timeout=timeout)
    return _OPENER.open(request, timeout=timeout)


def _session_host(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    names = ("open-meteo.com", "finance.yahoo.com", "wikidata.org", "stooq.com")
    return any(host == name or host.endswith("." + name) for name in names)


def _session_lock(key: tuple) -> threading.RLock:
    with _SESSION_GUARD:
        lock = _SESSION_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _SESSION_LOCKS[key] = lock
        return lock


def _session_drop(key: tuple, conn) -> None:
    if _SESSIONS.get(key) is conn:
        _SESSIONS.pop(key, None)
    try:
        conn.close()
    except Exception:
        return


def _session_conn(key: tuple, host: str, timeout: float, pin: str):
    conn = _SESSIONS.get(key)
    reused = conn is not None
    if conn is None:
        if len(_SESSIONS) >= _SESSION_MAX:
            old_key, old = next(iter(_SESSIONS.items()))
            _SESSIONS.pop(old_key, None)
            try:
                old.close()
            except Exception:
                pass
        conn = _PinnedHTTPSConnection(host, timeout=timeout, pin=pin, context=_SSL)
        _SESSIONS[key] = conn
    return conn, reused


def _session_read(conn, path: str, headers: dict, timeout: float, cap: int):
    """One GET on an open connection. The caller decides whether to reuse it."""
    conn.timeout = timeout
    sock = getattr(conn, "sock", None)
    if sock is not None:
        sock.settimeout(timeout)
    conn.request("GET", path, headers=headers)
    response = conn.getresponse()
    status = response.status
    loc = response.getheader("Location") or ""
    raw = response.read(cap + 1)
    ctype = (response.getheader("Content-Type") or "").split(";")[0].strip().lower()
    close = (response.getheader("Connection") or "").lower() == "close"
    return status, loc, raw, ctype, close


def _session_once(url: str, timeout: float, cap: int):
    """One GET on a pinned keep-alive socket. ('redirect', url) or ('body', bytes, type)."""
    parsed = urlparse(url)
    host = parsed.hostname or ""
    if parsed.scheme != "https" or not host:
        raise ValueError("blocked url")
    port = parsed.port or 443
    pins = _pins_for(url)
    if not pins:
        raise ValueError("blocked url")
    pin = pins[0]
    path = parsed.path or "/"
    if parsed.query:
        path = path + "?" + parsed.query
    key = (host.lower(), port, pin)
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json,text/plain,*/*",
        "Connection": "keep-alive",
    }
    lock = _session_lock(key)
    with lock:
        with _SESSION_GUARD:
            conn, reused = _session_conn(key, host, timeout, pin)
        try:
            status, loc, raw, ctype, close = _session_read(
                conn, path, headers, timeout, cap
            )
        except (TimeoutError, socket.timeout):
            with _SESSION_GUARD:
                _session_drop(key, conn)
            raise
        except (OSError, http.client.HTTPException):
            with _SESSION_GUARD:
                _session_drop(key, conn)
            if not reused:
                raise
            with _SESSION_GUARD:
                conn, _reused = _session_conn(key, host, timeout, pin)
            status, loc, raw, ctype, close = _session_read(
                conn, path, headers, timeout, cap
            )
        if status in (301, 302, 303, 307, 308):
            if close:
                with _SESSION_GUARD:
                    _session_drop(key, conn)
            if not loc:
                raise ValueError("redirect")
            return ("redirect", urljoin(url, loc))
        if status != 200:
            with _SESSION_GUARD:
                _session_drop(key, conn)
            raise ValueError("http")
        if len(raw) > cap or close:
            with _SESSION_GUARD:
                _session_drop(key, conn)
            raw = raw[:cap]
        return ("body", raw, ctype.strip().lower())


_WARM_URLS = (
    GEO_URL + "?" + urlencode({"name": "Fremont", "count": "1"}),
    FORECAST_URL
    + "?"
    + urlencode(
        {
            "latitude": "37.55",
            "longitude": "-121.99",
            "current": "temperature_2m",
            "forecast_days": "1",
        }
    ),
)


def prewarm_sessions() -> None:
    """Open the two Open-Meteo TLS sessions before a question spends the budget."""
    for url in _WARM_URLS:
        try:
            _session_get(url, 12.0, 8000)
        except Exception:
            continue


def start_search_warm() -> None:
    threading.Thread(target=prewarm_sessions, name="search-warm", daemon=True).start()


def _session_get(url: str, timeout: float, cap: int) -> tuple[bytes, str]:
    current = url
    for _hop in range(MAX_REDIRECTS + 1):
        kind, first, *rest = _session_once(current, timeout, cap)
        if kind == "body":
            return first, rest[0]
        current = first
    raise ValueError("redirect")


def _fetch(
    url: str, opener, timeout: float, cap: int, data=None, pooled: bool = True
) -> tuple[bytes, str]:
    if pooled and opener is None and data is None and _session_host(url):
        return _session_get(url, timeout, cap)
    current = url
    redirects = 0
    while True:
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/rss+xml,application/xml,application/json,text/plain,*/*",
        }
        payload = None
        if data is not None and redirects == 0:
            payload = urlencode(data).encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"

        def build(target=current, payload=payload, headers=headers):
            return Request(target, data=payload, headers=headers)

        response = _open_pinned(current, build, opener, timeout)
        status = getattr(response, "status", None)
        if status is None:
            status = getattr(response, "code", 200)
        headers_out = getattr(response, "headers", {}) or {}
        if status in (301, 302, 303, 307, 308):
            loc = _header(headers_out, "Location")
            _close(response)
            if not loc or redirects >= MAX_REDIRECTS:
                raise ValueError("redirect")
            current = urljoin(current, loc)
            redirects += 1
            continue
        if status != 200:
            _close(response)
            raise ValueError("http")
        ctype = _header(headers_out, "Content-Type").split(";")[0].strip().lower()
        try:
            body = _read_capped(response, cap)
        finally:
            _close(response)
        return body, ctype


def _decode(body: bytes) -> str:
    return body.decode("utf-8", "replace")


def _time_left(deadline: float) -> float:
    left = deadline - time.monotonic()
    if left <= 0.05:
        raise TimeoutError("budget")
    return min(float(SEARCH_TIMEOUT), left)


def _wide_left(deadline: float) -> float:
    """Weather and quotes may spend the whole 7s on one TLS handshake."""
    left = deadline - time.monotonic()
    if left <= 0.05:
        raise TimeoutError("budget")
    return left


def _providers(query: str) -> list[str]:
    """News first for a fresh fact, HN added for tech."""
    words = set(_WORD.findall(" ".join((query or "").lower().split())))
    names = ["news", "ddg"] if words & _FRESH else ["ddg"]
    if words & _TECH:
        names.append("hn")
    return names


def _news(query: str, opener, limit: int, deadline: float) -> list[dict]:
    url = (
        NEWS_URL
        + "?"
        + urlencode({"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    )
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    return parse_news_rss(_decode(body), limit, _unwrap, TITLE_CAP, SNIPPET_CAP)


def _hn(query: str, opener, limit: int, deadline: float) -> list[dict]:
    url = HN_URL + "?" + urlencode({"query": query})
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    return parse_hn_search(_decode(body), limit, _unwrap, TITLE_CAP, SNIPPET_CAP)


def _ddg(query: str, opener, limit: int, deadline: float) -> list[dict]:
    """Lite GET. HTML POST only when that GET fails, which is the bot wall."""
    url = DDG_LITE + "?" + urlencode({"q": query})
    try:
        body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    except Exception:
        if deadline - time.monotonic() <= 0.4:
            return []
        try:
            body, _ctype = _fetch(
                DDG_HTML, opener, _time_left(deadline), PAGE_READ_CAP, {"q": query}
            )
        except Exception:
            return []
    return parse_ddg_page(_decode(body), limit, _unwrap, TITLE_CAP, SNIPPET_CAP)


_FEEDS = {"news": _news, "hn": _hn, "ddg": _ddg}


def _collect(query: str, opener, limit: int, deadline: float) -> list[dict]:
    names = _providers(query)
    box: dict[str, list] = {}

    def run(name: str) -> None:
        try:
            box[name] = _FEEDS[name](query, opener, limit, deadline)
        except Exception:
            box[name] = []

    if len(names) == 1:
        run(names[0])
    else:
        threads = [
            threading.Thread(target=run, args=(name,), daemon=True) for name in names
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            left = deadline - time.monotonic()
            if left <= 0:
                break
            thread.join(left)
    found: list[dict] = []
    seen: set[str] = set()
    for name in names:
        for item in box.get(name) or []:
            url = str(item.get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            found.append(item)
            if len(found) >= limit:
                return found
    return found


def _instant(query: str, opener, limit: int, deadline: float) -> list[dict]:
    url = (
        INSTANT_URL
        + "?"
        + urlencode(
            {"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}
        )
    )
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    data = json.loads(body.decode("utf-8", "replace") or "{}")
    found: list[dict] = []
    abstract = str(data.get("AbstractText") or "").strip()
    abstract_url = _unwrap(str(data.get("AbstractURL") or ""))
    if abstract and abstract_url:
        heading = str(data.get("Heading") or abstract_url).strip() or abstract_url
        found.append(
            {
                "title": heading[:TITLE_CAP],
                "url": abstract_url,
                "snippet": abstract[:SNIPPET_CAP],
            }
        )
    for topic in data.get("RelatedTopics") or []:
        if len(found) >= limit:
            break
        if not isinstance(topic, dict):
            continue
        url = _unwrap(str(topic.get("FirstURL") or ""))
        text = str(topic.get("Text") or "").strip()
        if url and text:
            found.append(
                {"title": text[:TITLE_CAP], "url": url, "snippet": text[:SNIPPET_CAP]}
            )
    return found[:limit]


def _read_pages(results: list[dict], opener, deadline: float) -> list[dict]:
    """Add each result's page headings after its snippet, fetched in parallel,
    and put the pages with the most headings first.

    A snippet describes a page; a page that lists things names them in its
    headings. A page that is slow, blocked, or has none keeps its snippet.
    """

    def read(item: dict) -> dict:
        try:
            body, ctype = _fetch(
                item["url"], opener, min(PAGE_READ_S, _time_left(deadline)), PAGE_CAP
            )
            heads = (
                page_headings(_decode(body), HEADINGS_CAP) if "html" in ctype else ""
            )
        except Exception:
            return item
        if not heads:
            return item
        lead = str(item.get("snippet") or "")[:LEAD_CAP].rsplit(" ", 1)[0]
        return {
            **item,
            "snippet": f"{lead} | {heads}".strip(" |"),
            "heads": heads.count("|"),
        }

    if not results:
        return results
    with ThreadPoolExecutor(max_workers=len(results)) as pool:
        read_all = list(pool.map(read, results))
    return sorted(read_all, key=lambda item: -item.get("heads", 0))


def _pack(results: list[dict], limit: int) -> dict:
    return pack_results(results, limit)


def _fetch_retry(url: str, opener, deadline: float) -> tuple[bytes, str]:
    """A cold handshake can hang for seconds. Start a second try if the first
    has not answered in HEDGE_S (or failed), and take whichever answers first."""

    def attempt(pooled: bool) -> tuple[bytes, str]:
        left = _wide_left(deadline)
        return _fetch(url, opener, left, PAGE_READ_CAP, pooled=pooled)

    pool = ThreadPoolExecutor(max_workers=2)
    try:
        tries = [pool.submit(attempt, True)]
        done, _pending = wait(tries, timeout=HEDGE_S)
        if not done or tries[0].exception() is not None:
            if deadline - time.monotonic() > 0.5:
                # The pooled socket may be the one that hangs; the retry opens its own.
                tries.append(pool.submit(attempt, False))
        error: BaseException = TimeoutError("budget")
        try:
            for finished in as_completed(
                tries, timeout=max(0.1, deadline - time.monotonic())
            ):
                try:
                    return finished.result()
                except Exception as failed:
                    error = failed
        except FuturesTimeout:
            pass
        raise error
    finally:
        pool.shutdown(wait=False)


def _geocode(name: str, opener, deadline: float) -> list[dict]:
    url = GEO_URL + "?" + urlencode({"name": name, "count": "10"})
    body, _ctype = _fetch_retry(url, opener, deadline)
    geo = json.loads(body.decode("utf-8", "replace") or "{}")
    rows = geo.get("results") if isinstance(geo, dict) else []
    return [row for row in rows or [] if isinstance(row, dict)]


def _alias_places(place: str, opener, deadline: float) -> list[dict]:
    """Geocoder candidates for the names Wikidata gives what `place` is an alias of.

    The geocoder matches names, so "LA" finds a village called La. Wikidata's
    alias search finds the notable thing (Los Angeles); its label geocodes to a city.
    """
    try:
        hits = _wd_search(place, "item", opener, deadline)
    except Exception:
        return []
    names = {str(h.get("label") or ""): 0 for h in hits}
    names.pop("", None)
    names = [n for n in names if n.casefold() != place.casefold()][:4]

    def rows(name: str) -> list[dict]:
        try:
            return _geocode(name, opener, deadline)
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=max(1, len(names))) as pool:
        return [row for found in pool.map(rows, names) for row in found]


def _weather(place: str, opener, deadline: float, day: int = 0) -> dict:
    """Open-Meteo forecast. A miss is a sentence, never a model guess."""
    try:
        rows = _geocode(place, opener, deadline)
        picked = pick_place(rows, place)
        if not settled(picked):
            picked = pick_place(rows + _alias_places(place, opener, deadline), place)
        if not picked:
            picked = _located(place, opener, deadline)
        forecast_url = (
            FORECAST_URL
            + "?"
            + urlencode(
                {
                    "latitude": picked["latitude"],
                    "longitude": picked["longitude"],
                    "current": "temperature_2m,weather_code",
                    "daily": (
                        "temperature_2m_max,temperature_2m_min,"
                        "precipitation_probability_max"
                    ),
                    "temperature_unit": "fahrenheit",
                    "wind_speed_unit": "mph",
                    "timezone": "auto",
                    "forecast_days": str(day + 1),
                }
            )
        )
        body, _ctype = _fetch_retry(forecast_url, opener, deadline)
        forecast = json.loads(body.decode("utf-8", "replace") or "{}")
        text = render_weather(
            picked, forecast if isinstance(forecast, dict) else {}, day
        )
        if not text:
            raise ValueError("empty forecast")
    except Exception:
        return {
            "status": "failed",
            "sources": [],
            "context": "",
            "answer": FORECAST_MISS,
        }
    name = str(picked.get("name") or place)
    admin = str(picked.get("admin1") or "").strip()
    label = f"{name}, {admin}" if admin else name
    return {
        "status": "ok",
        "sources": [
            {
                "title": label,
                "url": "https://open-meteo.com/",
                "source": "Open-Meteo",
            }
        ],
        "context": text,
        "answer": text,
    }


def _quote_payload(meta: dict, source: str, url: str) -> dict | None:
    text = render_quote(meta, source)
    if not text:
        return None
    title = str(meta.get("shortName") or meta.get("symbol") or source)
    return {
        "status": "ok",
        "sources": [{"title": title[:TITLE_CAP], "url": url, "source": source}],
        "context": text,
        "answer": text,
    }


def _yahoo(symbol: str, opener, deadline: float) -> dict | None:
    url = YAHOO_URL + symbol + "?" + urlencode({"interval": "1d", "range": "1d"})
    body, _ctype = _fetch(url, opener, _wide_left(deadline), PAGE_READ_CAP)
    meta = quote_from_yahoo(_decode(body))
    if not meta:
        return None
    page = "https://finance.yahoo.com/quote/" + symbol
    return _quote_payload(meta, "Yahoo Finance", page)


def _stooq(symbol: str, opener, deadline: float) -> dict | None:
    url = (
        STOOQ_URL
        + "?"
        + urlencode({"s": symbol, "f": "sd2t2ohlcv", "h": "", "e": "csv"})
    )
    body, _ctype = _fetch(url, opener, _wide_left(deadline), PAGE_READ_CAP)
    meta = quote_from_stooq(_decode(body))
    if not meta:
        return None
    return _quote_payload(meta, "Stooq", "https://stooq.com/q/?s=" + symbol)


def _symbol(ask: str, opener, deadline: float) -> str | None:
    """Yahoo's own search turns a company or coin name into its ticker.

    "" means Yahoo found nothing by that name. None means Yahoo did not answer.
    """
    ticker = ask if ask.isalpha() and ask.isupper() and len(ask) <= 5 else ""
    try:
        query = {"q": ask, "quotesCount": "6", "newsCount": "0"}
        url = YAHOO_SEARCH + "?" + urlencode(query)
        body, _ctype = _fetch(url, opener, _wide_left(deadline), PAGE_READ_CAP)
        return pick_symbol(json.loads(_decode(body) or "{}"), ask) or ticker
    except Exception:
        return ticker or None


def _quote(symbol: str, opener, deadline: float) -> dict | None:
    fetches = [lambda: _yahoo(symbol, opener, deadline)]
    if symbol.isalpha():
        stooq = symbol.lower() + ".us"
        fetches.append(lambda: _stooq(stooq, opener, deadline))
    for fetch in fetches:
        try:
            found = fetch()
        except Exception:
            found = None
        if found is not None:
            return found
    return None


def _wiki_page(
    query: str,
    subject: str,
    opener,
    deadline: float,
    phrase: str = "",
    intro: bool = False,
) -> dict | None:
    """The page for what the question is about, chosen by title rather than search order.

    `intro` reads the whole opening section, which is where a figure lives;
    the summary is only its first paragraph.
    """
    url = WIKI_URL + "?" + urlencode({"q": query, "limit": "5"})
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    pages = [p for p in json.loads(_decode(body) or "{}").get("pages") or [] if p]
    best = rank_pages(pages, subject, phrase, query)
    key = str((best or {}).get("key") or "").strip().replace(" ", "_")
    if not key:
        return None
    if intro:
        params = {
            "action": "query",
            "prop": "extracts",
            "exintro": "1",
            "explaintext": "1",
            "redirects": "1",
            "titles": key,
            "format": "json",
        }
        body, _ctype = _fetch(
            WIKI_API + "?" + urlencode(params),
            opener,
            _time_left(deadline),
            PAGE_READ_CAP,
        )
        found = (json.loads(_decode(body) or "{}").get("query") or {}).get(
            "pages"
        ) or {}
        page = next((p for p in found.values() if isinstance(p, dict)), {})
    else:
        body, _ctype = _fetch(
            WIKI_SUMMARY + quote(key, safe="()_-:'."),
            opener,
            _time_left(deadline),
            PAGE_READ_CAP,
        )
        page = json.loads(_decode(body) or "{}")
    page["key"] = key
    return page if isinstance(page, dict) else None


def _wiki_source(page: dict, text: str, answer: bool) -> dict:
    title = str(page.get("title") or page["key"]).strip()
    link = ((page.get("content_urls") or {}).get("desktop") or {}).get("page")
    link = link or "https://en.wikipedia.org/wiki/" + quote(page["key"], safe="()_-:'.")
    found = {
        "status": "ok",
        "sources": [{"title": title[:TITLE_CAP], "url": link, "source": "Wikipedia"}],
        "context": text,
    }
    return {**found, "answer": text} if answer else found


def _wiki_fact(plan: Plan, opener, deadline: float) -> dict | None:
    """The sentence of the best page that holds the asked attribute, copied not rewritten."""
    phrase = f"{plan.attr} of {plan.entity}"
    ask = phrase if plan.attr in MEASURES else plan.query
    page = _wiki_page(ask, plan.entity, opener, deadline, phrase=phrase, intro=True)
    if not page:
        return None
    sentence = extract_fact(
        phrase, " ".join(str(page.get("extract") or "").split()), plan.numeric
    )
    if not sentence:
        return None
    return _wiki_source(page, sentence.rstrip(".!?") + ". (Wikipedia)", True)


def _wiki_topic(plan: Plan, opener, deadline: float) -> dict | None:
    """The opening sentences of the Wikipedia page for a topic.

    "What is X" is answered with them as they are. "How" and "why" questions
    hand them to the model as notes. No page, a disambiguation page, or a page
    whose title is not the topic is a miss, so the model is not given an
    article about something else.
    """
    topic = plan.entity
    page = _wiki_page(topic, topic, opener, deadline)
    if not page:
        return None
    title = str(page.get("title") or page["key"]).strip()
    extract = " ".join(str(page.get("extract") or "").split())
    same = stems(re.sub(r"\s*\(.*?\)", "", title)) == stems(topic)
    if page.get("type") == "disambiguation" or not extract or not same:
        return None
    if plan.attr != "explain":
        return _wiki_source(page, lead_sentences(extract, 330) + " (Wikipedia)", True)
    return _wiki_source(
        page, f"- {title}: {lead_sentences(extract, TOPIC_CAP)} (Wikipedia)", False
    )


def _answer_types(question: str) -> set[str]:
    """What kind of value the question word asks for."""
    first = question.split(" ", 1)[0].casefold()
    return {
        "who": {"wikibase-entityid"},
        "when": {"time"},
        "how": {"quantity"},
    }.get(first, set())


def _attribute(plan: Plan, opener, deadline: float) -> dict | None:
    """One property of one entity, both found by Wikidata's own label search.

    The entity is the hit labeled like the subject (else the most widely
    linked); the property is the first search hit whose label holds the asked
    word and that the entity has, with a value of the kind the question word
    asks for. A numeric question may also use a property known by that name
    (height for elevation).
    """
    sibling = VERTICAL_SIBLING.get(plan.attr)
    asks = [(plan.entity, "item"), (plan.attr, "property")]
    asks += [(sibling, "property")] if sibling else []
    with ThreadPoolExecutor(max_workers=len(asks)) as pool:
        items, props, *more = pool.map(
            lambda ask: _wd_search(ask[0], ask[1], opener, deadline), asks
        )
    props = props + [r for rows in more for r in rows if r not in props]
    exact = [r for r in items if stems(r.get("label")) == stems(plan.entity)]
    pool_ids = [str(r["id"]) for r in exact or items if r.get("id")]
    if not pool_ids or not props:
        return None
    sizes = _sitelinks(pool_ids, opener, deadline) if len(pool_ids) > 1 else {}
    qid = max(pool_ids, key=lambda i: sizes.get(i, 0))
    words = name_words(plan.attr)
    kinds = _answer_types(plan.query) | ({"quantity"} if plan.numeric else set())

    def named(row: dict) -> bool:
        return any(w[:5] in str(row.get("label") or "").casefold() for w in words)

    ranked = sorted(
        (r for r in props if named(r)),
        key=lambda r: (
            str(r.get("label")).casefold() != plan.attr,
            len(str(r.get("label"))),
        ),
    )
    ranked += [r for r in props if not named(r)] if "quantity" in kinds else []
    pids = [str(r["id"]) for r in ranked if r.get("id")]

    def claims(pid: str) -> dict:
        try:
            # A series (population) is large; its preferred claim is small.
            body = _claims(qid, pid, opener, deadline, "preferred")
            return (
                body if claim_values(body, pid) else _claims(qid, pid, opener, deadline)
            )
        except Exception:
            return {}

    with ThreadPoolExecutor(max_workers=max(1, len(pids))) as pool:
        bodies = list(pool.map(claims, pids))
    for pid, body in zip(pids, bodies):
        values = [v for v in claim_values(body, pid) if not kinds or v["type"] in kinds]
        if values:
            break
    else:
        return None
    labels = _labels([qid, pid, *value_refs(values)], opener, deadline)
    name = labels.get(qid) or plan.entity
    text = render_attribute(name, labels.get(pid) or plan.attr, values, labels)
    if not text:
        return None
    source = {"title": name[:TITLE_CAP], "url": "https://www.wikidata.org/wiki/" + qid}
    return {
        "status": "ok",
        "sources": [{**source, "source": "Wikidata"}],
        "context": text,
        "answer": text,
    }


def _wikidata(params: dict, opener, deadline: float, cap: int = PAGE_READ_CAP) -> dict:
    url = WIKIDATA_URL + "?" + urlencode(params)
    body, _ctype = _fetch(url, opener, _time_left(deadline), cap)
    data = json.loads(_decode(body) or "{}")
    return data if isinstance(data, dict) else {}


def _sitelinks(ids, opener, deadline: float) -> dict[str, int]:
    """How many wikis carry each entity: the cheapest notability signal."""
    both = _wikidata(
        {
            "action": "wbgetentities",
            "ids": "|".join(ids),
            "props": "sitelinks",
            "format": "json",
        },
        opener,
        deadline,
        ENTITY_CAP,
    )
    entities = both.get("entities") or {}
    return {qid: len(row.get("sitelinks") or {}) for qid, row in entities.items()}


def _labels(ids, opener, deadline: float) -> dict[str, str]:
    body = _wikidata(
        {
            "action": "wbgetentities",
            "ids": "|".join(dict.fromkeys(ids)),
            "props": "labels",
            "languages": "en",
            "format": "json",
        },
        opener,
        deadline,
    )
    rows = body.get("entities") or {}
    return {
        qid: str(((row.get("labels") or {}).get("en") or {}).get("value") or "")
        for qid, row in rows.items()
    }


def _wd_search(term: str, kind: str, opener, deadline: float) -> list[dict]:
    found = _wikidata(
        {
            "action": "wbsearchentities",
            "search": term,
            "language": "en",
            "format": "json",
            "limit": "5",
            "type": kind,
        },
        opener,
        deadline,
    )
    return [row for row in found.get("search") or [] if isinstance(row, dict)]


def _claims(qid: str, prop: str, opener, deadline: float, rank: str = "") -> dict:
    params = {"action": "wbgetclaims", "entity": qid, "property": prop}
    if rank:
        params["rank"] = rank
    return _wikidata({**params, "format": "json"}, opener, deadline, ENTITY_CAP)


def _entity(
    place: str, prop: str, opener, deadline: float
) -> tuple[str, dict, str] | None:
    """Wikidata's label and alias search, then the best hit that has `prop`.

    A hit counts when it carries the property (a capital, a coordinate), so a
    language or a band named like the place is skipped. Sitelinks break ties.
    """
    hits = _wd_search(place, "item", opener, deadline)
    ids = [str(row["id"]) for row in hits if row.get("id")]

    def claims(qid: str) -> dict:
        try:
            return _claims(qid, prop, opener, deadline)
        except Exception:
            return {}

    with ThreadPoolExecutor(max_workers=max(1, len(ids))) as pool:
        bodies = dict(zip(ids, pool.map(claims, ids)))
    held = {qid: (body.get("claims") or {}).get(prop) for qid, body in bodies.items()}
    have = [qid for qid, rows in held.items() if rows]
    sizes = _sitelinks(have, opener, deadline) if len(have) > 1 else {}
    best = pick_entity(ids, held, sizes)
    if not best:
        return None
    label = next((str(r.get("label") or "") for r in hits if r.get("id") == best), "")
    return best, bodies[best], label


def _located(place: str, opener, deadline: float) -> dict:
    """A place Open-Meteo's geocoder does not know by name, from its Wikidata coordinate."""
    found = _entity(place, "P625", opener, deadline)
    point = coordinates(found[1].get("claims")) if found else None
    if not found or not point:
        raise ValueError("no place")
    return {"name": found[2] or place, "latitude": point[0], "longitude": point[1]}


def _capital(place: str, opener, deadline: float) -> dict | None:
    found = _entity(place, "P36", opener, deadline)
    if not found:
        return None
    city_id = capital_qid(found[1])
    label = _wikidata(
        {
            "action": "wbgetentities",
            "ids": city_id,
            "props": "labels",
            "languages": "en",
            "format": "json",
        },
        opener,
        deadline,
    )
    city = entity_label(label, city_id)
    text = render_capital(place, city, "Wikidata")
    if not text:
        return None
    return {
        "status": "ok",
        "sources": [
            {
                "title": city[:TITLE_CAP],
                "url": "https://www.wikidata.org/wiki/" + city_id,
                "source": "Wikidata",
            }
        ],
        "context": text,
        "answer": text,
    }


def _priced(plan: Plan, opener, limit: int, deadline: float) -> dict | None:
    """A quote. None when Yahoo knows no such name, so the web can answer."""
    symbol = _symbol(plan.entity, opener, deadline)
    if symbol == "":
        return None
    quoted = _quote(symbol, opener, deadline) if symbol else None
    if quoted is not None:
        return quoted
    try:
        rows = _collect(plan.query, opener, limit, deadline)
    except Exception:
        rows = []
    packed = _pack(rows, min(limit, 2)) if rows else _failed()
    packed["answer"] = quote_miss(packed.get("sources") or [])
    return packed


def _direct(plan: Plan, opener, limit: int, deadline: float) -> dict | None:
    """Retrieve from the source the plan names. None sends the line to web search."""
    if plan.kind == "weather":
        return _weather(plan.entity, opener, deadline, plan.day)
    if plan.kind == "quote":
        return _priced(plan, opener, limit, deadline)
    if plan.kind == "capital":
        try:
            return _capital(plan.entity, opener, deadline)
        except Exception:
            return {**_failed(), "answer": LOOKUP_MISS}
    if plan.kind == "fact":
        for fetch in (_attribute, _wiki_fact):
            try:
                found = fetch(plan, opener, deadline)
            except Exception:
                found = None
            if found is not None:
                return found
        return None
    if plan.kind == "topic":
        try:
            return _wiki_topic(plan, opener, deadline)
        except Exception:
            return None
    return None


def _agrees(found: dict, question: str, results: list[dict]) -> bool:
    """A named source's answer stands when the web pages say its value.

    The value is what the answer adds to the question: its numbers, which must
    all appear, or else its capitalized words after the first, of which one
    must. No pages, or no value to check, agrees.
    """
    if not results:
        return True
    said = re.sub(r"\([^)]*\)\s*$", "", str(found.get("answer") or "").strip())
    asked = set(re.findall(r"\w+", question.casefold()))
    body = said.split(None, 1)[1] if " " in said else ""
    numbers = {n.replace(",", "") for n in re.findall(r"\d[\d,]*", body)} - asked
    names = {n.casefold() for n in re.findall(r"[A-Z]\w+", body)} - asked
    pages = " ".join(f"{r.get('title', '')} {r.get('snippet', '')}" for r in results)
    pages = re.sub(r"(?<=\d),(?=\d)", "", pages).casefold()
    if numbers:
        return all(n in pages for n in numbers)
    return not names or any(n in pages for n in names)


def _lead(found: dict) -> dict:
    """A Wikipedia page the lookup read, as one more search result."""
    source = (found.get("sources") or [{}])[0]
    return {
        "title": source.get("title", ""),
        "url": source.get("url", ""),
        "snippet": str(found.get("context") or "")[:SNIPPET_CAP],
    }


def _search(text: str, opener, count: int, deadline: float) -> list[dict]:
    """Search results for a line. The instant-answer feed backs up an empty page."""
    wide = min(MAX_RESULTS, max(count * 3, count))
    try:
        results = _collect(text, opener, wide, deadline)
    except Exception:
        results = []
    if not results and time.monotonic() < deadline:
        try:
            results = _instant(text, opener, count, deadline)
        except Exception:
            results = []
    return results


def _named_outcome(direct, question: str, results: list[dict]):
    """(answer, results): the named source's answer when it stands, else None
    and the results, with a Wikipedia page it read added as one more result."""
    if direct is None:
        return None, results
    ok = direct.get("status") == "ok"
    wikidata = ok and (direct["sources"] or [{}])[0].get("source") == "Wikidata"
    if not results or (wikidata and _agrees(direct, question, results)):
        return direct, results
    return None, [_lead(direct), *results] if ok and not wikidata else results


def lookup_web(
    query: str, opener=None, *, limit: int | None = None, deep: bool | None = None
) -> dict:
    """One web search for any question. A named source (Wikidata, a Wikipedia
    page) runs beside it and answers only when the pages agree; a live weather
    or quote answers at once, since no page can confirm a live number."""
    text = " ".join((query or "").split())[:QUERY_CAP]
    if not text:
        return _failed()
    count = _result_limit(limit)
    # Callers that pass an opener (tests, one-off fetches) always hit the network.
    cacheable = opener is None and limit is None
    if cacheable:
        cached = _web_get(text)
        if cached is not None:
            return cached
    plan = understand(text)
    budget = STRUCTURED_BUDGET if needs_longer_lookup(text) else TOTAL_BUDGET
    deadline = time.monotonic() + budget
    side: dict = {}

    def named() -> None:
        try:
            side["found"] = _direct(plan, opener, count, deadline)
        except Exception:
            side["found"] = None

    named_thread = None
    if plan.structured:
        if plan.kind in ("weather", "quote"):
            named()
            if (side.get("found") or {}).get("status") == "ok":
                if cacheable:
                    ttl = WEATHER_TTL if plan.kind == "weather" else None
                    _web_put(text, side["found"], ttl)
                return side["found"]
        else:
            named_thread = threading.Thread(target=named, daemon=True)
            named_thread.start()
    results = _search(text, opener, count, deadline)
    if named_thread is not None:
        named_thread.join(max(0.0, deadline - time.monotonic()))
    direct, results = _named_outcome(side.get("found"), plan.query, results)
    if direct is not None:
        if cacheable:
            _web_put(text, direct)
        return direct
    if not results:
        failed = _failed()
        if cacheable:
            _web_put(text, failed)
        return failed
    news = news_query(text)
    # A caller that injects an opener supplies only the search page.
    deep = opener is None if deep is None else deep
    if deep and not news:
        results = _read_pages(results, opener, deadline)
    packed = _pack(results, count)
    if news:
        lines = news_answer(packed.get("sources") or [])
        if lines:
            packed["answer"] = lines
    if cacheable:
        _web_put(text, packed)
    return packed
