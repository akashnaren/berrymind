"""Web search for any question. Stdlib only. No API key.

pi4 calls this when pi2's search HTTP is down. pi2's /v1/search calls it directly.
Feed parsing lives in html_text. Address pinning and the page fetch stay here.
DuckDuckGo lite is the search; the instant-answer API backs up an empty page.
Named sources (weather, quotes, news, Wikipedia) are `providers`, run by
`retrieve`. Every hop uses the same honest user agent. Each fetch is capped at
3s and a search at 4s.
"""

from __future__ import annotations

import http.client
import json
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_address, ip_network
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    Request,
    build_opener,
)

from pair.search.answer import pack_results
from pair.search.html_text import page_headings, parse_ddg_page, plain_text
from pair.search.passages import best

DDG_LITE = "https://lite.duckduckgo.com/lite/"
DDG_HTML = "https://html.duckduckgo.com/html/"
INSTANT_URL = "https://api.duckduckgo.com/"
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
PAGE_CAP = 160000
PAGE_READ_S = 1.8
HEADINGS_CAP = 100
LEAD_CAP = 130
TEXT_CAP = 40000
MAX_REDIRECTS = 2
# CGNAT, including Tailscale. Python 3.12 does not mark this range private.
_CGNAT = ip_network("100.64.0.0/10")
_LOGIN = {"login", "signin", "sign-in", "auth"}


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
_SSL = ssl.create_default_context()
_SESSION_GUARD = threading.Lock()
_SESSION_LOCKS: dict[tuple, threading.RLock] = {}
_SESSIONS: dict[tuple, http.client.HTTPSConnection] = {}
_SESSION_MAX = 8


def _cache_key(text: str, pinned: str) -> str:
    """The folded query and the sources it was pinned to, so pins never share a row."""
    return pinned + "|" + text.casefold()


def _web_get(text: str, pinned: str = "") -> dict | None:
    text = _cache_key(text, pinned)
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


def _web_put(
    text: str, payload: dict, ttl: float | None = None, pinned: str = ""
) -> None:
    text = _cache_key(text, pinned)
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


def _read_pages(
    results: list[dict], opener, deadline: float, question: str = "", budget: int = 0
) -> list[dict]:
    """Fetch every result's page in parallel and keep what answers the question.

    With a question, each page is cut into passages and the best ones across all
    pages (`passages.best`) replace its snippet, most relevant page first. Without
    one, a page's headings follow its snippet and the pages with the most
    headings come first. A page that is slow, blocked, or empty keeps its snippet.
    """

    def read(item: dict) -> dict:
        try:
            body, ctype = _fetch(
                item["url"], opener, min(PAGE_READ_S, _time_left(deadline)), PAGE_CAP
            )
            html = _decode(body) if "html" in ctype else ""
        except Exception:
            return {**item, "heads": 0}
        heads = page_headings(html, HEADINGS_CAP) if html else ""
        return {
            **item,
            "heads": heads.count("|") if heads else 0,
            "_heads": heads,
            "_text": plain_text(html, TEXT_CAP) if question and html else "",
        }

    if not results:
        return results
    with ThreadPoolExecutor(max_workers=len(results)) as pool:
        read_all = list(pool.map(read, results))
    picked = best(
        question, {i: r.get("_text", "") for i, r in enumerate(read_all)}, budget
    )
    out = []
    for index, item in enumerate(read_all):
        heads = item.pop("_heads", "")
        item.pop("_text", None)
        kept = picked.get(index, [])
        lead = str(item.get("snippet") or "")[:LEAD_CAP].rsplit(" ", 1)[0]
        if kept:
            item["snippet"] = " ".join(text for _score, text in kept)
        elif heads:
            item["snippet"] = f"{lead} | {heads}".strip(" |")
        item["passages"] = len(kept)
        item["rank"] = max((score for score, _text in kept), default=0.0)
        out.append(item)
    return sorted(out, key=lambda item: -(item["rank"] + 0.05 * item.get("heads", 0)))


def _pack(results: list[dict], limit: int) -> dict:
    return pack_results(results, limit)


def web_results(text: str, opener, count: int, deadline: float) -> list[dict]:
    """Search results for a line. The instant-answer feed backs up an empty page."""
    try:
        results = _ddg(text, opener, min(MAX_RESULTS, count * 3), deadline)
    except Exception:
        results = []
    if not results and time.monotonic() < deadline:
        try:
            results = _instant(text, opener, count, deadline)
        except Exception:
            results = []
    return results
