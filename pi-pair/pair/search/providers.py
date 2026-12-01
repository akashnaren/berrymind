"""Optional sources behind one small interface, and the registry that lists them.

A provider has a name, `can_answer(query) -> confidence`, and `fetch(query,
opener, deadline) -> payload or None`, and a timeout. `retrieve` runs the
providers that can answer a line beside one general web search and merges what
they return; a provider that fails, times out, or is not confident leaves the
web search to answer. Nothing outside this file knows a provider by name.

Add a source by writing a `Provider` and listing it in `REGISTRY`. Disable one
with `PI_PAIR_SOURCES_OFF=name,name`. A request pins sources with its `sources`
field; unknown names are ignored.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from concurrent.futures import TimeoutError as FuturesTimeout
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

from pair.search import units
from pair.search.answer import (
    lead_sentences,
    name_words,
    news_answer,
    pick_place,
    pick_symbol,
    quote_from_stooq,
    quote_from_yahoo,
    rank_pages,
    render_quote,
    render_weather,
    stems,
)
from pair.search.html_text import parse_news_rss
from pair.search.lookup import (
    DEFAULT_RESULTS,
    PAGE_READ_CAP,
    SNIPPET_CAP,
    TITLE_CAP,
    TOTAL_BUDGET,
    _decode,
    _fetch,
    _pack,
    _session_get,
    _time_left,
    _unwrap,
    _wide_left,
)

MIN_CONFIDENCE = 0.5
LIVE_BUDGET = 7.0
MAX_TRIES = 5
HEDGE_S = 1.5
TOPIC_CAP = 520
WEATHER_TTL = 600.0
NEWS_URL = "https://news.google.com/rss/search"
FRANKFURTER = "https://api.frankfurter.dev/v1"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
WIKI_URL = "https://en.wikipedia.org/w/rest.php/v1/search/page"
WIKI_SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
YAHOO_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
YAHOO_SEARCH = "https://query1.finance.yahoo.com/v1/finance/search"
STOOQ_URL = "https://stooq.com/q/l/"
FORECAST_MISS = "I couldn't get the forecast right now."
QUOTE_MISS = "I couldn't get a live quote right now."

_WEATHER = re.compile(r"\b(?:weather|forecast)\b", re.I)
_CASUAL = re.compile(
    r"\b(?:nice|lovely|beautiful|good|bad|great)\s+weather\b|\bweather\s+on\b", re.I
)
_QUOTE = re.compile(
    r"\b(?:price|prices|quote|stock|stocks|share|shares|crypto)\b", re.I
)
_NEWS = re.compile(r"\b(?:news|headline|headlines)\b", re.I)
_MONEY = re.compile(r"\b(?:exchange rate|exchange|currency|convert|worth in)\b", re.I)
_TIME = re.compile(r"\btime\s+(?:is it\s+)?in\b|\bwhat time is it\b", re.I)
_WHERE = re.compile(
    r"\b(?:where(?:'s| is)|coordinates|latitude|longitude|address)\s+(?:of\s+|for\s+)?(?:the\s+)?",
    re.I,
)
_DOLLAR = "USD"
_CURRENCIES: dict = {"at": -1e9, "names": {}}
_NOMINATIM = {"at": 0.0}
# Words that frame a question without naming what it is about.
_FRAME = frozenset(
    "what whats what's which who is are was were the a an of for in at on to be "
    "it going how much does do tell me about show get give please latest current "
    "currently now today tonight tomorrow week this like live right closing "
    "weather forecast price prices quote quotes stock stocks share shares crypto".split()
)


@dataclass(frozen=True)
class Provider:
    name: str
    can_answer: Callable[[str], float]
    fetch: Callable[[str, object, float], dict | None]
    timeout: float = TOTAL_BUDGET
    final: bool = False  # live or listed: nothing on a page can confirm it
    miss: str = ""  # what to say when a final provider found nothing
    ttl: float | None = None  # how long its answer may be cached
    # Optional: the one named thing, exactly, with an `image` and a `note` when
    # it has them. List cards ask every provider that has one.
    lookup: Callable[[str, object, float], dict | None] | None = None


def _rest(text: str) -> str:
    """What is left of a question once its frame words are dropped."""
    words = re.findall(r"[\w.&'-]+", text or "")
    return " ".join(w for w in words if w.lower().strip(".'") not in _FRAME).strip(
        ".,'"
    )


def _entity(text: str) -> str:
    """The longest run of capitalized or numeric words after the first word. A
    bare number names nothing."""
    words = re.findall(r"[\w.&'-]+", text or "")
    best: list[str] = []
    run: list[str] = []
    for i, word in enumerate(words):
        if (word[:1].isupper() or word[:1].isdigit()) and (i or len(words) <= 2):
            run.append(word)
            if len(run) >= len(best):
                best = run
        else:
            run = []
    return "" if all(w[:1].isdigit() for w in best) else " ".join(best)


def _windows(query: str) -> list[str]:
    """Names to try for what a line asks about: the phrase after "in", "for" or
    "at" (else the line without its frame words), then that phrase with filler cut
    from its ends, so "tokyo rn" or "bitcoin rn pls" still finds the one name."""
    after = re.search(r"\b(?:in|for|at)\s+([^?!.]+)$", query, re.I)
    words = _rest(after[1] if after else query).split()
    found = [" ".join(words)]
    for cut in range(1, len(words)):
        found += [" ".join(words[:-cut]), " ".join(words[cut:])]
    return [n for n in dict.fromkeys(found) if n][:MAX_TRIES]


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
    rows = [row for row in rows or [] if isinstance(row, dict)]
    # The geocoder also matches alternate names, so a bigger town can come back
    # for a name it does not carry. Rows named as asked are the candidates.
    asked = set(name_words(name))
    named = [r for r in rows if set(name_words(r.get("name"))) <= asked]
    return named or rows


def _weather(query: str, opener, deadline: float) -> dict | None:
    """Open-Meteo forecast for the place the line names."""
    place = _rest(re.sub(r"[?!.]+", " ", query)) or "Fremont"
    day = 1 if "tomorrow" in query.lower() else 0
    picked = None
    for name in _windows(query) or [place]:
        picked = pick_place(_geocode(name, opener, deadline), name)
        if picked:
            break
    if not picked:
        return None
    params = {
        "latitude": picked["latitude"],
        "longitude": picked["longitude"],
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "timezone": "auto",
        "forecast_days": str(day + 1),
    }
    body, _ctype = _fetch_retry(
        FORECAST_URL + "?" + urlencode(params), opener, deadline
    )
    forecast = json.loads(body.decode("utf-8", "replace") or "{}")
    text = render_weather(picked, forecast if isinstance(forecast, dict) else {}, day)
    if not text:
        return None
    name = str(picked.get("name") or place)
    admin = str(picked.get("admin1") or "").strip()
    source = {
        "title": f"{name}, {admin}" if admin else name,
        "url": "https://open-meteo.com/",
        "source": "Open-Meteo",
    }
    return {"status": "ok", "sources": [source], "context": text, "answer": text}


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


def _priced(query: str, opener, deadline: float) -> dict | None:
    """A quote for the name the line asks about. None when Yahoo knows no such name."""
    symbol = ""
    for name in _windows(query):
        symbol = _symbol(name, opener, deadline)
        if symbol:
            break
    return _quote(symbol, opener, deadline) if symbol else None


def _headlines(query: str, opener, deadline: float) -> dict | None:
    """Google News headlines, as the answer."""
    url = (
        NEWS_URL
        + "?"
        + urlencode({"q": query, "hl": "en-US", "gl": "US", "ceid": "US:en"})
    )
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    found = parse_news_rss(
        _decode(body), DEFAULT_RESULTS, _unwrap, TITLE_CAP, SNIPPET_CAP
    )
    packed = _pack(found, DEFAULT_RESULTS) if found else None
    lines = news_answer(packed["sources"]) if packed else ""
    return {**packed, "answer": lines} if lines else None


def _wiki_page(name: str, opener, deadline: float) -> dict | None:
    """The page titled for `name`, or None: a near miss is another subject."""
    url = WIKI_URL + "?" + urlencode({"q": name, "limit": "5"})
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    pages = [p for p in json.loads(_decode(body) or "{}").get("pages") or [] if p]
    key = str((rank_pages(pages, name, "", name) or {}).get("key") or "").strip()
    if not key:
        return None
    link = WIKI_SUMMARY + quote(key.replace(" ", "_"), safe="()_-:'.")
    body, _ctype = _fetch(link, opener, _time_left(deadline), PAGE_READ_CAP)
    page = json.loads(_decode(body) or "{}")
    title = str(page.get("title") or key).strip()
    same = stems(re.sub(r"\s*\(.*?\)", "", title)) == stems(name)
    extract = " ".join(str(page.get("extract") or "").split())
    if page.get("type") == "disambiguation" or not extract or not same:
        return None
    thumb = page.get("thumbnail") or {}
    found = {
        "status": "ok",
        "sources": [
            {
                "title": title[:TITLE_CAP],
                "url": ((page.get("content_urls") or {}).get("desktop") or {}).get(
                    "page"
                )
                or "https://en.wikipedia.org/wiki/" + quote(key.replace(" ", "_")),
                "source": "Wikipedia",
            }
        ],
        "context": f"- {title}: {lead_sentences(extract, TOPIC_CAP)} (Wikipedia)",
        "note": str(page.get("description") or lead_sentences(extract, 90)),
    }
    if thumb.get("source"):
        found["image"] = {
            "url": thumb["source"],
            "width": thumb.get("width"),
            "height": thumb.get("height"),
        }
    return found


def _wikipedia(query: str, opener, deadline: float) -> dict | None:
    return _wiki_page(_entity(query), opener, deadline)


def _currency_codes(opener, deadline: float) -> dict[str, str]:
    """ISO code -> name from the ECB set Frankfurter serves. Cached for a day."""
    now = time.monotonic()
    if _CURRENCIES["at"] + 86400 < now:
        body, _ctype = _fetch(
            FRANKFURTER + "/currencies", opener, _time_left(deadline), PAGE_READ_CAP
        )
        _CURRENCIES.update(at=now, names=json.loads(_decode(body) or "{}"))
    return _CURRENCIES["names"]


def _currencies_in(query: str, names: dict[str, str]) -> list[str]:
    """Codes the line names, in order: a code as typed, a name, or a name word."""
    found: list[str] = []
    for word in re.findall(r"[A-Za-z]+", query):
        hits = [c for c in names if c.lower() == word.lower()]
        if not hits and len(word) >= 3:
            stem = word.lower().removesuffix("s")
            hits = [c for c, n in names.items() if stem in n.lower().split()]
        if len(hits) > 1:
            hits = [h for h in hits if h == _DOLLAR] if word.lower() == "dollar" else []
        if hits and hits[0] not in found:
            found.append(hits[0])
    return found


def _money(query: str) -> float:
    """Confidence that the line asks to convert money. Once the currency names
    are loaded, two of them and an amount or a cue say so; before that the cue alone."""
    cue = _MONEY.search(query) is not None
    names = _CURRENCIES["names"]
    if not names:
        return 0.6 if cue else 0.0
    pair = _currencies_in(query, names)
    return 0.9 if len(pair) >= 2 and (cue or re.search(r"\d", query)) else 0.0


def _exchange(query: str, opener, deadline: float) -> dict | None:
    """Frankfurter (ECB reference rates): "100 usd in eur", "euro to yen"."""
    names = _currency_codes(opener, deadline)
    pair = _currencies_in(query, names)
    if len(pair) < 2:
        return None
    given = re.search(r"\d[\d,]*(?:\.\d+)?", query)
    amount = float(given[0].replace(",", "")) if given else 1.0
    url = (
        FRANKFURTER
        + "/latest?"
        + urlencode({"amount": f"{amount:g}", "base": pair[0], "symbols": pair[1]})
    )
    body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    data = json.loads(_decode(body) or "{}")
    got = (data.get("rates") or {}).get(pair[1])
    if got is None:
        return None
    shown = f"{got:,.2f}" if got >= 1 else f"{got:.4g}"
    text = f"{amount:g} {pair[0]} = {shown} {pair[1]} (ECB rate, {data.get('date')})"
    source = {
        "title": "Frankfurter",
        "url": "https://frankfurter.dev/",
        "source": "ECB",
    }
    return {"status": "ok", "sources": [source], "context": text, "answer": text}


def _clock(query: str, opener, deadline: float) -> dict | None:
    """The local time in the place after "in", from the geocoder's timezone."""
    picked = None
    for name in _windows(query):
        rows = [r for r in _geocode(name, opener, deadline) if r.get("timezone")]
        picked = pick_place(rows, name) if rows else None
        if picked:
            break
    if not picked:
        return None
    now = datetime.now(ZoneInfo(picked["timezone"]))
    text = (
        f"It is {now:%-I:%M %p} on {now:%A, %b %-d} in {picked['name']}"
        f" ({picked['timezone']})."
    )
    source = {
        "title": picked["name"],
        "url": "https://open-meteo.com/",
        "source": "Open-Meteo",
    }
    return {"status": "ok", "sources": [source], "context": text, "answer": text}


_nominatim = threading.Lock()


def _located(query: str, opener, deadline: float) -> dict | None:
    """OpenStreetMap Nominatim: one search a second at most, per its usage policy."""
    place = re.sub(_WHERE, "", query).strip(" ?.!") or query
    with _nominatim:
        wait_s = _NOMINATIM["at"] + 1.1 - time.monotonic()
        if wait_s > 0:
            time.sleep(min(wait_s, 1.2))
        _NOMINATIM["at"] = time.monotonic()
        url = (
            NOMINATIM
            + "?"
            + urlencode(
                {"q": place, "format": "jsonv2", "limit": "1", "accept-language": "en"}
            )
        )
        body, _ctype = _fetch(url, opener, _time_left(deadline), PAGE_READ_CAP)
    rows = json.loads(_decode(body) or "[]")
    if not rows:
        return None
    hit = rows[0]
    lat, lon = float(hit["lat"]), float(hit["lon"])
    name = str(hit.get("display_name") or place)
    text = f"{name.split(',')[0]}: {abs(lat):.4f}°{'N' if lat >= 0 else 'S'}, {abs(lon):.4f}°{'E' if lon >= 0 else 'W'} (OpenStreetMap)"
    link = f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=15/{lat}/{lon}"
    source = {"title": name[:TITLE_CAP], "url": link, "source": "OpenStreetMap"}
    return {"status": "ok", "sources": [source], "context": text}


def _converted(query: str, opener, deadline: float) -> dict | None:
    text = units.convert(query)
    source = {"title": "Unit conversion", "url": "", "source": "local"}
    return (
        {"status": "ok", "sources": [source], "context": text, "answer": text}
        if text
        else None
    )


REGISTRY: tuple[Provider, ...] = (
    Provider(
        "weather",
        lambda q: 0.9 if _WEATHER.search(q) and not _CASUAL.search(q) else 0.0,
        _weather,
        LIVE_BUDGET,
        final=True,
        miss=FORECAST_MISS,
        ttl=WEATHER_TTL,
    ),
    Provider(
        "quote",
        lambda q: 0.9 if _QUOTE.search(q) and _rest(q) else 0.0,
        _priced,
        LIVE_BUDGET,
        final=True,
        miss=QUOTE_MISS,
    ),
    Provider("news", lambda q: 0.9 if _NEWS.search(q) else 0.0, _headlines, final=True),
    Provider(
        "wikipedia",
        lambda q: 0.7 if _entity(q) else 0.0,
        _wikipedia,
        lookup=_wiki_page,
    ),
    Provider(
        "currency",
        _money,
        _exchange,
        final=True,
        ttl=3600.0,
    ),
    Provider(
        "units",
        lambda q: 0.9 if units.asks(q) else 0.0,
        _converted,
        timeout=0.5,
        final=True,
    ),
    Provider(
        "time",
        lambda q: 0.9 if _TIME.search(q) else 0.0,
        _clock,
        final=True,
    ),
    Provider(
        "places",
        lambda q: 0.8 if _WHERE.search(q) else 0.0,
        _located,
        timeout=3.0,
    ),
)


def pinned(preferred) -> list[Provider]:
    """The enabled providers a request named. Unknown names are ignored."""
    names = {n for n in preferred or () if isinstance(n, str)}
    return [p for p in enabled() if p.name in names]


def enabled() -> list[Provider]:
    off = {n.strip() for n in os.environ.get("PI_PAIR_SOURCES_OFF", "").split(",")}
    return [p for p in REGISTRY if p.name not in off]


def select(query: str, preferred=()) -> list[Provider]:
    """Pinned providers when the request names any, else those that can answer."""
    return pinned(preferred) or [
        p for p in enabled() if p.can_answer(query) >= MIN_CONFIDENCE
    ]


def budget(query: str, preferred=()) -> float:
    return max([TOTAL_BUDGET, *(p.timeout for p in select(query, preferred))])


def answers_alone(query: str, preferred=()) -> bool:
    """A final provider will answer this line without the model."""
    return any(p.final for p in select(query, preferred))


def miss(query: str, preferred=()) -> str:
    return next((p.miss for p in select(query, preferred) if p.final and p.miss), "")


def keep_miss(query: str, found, preferred=()) -> dict:
    """A final source that found nothing still says so, in its own words."""
    found = dict(found) if isinstance(found, dict) else {"sources": [], "context": ""}
    if found.get("answer") or found.get("status") == "ok":
        return found
    line = miss(query, preferred)
    return {**found, "answer": line, "status": "failed"} if line else found


class Run:
    """One provider fetch on its own thread, held to the provider's timeout."""

    def __init__(self, provider: Provider, query: str, opener, deadline: float):
        self.provider = provider
        self.found: dict | None = None
        self.deadline = min(deadline, time.monotonic() + provider.timeout)
        self._thread = threading.Thread(
            target=self._go, args=(query, opener), name=provider.name, daemon=True
        )
        self._thread.start()

    def _go(self, query: str, opener) -> None:
        try:
            self.found = self.provider.fetch(query, opener, self.deadline)
        except Exception:
            self.found = None

    def result(self, within: float | None = None) -> dict | None:
        """The payload if it came back ok in time, else None. `within` bounds the
        wait without giving up on the run."""
        wait = self.deadline - time.monotonic()
        self._thread.join(max(0.0, wait if within is None else min(wait, within)))
        found = None if self._thread.is_alive() else self.found
        return found if found and found.get("status") == "ok" else None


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
    """Open the two Open-Meteo TLS sessions and load the currency names before a
    question spends the budget."""
    for url in _WARM_URLS:
        try:
            _session_get(url, 12.0, 8000)
        except Exception:
            continue
    try:
        _currency_codes(None, time.monotonic() + 8)
    except Exception:
        pass


def start_search_warm() -> None:
    threading.Thread(target=prewarm_sessions, name="search-warm", daemon=True).start()
