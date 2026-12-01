"""Deterministic weather, quotes, and grounded news lines. No network.

The lookup fetches the JSON. This module only classifies a question and
turns a fixture or a response body into the sentence the page shows.
"""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

NEWS_PREDICT = 120
NOTE_SNIPPET = 160
IDENTITY = (
    "I'm BerryMind, a private assistant running on a small cluster of "
    "Raspberry Pis. Ask me anything."
)
QUOTE_MISS = "I couldn't get a live quote right now."
FORECAST_MISS = "I couldn't get the forecast right now."
LOOKUP_MISS = "I couldn't look that up right now."
# News stays on a 3s fetch and a 4s lookup. Weather and quotes get 7s on the
# node that runs them. The mesh read and the chat join sit just above that.
STRUCTURED_BUDGET = 7.0
DIRECT_READ_S = 8.0
DIRECT_BUDGET_S = 8.5

_WHO = re.compile(r"^(?:who|what) are you(?: anyway)?[?!.]*$", re.I)
_WEATHER = re.compile(r"\b(?:weather|forecast)\b", re.I)
_CASUAL = re.compile(
    r"\b(?:nice|lovely|beautiful|good|bad|great)\s+weather\b|\bweather\s+on\b",
    re.I,
)
_PLACE = re.compile(
    r"\b(?:what'?s|what is|whats|the|today|tonight|tomorrow|now|current|"
    r"please|weather|forecast|like|in|for|at|this|week|how|is|it|going|"
    r"to|be|tell|me|about|show|latest)\b",
    re.I,
)
_QUOTE_WORD = re.compile(
    r"\b(?:price|prices|quote|stock|stocks|share|shares|crypto)\b",
    re.I,
)
_NEWS_WORD = re.compile(r"\b(?:news|headline|headlines)\b", re.I)
_FACT_OF = re.compile(
    r"^(?:what|who)\s+(?:is|was|are|were)\s+(?:the\s+)?(.+?\s+of\s+\S.*?)\s*$",
    re.I,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_STOP = frozenset({"the", "a", "an", "of", "is", "was", "are", "were"})
_FACT = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?"
    r"|\d+\.\d+"
    r"|\b\d{2,}\b"
    r"|\d+\s?%"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b",
    re.I,
)
_NOTE_LINE = re.compile(r"^\s*note\s*:", re.I)
_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
# Yahoo symbol, then the Stooq symbol used only when Yahoo returns nothing.
_NAMES = {
    "nvidia": ("NVDA", "nvda.us"),
    "nvda": ("NVDA", "nvda.us"),
    "apple": ("AAPL", "aapl.us"),
    "aapl": ("AAPL", "aapl.us"),
    "microsoft": ("MSFT", "msft.us"),
    "msft": ("MSFT", "msft.us"),
    "google": ("GOOGL", "googl.us"),
    "alphabet": ("GOOGL", "googl.us"),
    "googl": ("GOOGL", "googl.us"),
    "amazon": ("AMZN", "amzn.us"),
    "amzn": ("AMZN", "amzn.us"),
    "meta": ("META", "meta.us"),
    "tesla": ("TSLA", "tsla.us"),
    "tsla": ("TSLA", "tsla.us"),
    "bitcoin": ("BTC-USD", "btc.v"),
    "btc": ("BTC-USD", "btc.v"),
    "ethereum": ("ETH-USD", "eth.v"),
    "eth": ("ETH-USD", "eth.v"),
}


def news_query(text: str) -> bool:
    return _NEWS_WORD.search(text or "") is not None


_ASK = re.compile(r"(?i)^(?:what(?:'s|\s+is|s)|which\s+is)\s+")
_CAPITAL_OF = re.compile(r"(?i)^(?:the\s+)?capital(?:\s+city)?\s+of\s+(.+)$")
_CAPITAL_OF_X = re.compile(r"(?i)^(.+?)\s+capital(?:\s+city)?$")
_NOT_PLACES = frozenset(
    {"venture", "working", "human", "social", "financial", "risk", "private", "equity"}
)
# Compact name -> what Wikidata and Open-Meteo know the place as.
_PLACES = {
    "usa": "United States",
    "us": "United States",
    "america": "United States",
    "unitedstates": "United States",
    "unitedstatesofamerica": "United States",
    "uk": "United Kingdom",
    "britain": "United Kingdom",
    "greatbritain": "United Kingdom",
    "unitedkingdom": "United Kingdom",
    "uae": "United Arab Emirates",
    "nyc": "New York",
    "sf": "San Francisco",
    "la": "Los Angeles",
}
_THE = frozenset({"United States", "United Kingdom", "United Arab Emirates"})


def canonical_place(place: str) -> str:
    """Strip punctuation and a leading 'the', then expand abbreviations."""
    text = " ".join((place or "").split()).strip(" ?!.,;:\"'")
    text = re.sub(r"(?i)^the\s+", "", text)
    return _PLACES.get(re.sub(r"[^a-z]", "", text.lower()), text)


def fact_subject(query: str) -> str:
    """The 'X of Y' in a short what/who question. Empty for everything else."""
    text = " ".join((query or "").split()).strip("?!.,;:\"'")
    if not text or len(text) > 80 or news_query(text):
        return ""
    core = re.sub(r"(?i)^the\s+", "", _ASK.sub("", text))
    if capital_place(core) and len(core.split()) <= 8:
        return core
    match = _FACT_OF.match(text)
    if not match:
        return ""
    subject = " ".join(match.group(1).split()).strip("?!.,;:\"'")
    if not subject or len(subject) > 60 or len(subject.split()) > 8:
        return ""
    return subject


def needs_longer_lookup(query: str) -> bool:
    """Weather and quotes do two fetches. News and chat stay on the 4s budget."""
    return weather_place(query) is not None or quote_symbols(query) is not None


def direct_miss(query: str) -> str:
    if weather_place(query) is not None:
        return FORECAST_MISS
    if quote_symbols(query) is not None:
        return QUOTE_MISS
    return ""


def keep_direct_miss(query: str, found) -> dict:
    """A timed-out weather or quote lookup still shows its honest sentence."""
    if not isinstance(found, dict):
        found = {"status": "failed", "sources": [], "context": ""}
    if str(found.get("answer") or "").strip():
        return found
    line = direct_miss(query)
    if not line:
        return found
    copied = dict(found)
    copied["answer"] = line
    if copied.get("status") not in ("ok", "failed"):
        copied["status"] = "failed"
    return copied


def identity_line(prompt: str) -> str:
    if _WHO.match(" ".join((prompt or "").split())):
        return IDENTITY
    return ""


def weather_place(query: str) -> str | None:
    """Place to forecast, or None when this is not a forecast question."""
    text = " ".join((query or "").split())
    if not text or not _WEATHER.search(text) or _CASUAL.search(text):
        return None
    place = _PLACE.sub(" ", text)
    place = re.sub(r"[?!.]+", " ", place)
    place = " ".join(place.split())
    return canonical_place(place) or "Fremont"


def quote_symbols(query: str) -> tuple[str, str] | None:
    """(Yahoo symbol, Stooq symbol) for a stock or crypto price question."""
    raw = " ".join((query or "").split())
    folded = raw.lower()
    if not raw or not _QUOTE_WORD.search(folded):
        return None
    for name, pair in _NAMES.items():
        if re.search(rf"\b{re.escape(name)}\b", folded):
            return pair
    ticker = re.search(r"\b([A-Z]{1,5})\b", raw)
    if ticker and re.search(
        r"\b(?:stock|stocks|share|shares|price|prices|quote)\b", folded
    ):
        symbol = ticker.group(1)
        return symbol, symbol.lower() + ".us"
    return None


def pick_place(results, asked: str) -> dict | None:
    """US match first. Bare Fremont is Fremont, California."""
    rows = [
        row
        for row in results or []
        if isinstance(row, dict) and row.get("latitude") is not None
    ]
    if not rows:
        return None
    us = [row for row in rows if str(row.get("country_code") or "").upper() == "US"]
    pool = us or rows
    if asked.strip().lower() == "fremont":
        for row in pool:
            name = str(row.get("name") or "").lower()
            admin = str(row.get("admin1") or "").lower()
            if name == "fremont" and admin == "california":
                return row
    return pool[0]


def condition_words(code) -> str:
    try:
        number = int(code)
    except (TypeError, ValueError):
        return "unknown conditions"
    if number == 0:
        return "clear"
    if number == 1:
        return "mainly clear"
    if number == 2:
        return "partly cloudy"
    if number == 3:
        return "overcast"
    if number in (45, 48):
        return "foggy"
    if 51 <= number <= 57:
        return "drizzle"
    if 61 <= number <= 67:
        return "rain"
    if 71 <= number <= 77:
        return "snow"
    if 80 <= number <= 82:
        return "rain showers"
    if number in (85, 86):
        return "snow showers"
    if 95 <= number <= 99:
        return "a thunderstorm"
    return "unknown conditions"


def _whole(value) -> str:
    try:
        return str(int(round(float(value))))
    except (TypeError, ValueError):
        return ""


def _money(value, hint: int) -> str:
    places = hint if 0 <= hint <= 6 else 2
    try:
        return f"{float(value):,.{places}f}"
    except (TypeError, ValueError):
        return ""


def render_weather(place: dict, forecast: dict) -> str:
    """One sentence from an Open-Meteo forecast. Empty when the temp is missing."""
    current = forecast.get("current") if isinstance(forecast, dict) else None
    if not isinstance(current, dict):
        return ""
    temp = _whole(current.get("temperature_2m"))
    if not temp:
        return ""
    name = str((place or {}).get("name") or "There").strip() or "There"
    admin = str((place or {}).get("admin1") or "").strip()
    where = f"{name}, {admin}" if admin else name
    words = condition_words(current.get("weather_code"))
    daily = forecast.get("daily") if isinstance(forecast.get("daily"), dict) else {}
    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    rains = daily.get("precipitation_probability_max") or []
    high = _whole(highs[0]) if highs else ""
    low = _whole(lows[0]) if lows else ""
    rain = _whole(rains[0]) if rains else ""
    sentence = f"{where}: {temp}°F and {words}."
    extra = []
    if high != "" and low != "":
        extra.append(f"high {high}°F, low {low}°F")
    if rain != "":
        extra.append(f"{rain}% chance of rain")
    if extra:
        sentence += " Today: " + ", ".join(extra) + "."
    return sentence + " (Open-Meteo)"


def _clock(meta: dict) -> str:
    stamp = meta.get("regularMarketTime")
    zone = str(meta.get("exchangeTimezoneName") or "UTC")
    try:
        moment = datetime.fromtimestamp(int(stamp), tz=ZoneInfo(zone))
    except (TypeError, ValueError, OSError, OverflowError):
        return ""
    month = _MONTHS[moment.month - 1]
    hour = moment.hour % 12 or 12
    suffix = "AM" if moment.hour < 12 else "PM"
    label = moment.tzname() or zone
    return f"{month} {moment.day}, {moment.year} {hour}:{moment.minute:02d} {suffix} {label}"


def render_quote(meta: dict, source: str = "Yahoo Finance") -> str:
    """Price, change when the feed has a previous close, time, and source."""
    if not isinstance(meta, dict):
        return ""
    price = meta.get("regularMarketPrice")
    shown = _money(price, int(meta.get("priceHint") or 2))
    if not shown:
        return ""
    symbol = str(meta.get("symbol") or "").strip() or "It"
    text = f"{symbol} is ${shown}"
    previous = meta.get("chartPreviousClose")
    try:
        delta = float(price) - float(previous)
    except (TypeError, ValueError):
        delta = None
    if delta is not None:
        word = "up" if delta >= 0 else "down"
        moved = _money(abs(delta), int(meta.get("priceHint") or 2))
        text += f", {word} ${moved}"
        try:
            text += f" ({abs(float(meta.get('regularMarketChangePercent'))):.2f}%)"
        except (TypeError, ValueError):
            pass
    when = _clock(meta)
    if when:
        text += f", as of {when}"
    return text + f". ({source})"


def quote_from_yahoo(body: str) -> dict | None:
    try:
        data = json.loads(body or "{}")
    except json.JSONDecodeError:
        return None
    chart = data.get("chart") if isinstance(data, dict) else None
    result = chart.get("result") if isinstance(chart, dict) else None
    if not isinstance(result, list) or not result or not isinstance(result[0], dict):
        return None
    meta = result[0].get("meta")
    return meta if isinstance(meta, dict) else None


def quote_from_stooq(body: str) -> dict | None:
    """Close from a Stooq CSV row. No change: the file has no previous close."""
    try:
        rows = list(csv.DictReader(io.StringIO(body or "")))
    except csv.Error:
        return None
    if not rows:
        return None
    row = rows[0]
    close = str(row.get("Close") or "").strip()
    if not close or close.upper() == "N/D":
        return None
    symbol = str(row.get("Symbol") or "").split(".", 1)[0]
    when = " ".join(part for part in (row.get("Date"), row.get("Time")) if part)
    stamp = 0
    try:
        parsed = datetime.fromisoformat(when.replace(" ", "T")).replace(
            tzinfo=timezone.utc
        )
        stamp = int(parsed.timestamp())
    except ValueError:
        stamp = 0
    meta = {
        "symbol": symbol,
        "regularMarketPrice": close,
        "priceHint": 2,
        "exchangeTimezoneName": "UTC",
    }
    if stamp:
        meta["regularMarketTime"] = stamp
    return meta


def norm_title(title: str) -> str:
    text = re.sub(r"\s+-\s+.*$", "", (title or "").lower())
    return re.sub(r"[^a-z0-9]+", "", text)


def _google_news(url: str) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    return host == "news.google.com" or host.endswith(".news.google.com")


def _mon_day(value: str) -> str:
    text = " ".join((value or "").split())
    match = re.match(
        r"(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}",
        text,
        re.I,
    )
    if not match:
        return ""
    month, day = match.group(0).split()
    return f"{month[:1].upper()}{month[1:3].lower()} {int(day)}"


def headline(item: dict) -> str:
    title = " ".join(str(item.get("title") or "").split())
    source = " ".join(str(item.get("source") or "").split())
    date = _mon_day(str(item.get("date") or ""))
    bits = ", ".join(part for part in (source, date) if part)
    if bits:
        return f"- {title} ({bits})"
    url = str(item.get("url") or "")
    if url and not _google_news(url):
        return f"- {title} ({url})"
    return f"- {title}"


def note_line(item: dict) -> str:
    line = headline(item)
    title = " ".join(str(item.get("title") or "").split())
    source = " ".join(str(item.get("source") or "").split())
    snippet = " ".join(str(item.get("snippet") or "").split())
    if title and snippet.lower().startswith(title.lower()):
        snippet = snippet[len(title) :].strip(" -:|")
    if source and snippet.lower() in {source.lower(), ""}:
        snippet = ""
    snippet = snippet[:NOTE_SNIPPET]
    if snippet and not _google_news(snippet):
        return f"{line}: {snippet}"
    return line


def dedupe(items, limit: int) -> list[dict]:
    seen: set[str] = set()
    rows = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        key = norm_title(str(item.get("title") or "")) or str(item.get("url") or "")
        if not key or key in seen:
            continue
        seen.add(key)
        rows.append(item)
        if len(rows) >= limit:
            break
    return rows


def pack_results(results, limit: int) -> dict:
    rows = dedupe(results, limit)
    lines = ["Web search notes."]
    sources = []
    for item in rows:
        title = str(item.get("title") or item.get("url") or "")[:120]
        url = str(item.get("url") or "")
        source = {"title": title, "url": url}
        name = str(item.get("source") or "").strip()
        date = _mon_day(str(item.get("date") or ""))
        if name:
            source["source"] = name[:80]
        if date:
            source["date"] = date
        sources.append(source)
        lines.append(note_line({**item, "title": title, "date": date}))
    return {"status": "ok", "sources": sources, "context": "\n".join(lines)}


def news_answer(sources) -> str:
    """Top headlines only. The model does not rewrite them."""
    lines = []
    for item in dedupe(sources, 3):
        line = headline(item)
        if line not in ("-", "- "):
            lines.append(line)
    return "\n".join(lines)


def _words(text: str) -> list[str]:
    return [
        word
        for word in re.findall(r"[a-z0-9]+", (text or "").lower())
        if word not in _STOP and len(word) > 2
    ]


def capital_place(subject: str) -> str:
    """The place in 'capital of X'. Empty for any other fact."""
    text = " ".join((subject or "").split())
    match = _CAPITAL_OF.match(text) or _CAPITAL_OF_X.match(text)
    if not match or match.group(1).lower() in _NOT_PLACES:
        return ""
    return canonical_place(match.group(1))


def render_capital(place: str, capital: str, source: str) -> str:
    name = " ".join((place or "").split())
    city = " ".join((capital or "").split()).strip(" .")
    if not name or not city:
        return ""
    article = "the " if name in _THE else ""
    return f"The capital of {article}{name} is {city}. ({source})"


def pick_wikidata_id(payload, place: str) -> str:
    """Prefer the country or state whose label is the place, not a territory."""
    rows = payload.get("search") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        return ""
    wanted = " ".join((place or "").lower().split())
    exact = []
    other = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        qid = str(row.get("id") or "")
        label = str(row.get("label") or "")
        if not qid or not label:
            continue
        if label.lower() == wanted:
            exact.append(row)
        else:
            other.append(row)
    pool = exact or other
    for hint in ("country", "state of", "constituent country"):
        for row in pool:
            if hint in str(row.get("description") or "").lower():
                return str(row["id"])
    return str(pool[0]["id"]) if pool else ""


def _snak_id(claim: dict) -> str:
    snak = claim.get("mainsnak") if isinstance(claim.get("mainsnak"), dict) else {}
    value = snak.get("datavalue") if isinstance(snak.get("datavalue"), dict) else {}
    data = value.get("value") if isinstance(value.get("value"), dict) else {}
    return str(data.get("id") or "")


def _p36(claims) -> str:
    """Preferred P36, else the first normal one. Deprecated ranks are skipped."""
    rows = claims.get("P36") if isinstance(claims, dict) else None
    if not isinstance(rows, list):
        return ""
    normal = ""
    for claim in rows:
        if not isinstance(claim, dict):
            continue
        qid = _snak_id(claim)
        if not qid or claim.get("rank") == "deprecated":
            continue
        if claim.get("rank") == "preferred":
            return qid
        if not normal:
            normal = qid
    return normal


def capital_qid(payload) -> str:
    """P36 from a wbgetclaims body, or from a wbgetentities body."""
    if not isinstance(payload, dict):
        return ""
    found = _p36(payload.get("claims"))
    if found:
        return found
    entities = (
        payload.get("entities") if isinstance(payload.get("entities"), dict) else {}
    )
    for entity in entities.values():
        if not isinstance(entity, dict):
            continue
        found = _p36(entity.get("claims"))
        if found:
            return found
    return ""


def entity_label(payload, qid: str = "") -> str:
    entities = payload.get("entities") if isinstance(payload, dict) else None
    if not isinstance(entities, dict):
        return ""
    entity = entities.get(qid) if qid else None
    if not isinstance(entity, dict):
        for item in entities.values():
            if isinstance(item, dict):
                entity = item
                break
    if not isinstance(entity, dict):
        return ""
    labels = entity.get("labels") if isinstance(entity.get("labels"), dict) else {}
    english = labels.get("en") if isinstance(labels.get("en"), dict) else {}
    return str(english.get("value") or "")


def capital_from_wikidata(place: str, search, entity, label) -> str:
    city_id = capital_qid(entity)
    city = entity_label(label, city_id)
    if not pick_wikidata_id(search, place) or not city:
        return ""
    return render_capital(place, city, "Wikidata")


def extract_fact(subject: str, extract: str) -> str:
    """One sentence from a Wikipedia extract that names the asked attribute."""
    attribute, _, target = (subject or "").lower().partition(" of ")
    attr_words = _words(attribute)
    target_words = _words(target)
    if not attr_words:
        return ""
    best = ""
    best_key = (-1, -1, 0)
    for index, sentence in enumerate(_SENTENCE.split(extract or "")):
        text = " ".join(sentence.split())
        if not text:
            continue
        low = text.lower()
        attr_hit = sum(word in low for word in attr_words)
        if attr_hit == 0:
            continue
        target_hit = sum(word in low for word in target_words)
        key = (attr_hit + target_hit, attr_hit, -index)
        if key > best_key:
            best_key = key
            best = text
    return best


def quote_miss(sources) -> str:
    lines = [headline(item) for item in dedupe(sources, 2)]
    if not lines:
        return QUOTE_MISS
    return QUOTE_MISS + "\n" + "\n".join(lines)


def _facts(text: str) -> list[str]:
    found = []
    for match in _FACT.finditer(text or ""):
        token = re.sub(r"\s+", "", match.group(0).lower())
        found.append(token)
    return found


def invented(reply: str, notes: str) -> bool:
    hay = re.sub(r"\s+", "", (notes or "").lower())
    for fact in _facts(reply):
        bare = fact[1:] if fact.startswith("$") else fact
        if fact not in hay and bare not in hay:
            return True
    return False


def _strip_meta(text: str) -> str:
    kept = []
    for line in (text or "").splitlines():
        if _NOTE_LINE.match(line):
            continue
        if re.search(r"provided sources", line, re.I):
            continue
        kept.append(line)
    return "\n".join(kept).strip()


def ground_reply(reply: str, note) -> str:
    """Drop a reply that states a number or date the notes do not contain."""
    text = _strip_meta(reply)
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return text
    notes = str(note.get("prompt_note") or note.get("context") or "")
    if not notes or not invented(text, notes):
        return text
    lines = [headline(item) for item in dedupe(note.get("sources") or [], 3)]
    lines = [line for line in lines if line not in ("- ", "-")]
    if lines:
        return "\n".join(lines)
    return text


def news_token_cap(prompt: str, note, max_tokens) -> int:
    try:
        cap = int(max_tokens or NEWS_PREDICT)
    except (TypeError, ValueError):
        cap = NEWS_PREDICT
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return cap
    if not _NEWS_WORD.search(prompt or ""):
        return cap
    return min(cap, NEWS_PREDICT)


def settle_search(prompt, note, max_tokens, grounded):
    """Direct answer skips the model. A news note only shortens the decode."""
    if grounded:
        return grounded, max_tokens
    if isinstance(note, dict) and note.get("answer"):
        return str(note["answer"]), max_tokens
    return None, news_token_cap(prompt, note, max_tokens)
