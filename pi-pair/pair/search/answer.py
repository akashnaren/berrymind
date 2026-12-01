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
FACT_PREDICT = 104
NO_FACT = "I couldn't find reliable information on that. Try other wording?"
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
# Words that frame a question without naming what it is about.
_FRAME = frozenset(
    "what whats what's which who is are was were the a an of for in at on to be "
    "it going how much does do tell me about show get give please latest current "
    "currently now today live right closing".split()
)
_QUOTE_KINDS = frozenset({"EQUITY", "ETF", "CRYPTOCURRENCY"})


def _rest(text: str, extra: str = "") -> str:
    """What is left of a question once its frame words are dropped."""
    skip = _FRAME | set(extra.split())
    words = re.findall(r"[\w.&'-]+", text or "")
    kept = [word for word in words if word.lower().strip(".'") not in skip]
    return " ".join(kept).strip(".,'")


def news_query(text: str) -> bool:
    return _NEWS_WORD.search(text or "") is not None


def fact_subject(query: str) -> str:
    """The 'X of Y' in a short what/who question. Empty for everything else."""
    text = " ".join((query or "").split()).strip("?!.,;:\"'")
    if not text or len(text) > 80 or news_query(text):
        return ""
    if capital_place(text) and len(text.split()) <= 8:
        return text
    match = _FACT_OF.match(text)
    if not match:
        return ""
    subject = " ".join(match.group(1).split()).strip("?!.,;:\"'")
    if not subject or len(subject) > 60 or len(subject.split()) > 8:
        return ""
    return subject


_WH = re.compile(
    r"(?:what|who|when|where|which|why|how\s+(?:many|much|old|tall|long|far|big|does|do|did)"
    r"|tell\s+me|explain|describe|define|(?:give\s+me\s+)?(?:a\s+|some\s+)?(?:fun\s+|interesting\s+)?facts?)\b",
    re.I,
)
# Personal, creative, or file requests are not looked up.
_TASK = re.compile(
    r"\b(?:write|code|script|function|poem|story|translate|summari[sz]e|rewrite|"
    r"chart|plot|graph|pdf|docx?|xlsx|csv|files?|calculate|draw|diagram|you|your|"
    r"i|i'm|my|we|our|this|that|it|these|those)\b|\d\s*[-+*/x×^%]\s*\d",
    re.I,
)
_TOPIC_FRAME = "fun interesting fact facts explain describe define tell"


def fact_topic(question: str) -> str:
    """The subject of a short factual question. Empty for anything else.

    Weather, prices, news, and tool or creative requests have their own routes.
    """
    text = " ".join((question or "").split()).strip("?!.,;:\"'")
    if not text or len(text.split()) > 14 or not _WH.match(text):
        return ""
    blocked = (_TASK, _WEATHER, _QUOTE_WORD, _NEWS_WORD)
    if any(pattern.search(text) for pattern in blocked):
        return ""
    topic = _rest(text, _TOPIC_FRAME)
    return topic if any(len(word) > 2 for word in topic.split()) else ""


def lead_sentences(text: str, cap: int) -> str:
    """Whole sentences from the start of `text` while they fit in `cap` characters."""
    out = ""
    for sentence in _SENTENCE.split(text or ""):
        if out and len(out) + len(sentence) + 1 > cap:
            break
        out = f"{out} {sentence}".strip()
    return out[:cap]


_LEAD = re.compile(r"(?i)^(?:and|also|what about|how about|same for)\s+(.+?)[?!. ]*$")
_TIME = re.compile(
    r"(?i)\b(?:today|tonight|tomorrow|yesterday|this week(?:end)?|next week)\b"
)
_TAIL = re.compile(r"(?i)\b(?:of|in|for)\s+(?:the\s+)?([^?]+?)\s*[?!.]*$")


def follow_query(prompt: str, prior: str) -> str:
    """'and Germany?' after a capital question: the earlier question with the
    slot it asked about swapped. Empty when this is not an elliptical follow-up.
    """
    match = _LEAD.match(" ".join((prompt or "").split()))
    before = " ".join((prior or "").split()).strip(" ?!.")
    if not match or not before or len(match.group(1).split()) > 4:
        return ""
    new = match.group(1)
    if _TIME.fullmatch(new):
        if _TIME.search(before):
            return _TIME.sub(new, before, count=1)
        return f"{before} {new}" if weather_place(before) is not None else ""
    slots = (capital_place(before), weather_place(before), quote_ask(before))
    slot = next((one for one in slots if one and one.lower() in before.lower()), "")
    tail = _TAIL.search(before)
    slot = slot or (tail.group(1) if tail else "")
    if not slot:
        return ""
    return re.sub(re.escape(slot), lambda _m: new, before, count=1, flags=re.I)


def needs_longer_lookup(query: str) -> bool:
    """Weather and quotes do two fetches. News and chat stay on the 4s budget."""
    return weather_place(query) is not None or quote_ask(query) is not None


def direct_miss(query: str) -> str:
    if weather_place(query) is not None:
        return FORECAST_MISS
    if quote_ask(query) is not None:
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
    return place or "Fremont"


def quote_ask(query: str) -> str | None:
    """The company, coin, or ticker a price question names. None for any other line."""
    if not _QUOTE_WORD.search(query or ""):
        return None
    return (
        _rest(query, "price prices quote quotes stock stocks share shares crypto")
        or None
    )


def pick_symbol(payload, ask: str) -> str:
    """First tradable hit that is the ticker itself or whose name holds the asked name."""
    rows = payload.get("quotes") if isinstance(payload, dict) else None
    words = ask.casefold().split()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("quoteType") not in _QUOTE_KINDS:
            continue
        symbol = str(row.get("symbol") or "")
        name = f"{row.get('shortname', '')} {row.get('longname', '')}".casefold()
        if symbol and (symbol.casefold() == ask.casefold() or words[0] in name):
            return symbol
    return ""


def pick_place(results, asked: str) -> dict | None:
    """US match first, then the most populous. Bare Fremont is Fremont, California."""
    rows = [
        row
        for row in results or []
        if isinstance(row, dict) and row.get("latitude") is not None
    ]
    if not rows:
        return None
    us = [row for row in rows if str(row.get("country_code") or "").upper() == "US"]
    return max(us or rows, key=lambda row: row.get("population") or 0)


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


def weather_day(query: str) -> int:
    """1 for tomorrow, else today."""
    return 1 if re.search(r"\btomorrow\b", query or "", re.I) else 0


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


def capital_place(subject: str) -> str:
    """The place a capital question names. Empty for any other question."""
    if "capital" not in (subject or "").lower().split():
        return ""
    return _rest(subject, "capital city")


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
    if not _NEWS_WORD.search(prompt or ""):
        return cap
    return min(cap, NEWS_PREDICT)


def settle_search(prompt, note, max_tokens, grounded):
    """Direct answer skips the model. A news note only shortens the decode.

    A factual question the lookup could not ground says so, instead of a guess.
    """
    if grounded:
        return grounded, max_tokens
    if isinstance(note, dict) and note.get("answer"):
        return str(note["answer"]), max_tokens
    if isinstance(note, dict) and note.get("status") != "ok" and fact_topic(prompt):
        return NO_FACT, max_tokens
    return None, news_token_cap(prompt, note, max_tokens)
