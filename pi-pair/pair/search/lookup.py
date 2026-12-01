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
    STRUCTURED_BUDGET,
    WIKI_MISS,
    capital_from_summary,
    capital_place,
    capital_qid,
    entity_label,
    extract_fact,
    fact_subject,
    needs_longer_lookup,
    news_answer,
    news_query,
    pack_results,
    pick_place,
    pick_wikidata_id,
    quote_from_stooq,
    quote_from_yahoo,
    quote_miss,
    quote_symbols,
    render_capital,
    render_quote,
    render_weather,
    weather_place,
)
from pair.search.html_text import (
    parse_ddg_page,
    parse_hn_search,
    parse_news_rss,
    parse_wiki_search,
)

NEWS_URL = "https://news.google.com/rss/search"
WIKI_URL = "https://en.wikipedia.org/w/rest.php/v1/search/page"
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
HN_URL = "https://hn.algolia.com/api/v1/search"
DDG_LITE = "https://lite.duckduckgo.com/lite/"
DDG_HTML = "https://html.duckduckgo.com/html/"
INSTANT_URL = "https://api.duckduckgo.com/"
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
STOOQ_URL = "https://stooq.com/q/l/"
WIKIDATA_URL = "https://www.wikidata.org/w/api.php"
USER_AGENT = "BerryMind/1.0 (+https://github.com/akashnaren/berrymind)"
# One feed fetch. The whole set has to finish inside the turn budget.
SEARCH_TIMEOUT = 3
TOTAL_BUDGET = 4.0
QUERY_CAP = 240
DEFAULT_RESULTS = 3
MAX_RESULTS = 10
TITLE_CAP = 120
SNIPPET_CAP = 240
PAGE_READ_CAP = 32000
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
_KNOWLEDGE_HEADS = (
    "what is",
    "what's",
    "who is",
    "who's",
    "explain",
    "define",
    "describe",
    "how does",
    "why is",
    "why do",
    "tell me about",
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


def _web_get(text: str) -> dict | None:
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
            conn.timeout = timeout
            if getattr(conn, "sock", None) is not None:
                conn.sock.settimeout(timeout)
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            status = response.status
            loc = response.getheader("Location") or ""
            raw = response.read(cap + 1)
            ctype = (response.getheader("Content-Type") or "").split(";")[0]
            close = (response.getheader("Connection") or "").lower() == "close"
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
            conn.timeout = timeout
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            status = response.status
            loc = response.getheader("Location") or ""
            raw = response.read(cap + 1)
            ctype = (response.getheader("Content-Type") or "").split(";")[0]
            close = (response.getheader("Connection") or "").lower() == "close"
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


def _session_get(url: str, timeout: float, cap: int) -> tuple[bytes, str]:
    current = url
    for _hop in range(MAX_REDIRECTS + 1):
        kind, first, *rest = _session_once(current, timeout, cap)
        if kind == "body":
            return first, rest[0]
        current = first
    raise ValueError("redirect")


def _fetch(url: str, opener, timeout: float, cap: int, data=None) -> tuple[bytes, str]:
    if opener is None and data is None and _session_host(url):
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
    """News first for a fresh fact, Wikipedia for a topic, HN added for tech."""
    folded = " ".join((query or "").lower().split())
    words = set(_WORD.findall(folded))
    if words & _FRESH:
        names = ["news", "ddg"]
    elif folded.startswith(_KNOWLEDGE_HEADS):
        names = ["wiki", "ddg"]
    else:
        names = ["ddg"]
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


def _wiki(query: str, opener, limit: int, deadline: float) -> list[dict]:
    url = WIKI_URL + "?" + urlencode({"q": query, "limit": "5"})
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    return parse_wiki_search(_decode(body), limit, _unwrap, TITLE_CAP, SNIPPET_CAP)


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


_FEEDS = {"news": _news, "wiki": _wiki, "hn": _hn, "ddg": _ddg}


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


def _pack(results: list[dict], limit: int) -> dict:
    return pack_results(results, limit)


def _weather(place: str, opener, deadline: float) -> dict:
    """Open-Meteo forecast. A miss is a sentence, never a model guess."""
    try:
        geo_url = GEO_URL + "?" + urlencode({"name": place, "count": "5"})
        body, _ctype = _fetch(geo_url, opener, _wide_left(deadline), PAGE_READ_CAP)
        geo = json.loads(body.decode("utf-8", "replace") or "{}")
        picked = pick_place(geo.get("results") if isinstance(geo, dict) else [], place)
        if not picked:
            raise ValueError("no place")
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
                    "forecast_days": "1",
                }
            )
        )
        body, _ctype = _fetch(forecast_url, opener, _wide_left(deadline), PAGE_READ_CAP)
        forecast = json.loads(body.decode("utf-8", "replace") or "{}")
        text = render_weather(picked, forecast if isinstance(forecast, dict) else {})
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


def _quote(symbols: tuple[str, str], opener, deadline: float) -> dict | None:
    yahoo, stooq = symbols
    for fetch in (
        lambda: _yahoo(yahoo, opener, deadline),
        lambda: _stooq(stooq, opener, deadline),
    ):
        try:
            found = fetch()
        except Exception:
            found = None
        if found is not None:
            return found
    return None


def _wiki_fact(subject: str, opener, deadline: float) -> dict | None:
    """Search, then the REST summary. The sentence is copied, not rewritten."""
    url = WIKI_URL + "?" + urlencode({"q": subject, "limit": "1"})
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    data = json.loads(_decode(body) or "{}")
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not pages or not isinstance(pages[0], dict):
        return None
    title = str(pages[0].get("title") or pages[0].get("key") or "").strip()
    key = str(pages[0].get("key") or title).strip().replace(" ", "_")
    if not key:
        return None
    summary_url = WIKI_SUMMARY + quote(key, safe="()_-:'.")
    body, _ctype = _fetch(summary_url, opener, _time_left(deadline), PAGE_READ_CAP)
    summary = json.loads(_decode(body) or "{}")
    if not isinstance(summary, dict):
        return None
    sentence = extract_fact(subject, str(summary.get("extract") or ""))
    if not sentence:
        return None
    if sentence[-1] not in ".!?":
        sentence += "."
    text = sentence + " (Wikipedia)"
    desktop = (
        summary.get("content_urls")
        if isinstance(summary.get("content_urls"), dict)
        else {}
    )
    page = ""
    if isinstance(desktop.get("desktop"), dict):
        page = str(desktop["desktop"].get("page") or "")
    if not page:
        page = "https://en.wikipedia.org/wiki/" + quote(key, safe="()_-:'.")
    label = str(summary.get("title") or title)
    return {
        "status": "ok",
        "sources": [{"title": label[:TITLE_CAP], "url": page, "source": "Wikipedia"}],
        "context": text,
        "answer": text,
    }


def _wikidata(params: dict, opener, deadline: float) -> dict:
    url = WIKIDATA_URL + "?" + urlencode(params)
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    data = json.loads(_decode(body) or "{}")
    return data if isinstance(data, dict) else {}


def _capital(place: str, opener, deadline: float) -> dict | None:
    """wbsearchentities, then P36, then the capital's English label."""
    search = _wikidata(
        {
            "action": "wbsearchentities",
            "search": place,
            "language": "en",
            "format": "json",
            "limit": "5",
            "type": "item",
        },
        opener,
        deadline,
    )
    qid = pick_wikidata_id(search, place)
    if not qid:
        return None
    entity = _wikidata(
        {
            "action": "wbgetentities",
            "ids": qid,
            "props": "claims",
            "format": "json",
        },
        opener,
        deadline,
    )
    city_id = capital_qid(entity)
    if not city_id:
        return None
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
    text = render_capital(place, entity_label(label, city_id), "Wikidata")
    if not text:
        return None
    return {
        "status": "ok",
        "sources": [
            {
                "title": entity_label(label, city_id)[:TITLE_CAP],
                "url": "https://www.wikidata.org/wiki/" + city_id,
                "source": "Wikidata",
            }
        ],
        "context": text,
        "answer": text,
    }


def _wiki_capital(place: str, opener, deadline: float) -> dict | None:
    """The place's own page, not a search for the whole question."""
    url = WIKI_URL + "?" + urlencode({"q": place, "limit": "1"})
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    data = json.loads(_decode(body) or "{}")
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list) or not pages or not isinstance(pages[0], dict):
        return None
    title = str(pages[0].get("title") or pages[0].get("key") or "").strip()
    key = str(pages[0].get("key") or title).strip().replace(" ", "_")
    if not key:
        return None
    summary_url = WIKI_SUMMARY + quote(key, safe="()_-:'.")
    body, _ctype = _fetch(summary_url, opener, _time_left(deadline), PAGE_READ_CAP)
    summary = json.loads(_decode(body) or "{}")
    if not isinstance(summary, dict):
        return None
    text = capital_from_summary(place, str(summary.get("extract") or ""))
    if not text:
        return None
    desktop = (
        summary.get("content_urls")
        if isinstance(summary.get("content_urls"), dict)
        else {}
    )
    page = ""
    if isinstance(desktop.get("desktop"), dict):
        page = str(desktop["desktop"].get("page") or "")
    if not page:
        page = "https://en.wikipedia.org/wiki/" + quote(key, safe="()_-:'.")
    label = str(summary.get("title") or title)
    return {
        "status": "ok",
        "sources": [{"title": label[:TITLE_CAP], "url": page, "source": "Wikipedia"}],
        "context": text,
        "answer": text,
    }


def _direct(query: str, opener, limit: int, deadline: float) -> dict | None:
    place = weather_place(query)
    if place is not None:
        return _weather(place, opener, deadline)
    symbols = quote_symbols(query)
    if symbols is not None:
        quoted = _quote(symbols, opener, deadline)
        if quoted is not None:
            return quoted
        try:
            rows = _collect(query, opener, limit, deadline)
        except Exception:
            rows = []
        packed = _pack(rows, min(limit, 2)) if rows else _failed()
        packed["answer"] = quote_miss(packed.get("sources") or [])
        return packed
    subject = fact_subject(query)
    if subject:
        place = capital_place(subject)
        if place:
            found = None
            try:
                found = _capital(place, opener, deadline)
            except Exception:
                found = None
            if found is None:
                try:
                    found = _wiki_capital(place, opener, deadline)
                except Exception:
                    found = None
            if found is not None:
                return found
            return {
                "status": "failed",
                "sources": [],
                "context": "",
                "answer": WIKI_MISS,
            }
        try:
            found = _wiki_fact(subject, opener, deadline)
        except Exception:
            found = None
        if found is not None:
            return found
        return {"status": "failed", "sources": [], "context": "", "answer": WIKI_MISS}
    return None


def lookup_web(query: str, opener=None, *, limit: int | None = None) -> dict:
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
    budget = STRUCTURED_BUDGET if needs_longer_lookup(text) else TOTAL_BUDGET
    deadline = time.monotonic() + budget
    try:
        direct = _direct(text, opener, count, deadline)
    except Exception:
        direct = None
    if direct is not None:
        if cacheable:
            ttl = None
            if weather_place(text) and direct.get("status") == "ok":
                ttl = WEATHER_TTL
            _web_put(text, direct, ttl)
        return direct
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
    if not results:
        failed = _failed()
        if cacheable:
            _web_put(text, failed)
        return failed
    packed = _pack(results, count)
    if news_query(text):
        lines = news_answer(packed.get("sources") or [])
        if lines:
            packed["answer"] = lines
    if cacheable:
        _web_put(text, packed)
    return packed
