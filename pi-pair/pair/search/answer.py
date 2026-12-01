"""Deterministic weather, quotes, and grounded news lines. No network.

The lookup fetches the JSON. This module only classifies a question and
turns a fixture or a response body into the sentence the page shows.
"""

from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from pair.search.plan import EXPLAIN, items, news_query, understand

NEWS_PREDICT = 120
_QUOTE_KINDS = frozenset({"EQUITY", "ETF", "CRYPTOCURRENCY", "INDEX"})
MIN_SCORE = 20000
SETTLED_POPULATION = 100000
FACT_PREDICT = 110
NO_FACT = "I couldn't find reliable information on that. Try other wording?"
NO_ANSWER = "NONE"
NOTE_SNIPPET = 200
MEMORY_NOTE = "(From memory, not confirmed by a search. Lower confidence.)"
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


def lead_sentences(text: str, cap: int) -> str:
    """Whole sentences from the start of `text` while they fit in `cap` characters."""
    out = ""
    for sentence in _SENTENCE.split(text or ""):
        if out and len(out) + len(sentence) + 1 > cap:
            break
        out = f"{out} {sentence}".strip()
    return out[:cap]


def needs_longer_lookup(query: str) -> bool:
    """Weather and quotes do two fetches. News and chat stay on the 4s budget."""
    return understand(query).kind in ("weather", "quote", "capital", "fact")


def direct_miss(query: str) -> str:
    return {"weather": FORECAST_MISS, "quote": QUOTE_MISS}.get(
        understand(query).kind, ""
    )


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


def name_words(text) -> list[str]:
    return re.findall(r"[a-z0-9&]+", str(text or "").casefold())


def pick_symbol(payload, ask: str) -> str:
    """A tradable hit Yahoo ranks well that is the ticker as typed, or whose name is the asked name.

    A ticker that merely spells a common word (MILK, EGGS) is not a match: the
    name has to hold every asked word and be mostly those words.
    """
    rows = payload.get("quotes") if isinstance(payload, dict) else None
    words = set(name_words(ask))
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("quoteType") not in _QUOTE_KINDS:
            continue
        if (row.get("score") or 0) < MIN_SCORE:
            continue
        symbol = str(row.get("symbol") or "")
        if symbol and ask.isupper() and symbol == ask:
            return symbol
        for name in (row.get("shortname"), row.get("longname")):
            held = name_words(name)
            if symbol and words and words <= set(held) and 2 * len(words) >= len(held):
                return symbol
    return ""


_CLASS_WEIGHT = {"PPLC": 2.0, "PPLA": 1.5, "PPLA2": 1.2}
_REGION_TIE = 2.0


def _names_region(row: dict, asked: str) -> bool:
    words = set(re.findall(r"[a-z]+", asked.casefold()))
    code = str(row.get("country_code") or "")
    return any(
        str(row.get(field) or "").casefold() in asked.casefold()
        for field in ("admin1", "country")
        if row.get(field)
    ) or (len(code) == 2 and code.casefold() in words and asked.casefold() != code)


def pick_place(results, asked: str) -> dict | None:
    """The settlement people mean: the biggest one, anywhere, unless the query names a region.

    Population is weighted up for capitals and admin seats. Only candidates
    within 2x of the best score are tied, and the tie goes to the US.
    """
    rows = [
        row
        for row in results or []
        if isinstance(row, dict) and row.get("latitude") is not None
    ]
    towns = [r for r in rows if str(r.get("feature_code") or "").startswith("PPL")]
    rows = towns or rows
    named = [row for row in rows if _names_region(row, asked)]
    rows = named or rows

    def score(row: dict) -> float:
        weight = _CLASS_WEIGHT.get(str(row.get("feature_code") or ""), 1.0)
        return (row.get("population") or 0) * weight

    if not rows:
        return None
    top = max(score(row) for row in rows)
    close = [row for row in rows if score(row) * _REGION_TIE >= top]
    us = [row for row in close if str(row.get("country_code") or "").upper() == "US"]
    return max(us or close, key=score)


def settled(place) -> bool:
    return bool(place) and (place.get("population") or 0) >= SETTLED_POPULATION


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


def render_weather(place: dict, forecast: dict, day: int = 0) -> str:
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
    high = _whole(highs[day]) if len(highs) > day else ""
    low = _whole(lows[day]) if len(lows) > day else ""
    rain = _whole(rains[day]) if len(rains) > day else ""
    if day and not (high or low or rain):
        return ""
    sentence = f"{where}: {temp}°F and {words}."
    extra = []
    if high != "" and low != "":
        extra.append(f"high {high}°F, low {low}°F")
    if rain != "":
        extra.append(f"{rain}% chance of rain")
    if extra:
        detail = ", ".join(extra)
        sentence = (
            f"{where} tomorrow: {detail}." if day else f"{sentence} Today: {detail}."
        )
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


def render_capital(place: str, capital: str, source: str) -> str:
    name = " ".join((place or "").split())
    city = " ".join((capital or "").split()).strip(" .")
    if not name or not city:
        return ""
    return f"The capital of {name} is {city}. ({source})"


def pick_entity(ids, claims: dict, sizes: dict) -> str:
    """The hit that has the asked property; more sitelinks wins when several do."""
    have = [qid for qid in ids if claims.get(qid)]
    return max(have, key=lambda qid: sizes.get(qid, 0), default="")


def coordinates(claims) -> tuple[float, float] | None:
    """Latitude and longitude from a wbgetclaims P625 body."""
    rows = claims.get("P625") if isinstance(claims, dict) else None
    for claim in rows if isinstance(rows, list) else []:
        try:
            value = claim["mainsnak"]["datavalue"]["value"]
            return float(value["latitude"]), float(value["longitude"])
        except (KeyError, TypeError, ValueError):
            continue
    return None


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


_NUMBER_UNIT = re.compile(
    r"\d[\d,.]*\s*(?:[a-zA-Z\u00b0%\u00b5\u22c5\u00b2\u00b3/\u2212-]+)"
)


def extract_fact(subject: str, extract: str, numeric: bool = False) -> str:
    """One sentence from a Wikipedia extract that names the asked attribute.

    For a measurable attribute a sentence that gives a number and unit wins.
    """
    attribute, _, target = (subject or "").lower().partition(" of ")
    attr_words = _words(attribute)
    target_words = _words(target)
    if not attr_words:
        return ""
    best = ""
    best_key = (-1, -1, -1, 0)
    for index, sentence in enumerate(_SENTENCE.split(extract or "")):
        text = " ".join(sentence.split())
        if not text:
            continue
        low = text.lower()
        attr_hit = sum(word in low for word in attr_words)
        if attr_hit == 0:
            continue
        target_hit = sum(word in low for word in target_words)
        figure = int(numeric and bool(_NUMBER_UNIT.search(text)))
        key = (figure, attr_hit + target_hit, attr_hit, -index)
        if key > best_key:
            best_key = key
            best = text
    return best


def _stem(word: str) -> str:
    return (
        word[:-1] if len(word) > 3 and word.endswith("s") and word[-2] != "s" else word
    )


def stems(text) -> set[str]:
    """Lowercase words with a plural s dropped, to compare a title with a subject."""
    return {_stem(word) for word in name_words(text)}


_NOT_AN_ARTICLE = re.compile(
    r"^(?:index|list|topics?|disambiguation)\b|may refer", re.I
)


_QUESTION_WORDS = frozenset(
    stems("who what when where which how why is are was did does do the of a an")
)


def rank_pages(pages, subject: str, phrase: str = "", query: str = "") -> dict | None:
    """The search hit whose title is the subject itself, not a page near it.

    A title equal to the whole asked phrase wins, then one equal to the
    subject (plural-normalized). Acronym, list, index and disambiguation
    pages lose, and a longer title (Far side of the Moon) ranks below the
    plain one when that exists. Words of the question beyond the subject
    (founded, tallest) that a page's snippet shares favour it, so the page
    that answers beats the namesake. Search order breaks ties.
    """
    want, full = stems(subject), stems(phrase)
    extra = stems(query) - want - full - _QUESTION_WORDS

    def score(item) -> tuple[float, int]:
        index, page = item
        title = str(page.get("title") or "")
        held = stems(title)
        points = 0.0
        if full and held == full:
            points += 4
        elif held == want:
            points += 3
        elif want <= held:
            points += 1
        elif not held & (want | full):
            points -= 2
        if title.isupper() and len(title) <= 6 and not subject.isupper():
            points -= 3
        about = f"{page.get('description')} {page.get('excerpt')}"
        if _NOT_AN_ARTICLE.search(str(page.get("description") or "")) or (
            "(disambiguation)" in title or title.casefold().startswith("list of")
        ):
            points -= 3
        points += 0.1 * len(want & stems(about)) + 2.0 * len(extra & stems(about))
        return points, -index

    best = max(enumerate(pages or []), key=score, default=None)
    return best[1] if best else None


def claim_values(claims, prop: str, limit: int = 3) -> list[dict]:
    """The datavalues of a wbgetclaims body: preferred rank first, the latest dated one for a series."""
    rows = claims.get("claims", {}).get(prop) if isinstance(claims, dict) else None
    live = [
        c for c in rows or [] if isinstance(c, dict) and c.get("rank") != "deprecated"
    ]
    best = [c for c in live if c.get("rank") == "preferred"] or live

    def dated(claim) -> str:
        try:
            return claim["qualifiers"]["P585"][0]["datavalue"]["value"]["time"]
        except (KeyError, IndexError, TypeError):
            return ""

    best = sorted(best, key=dated, reverse=True) if any(map(dated, best)) else best
    values = []
    for claim in best[:limit]:
        try:
            snak = claim["mainsnak"]["datavalue"]
            values.append({"type": snak["type"], "value": snak["value"]})
        except (KeyError, TypeError):
            continue
    if values and values[0]["type"] != "wikibase-entityid":
        return values[:1]
    return values


def value_refs(values) -> list[str]:
    """Entity ids a rendered value needs a label for: item values and quantity units."""
    out = []
    for item in values:
        value = item["value"]
        if item["type"] == "wikibase-entityid":
            out.append(str(value.get("id") or ""))
        elif item["type"] == "quantity":
            out.append(str(value.get("unit") or "").rsplit("/", 1)[-1])
    return [q for q in out if q.startswith("Q")]


def _number(amount) -> str:
    number = float(amount)
    if number == int(number):
        return f"{int(number):,}"
    return f"{number:,.2f}".rstrip("0").rstrip(".")


def _moment(value: dict) -> str:
    stamp = str(value.get("time") or "")
    year, _, rest = stamp.lstrip("+-").partition("-")
    era = " BCE" if stamp.startswith("-") else ""
    precision = int(value.get("precision") or 9)
    month, day = int(rest[:2] or 1), int(rest[3:5] or 1)
    year = str(int(year))
    if precision >= 11 and month and day:
        return f"{day} {_MONTHS_LONG[month - 1]} {year}{era}"
    if precision == 10 and month:
        return f"{_MONTHS_LONG[month - 1]} {year}{era}"
    return year + era


_MONTHS_LONG = (
    "January February March April May June July August September October "
    "November December"
).split()


def render_value(item: dict, labels: dict) -> str:
    value = item["value"]
    if item["type"] == "wikibase-entityid":
        return labels.get(str(value.get("id") or ""), "")
    if item["type"] == "quantity":
        unit = labels.get(str(value.get("unit") or "").rsplit("/", 1)[-1], "")
        return f"{_number(value['amount'])} {unit}".strip()
    if item["type"] == "time":
        return _moment(value)
    if item["type"] == "string":
        return str(value)
    if item["type"] == "monolingualtext":
        return str(value.get("text") or "")
    return ""


def render_attribute(subject: str, prop: str, values, labels: dict) -> str:
    shown = [t for t in (render_value(v, labels) for v in values) if t]
    if not (subject and prop and shown):
        return ""
    return f"{subject} - {prop}: {', '.join(shown)}. (Wikidata)"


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


_UNHELPFUL = re.compile(
    r"\b(?:couldn't|could not|can't|cannot|don't have|do not have|no (?:reliable )?information|"
    r"unable|not able|not sure)\b",
    re.I,
)


def _source_names(sources) -> list[str]:
    names = []
    for item in dedupe(sources or [], 3):
        name = " ".join(str(item.get("source") or "").split())
        if not name:
            name = (urlparse(str(item.get("url") or "")).hostname or "").removeprefix(
                "www."
            )
        if name and name not in names:
            names.append(name)
    return names


def cite_sources(reply: str, note, news: bool = True) -> str:
    """An empty or empty-handed reply about the news becomes the note headlines,
    and any other reply that names none of its sources gets them. Page titles
    are not an answer to anything else, so those replies keep their words."""
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return reply
    sources = note.get("sources") or []
    lines = [headline(item) for item in dedupe(sources, 3)]
    lines = [line for line in lines if line not in ("- ", "-")]
    text = (reply or "").strip()
    if not news and not text:
        return NO_FACT
    if news and lines and (not text or (len(text) < 220 and _UNHELPFUL.search(text))):
        return "\n".join(lines)
    names = _source_names(sources)
    if not text or not names or any(n.casefold() in text.casefold() for n in names):
        return reply
    return f"{text}\n\nSources: {', '.join(names)}"


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in folded if not unicodedata.combining(ch)).casefold()


def noted_items(reply: str, notes: str, titles=()) -> str:
    """The distinct items of a list reply that the notes name, one per line,
    and that are not the title of a page. Fewer than two is a miss: a list from
    the model's memory, or one item, does not answer a request for several."""
    hay = _plain(notes)
    pages = [_plain(title) for title in titles]
    kept: dict[str, str] = {}
    for name in items(reply):
        key = _plain(name)
        titled = any(key == t or (len(key.split()) > 3 and key in t) for t in pages)
        if key in hay and not titled:
            kept.setdefault(key, name)
    if len(kept) < 2:
        return NO_FACT
    return "\n".join(f"- {name}" for name in kept.values())


def ground_reply(reply: str, note, news: bool = True) -> str:
    """Drop a reply that states a number or date the notes do not contain, then cite.

    A list reply keeps only the items the notes name. Outside the news a reply
    the notes cannot support is a plain miss, not a page of source titles."""
    text = _strip_meta(reply)
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return text
    if text.strip(" .").upper() == NO_ANSWER:
        return NO_FACT
    notes = str(note.get("prompt_note") or note.get("context") or "")
    if len(items(text)) >= 2:
        titles = [str(row.get("title") or "") for row in note.get("sources") or []]
        return cite_sources(noted_items(text, notes, titles), note, news)
    if notes and invented(text, notes):
        lines = [headline(item) for item in dedupe(note.get("sources") or [], 3)]
        lines = [line for line in lines if line not in ("- ", "-")]
        if not news:
            return NO_FACT
        if lines:
            return "\n".join(lines)
    return cite_sources(text, note, news)


def explains(question: str) -> bool:
    return EXPLAIN.match(understand(question).query) is not None


def limit_sentences(text: str, count: int = 5) -> str:
    """Whole sentences up to `count`. Lists and code stay as written."""
    body = (text or "").strip()
    if "```" in body or re.search(r"(?m)^\s*(?:[-*\u2022]|\d+[.)])\s", body):
        return text
    parts = _SENTENCE.split(body)
    return " ".join(parts[:count]) if len(parts) > count else text


def topic_note(note) -> bool:
    """A Wikipedia lead from a general-fact lookup: notes for the model, no direct answer."""
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return False
    sources = note.get("sources") or []
    return (
        bool(sources)
        and isinstance(sources[0], dict)
        and (sources[0].get("source") == "Wikipedia")
    )


def news_token_cap(prompt: str, note, max_tokens) -> int:
    try:
        cap = int(max_tokens or NEWS_PREDICT)
    except (TypeError, ValueError):
        cap = NEWS_PREDICT
    if topic_note(note):
        return min(cap, FACT_PREDICT)
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return cap
    if not news_query(prompt):
        return cap
    return min(cap, NEWS_PREDICT)


def from_memory(draft: str) -> str:
    """The model's own draft when the sources gave nothing: said so, with the
    draft's own hedges kept. With no draft it is the plain miss."""
    text = _strip_meta(draft)
    return f"{text}\n\n{MEMORY_NOTE}" if text else NO_FACT


def settle_search(prompt, note, max_tokens, grounded, draft=lambda: None):
    """Direct answer skips the model. A news note only shortens the decode.

    A search that found nothing answers from the draft, marked as memory.
    """
    if grounded:
        return grounded, max_tokens
    if isinstance(note, dict) and note.get("answer"):
        return str(note["answer"]), max_tokens
    if isinstance(note, dict) and note.get("status") != "ok":
        written = draft()
        if written is not None:
            return from_memory(written), max_tokens
    return None, news_token_cap(prompt, note, max_tokens)
