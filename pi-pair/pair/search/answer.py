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

_QUOTE_KINDS = frozenset({"EQUITY", "ETF", "CRYPTOCURRENCY", "INDEX"})
MIN_SCORE = 20000
NO_FACT = "I couldn't find reliable information on that. Try other wording?"
NO_ANSWER = "NONE"
NOTE_SNIPPET = 200
MEMORY_NOTE = "(From memory, not confirmed by a search. Lower confidence.)"
IDENTITY = (
    "I'm BerryMind, a private assistant running on a small cluster of "
    "Raspberry Pis. Ask me anything."
)
# Weather and quotes get 7s on the node that runs them. The mesh read and the
# chat join sit just above that.
DIRECT_READ_S = 8.0
DIRECT_BUDGET_S = 8.5

SETTLED_POPULATION = 100000
_WHO = re.compile(r"^(?:who|what) are you(?: anyway)?[?!.]*$", re.I)
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
_ARTICLES = frozenset({"the", "a", "an"})
_STOP = frozenset({"the", "a", "an", "of", "is", "was", "are", "were"})
_FACT = re.compile(
    r"\$\s?\d[\d,]*(?:\.\d+)?"
    r"|\d+\.\d+"
    r"|\b\d{2,}\b"
    r"|\d+\s?%"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b",
    re.I,
)
_EXPLAIN = re.compile(r"(?:how|why|explain)\b", re.I)
_BULLET = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+(.+)$")
_SERIES = re.compile(r"\s*(?:,|;|\band\b)\s*")
_ITEM_TAIL = re.compile(r"\s+[\u2013\u2014-]\s+|\s*[(:]")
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
    within 2x of the best score are tied, and the tie goes to a US town that
    is itself settled, so a small place never beats a bigger one on country.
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
    us = [
        row
        for row in close
        if str(row.get("country_code") or "").upper() == "US"
        and (row.get("population") or 0) >= SETTLED_POPULATION
    ]
    return max(us or close, key=score)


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
        url = str(item.get("url") or "")
        head = norm_title(str(item.get("title") or "")) or url
        key = f"{urlparse(url).netloc}|{head}" if head else ""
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


def _stem(word: str) -> str:
    return (
        word[:-1] if len(word) > 3 and word.endswith("s") and word[-2] != "s" else word
    )


def bare_stems(text) -> set[str]:
    """`stems` without articles, so "The Scream" equals "Scream"."""
    return stems(text) - _ARTICLES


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


_CONTEXT_LINE = re.compile(r"^- .*? \((https?://[^)\s]+)\): (.+)$", re.M)
_FIGURE = re.compile(r"\d[\d,]*(?:\.\d+)?")


def conflict(query: str, note) -> str:
    """When two sites each state a different figure in the sentence closest to the
    question, say so with both sentences. "" when they agree or none is close."""
    asked = {w.casefold() for w in re.findall(r"\w{4,}", query or "")}
    context = str(note.get("context") or "") if isinstance(note, dict) else ""
    if not asked or context.startswith('For "'):
        return ""
    given = {f.replace(",", "") for f in _FIGURE.findall(query or "")}
    best: dict[str, tuple[int, str, set[str]]] = {}
    for url, body in _CONTEXT_LINE.findall(context):
        host = urlparse(url).netloc.removeprefix("www.")
        for sentence in re.split(r"(?<=[.!?])\s+|\s\|\s", body):
            figures = {f.replace(",", "") for f in _FIGURE.findall(sentence)} - given
            if len(sentence) > 200:
                continue
            score = len(asked & {w.casefold() for w in re.findall(r"\w{4,}", sentence)})
            if (
                figures
                and score >= min(len(asked), max(2, len(asked) // 2))
                and score > best.get(host, (0,))[0]
            ):
                best[host] = (score, sentence.strip(), figures)
    rows = sorted(best.items(), key=lambda kv: -kv[1][0])[:2]
    if len(rows) < 2 or any(
        abs(float(a) - float(b)) <= 1e-4 * max(float(a), float(b))
        for a in rows[0][1][2]
        for b in rows[1][1][2]
    ):
        return ""
    return "The sources disagree. " + " ".join(f"{h}: {v[1]}" for h, v in rows)


def cite_sources(reply: str, note) -> str:
    """A reply that names none of its sources gets them. Page titles are not an
    answer to anything, so an empty reply is a plain miss."""
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return reply
    sources = note.get("sources") or []
    text = (reply or "").strip()
    if not text:
        return NO_FACT
    names = _source_names(sources)
    if not names or any(n.casefold() in text.casefold() for n in names):
        return reply
    return f"{text}\n\nSources: {', '.join(names)}"


def _plain(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in folded if not unicodedata.combining(ch)).casefold()


def entries(answer: str) -> list[tuple[str, str]]:
    """(name, note) for each thing a reply listed, in order: bullet lines, else a
    comma list after a colon. The note is what follows the name on its line."""
    text = answer or ""
    rows = [m[1] for line in text.splitlines() if (m := _BULLET.match(line))]
    if not rows and ":" in text:
        rows = _SERIES.split(text.split(":", 1)[1].split("\n", 1)[0])
        rows = rows if len(rows) > 1 else []
    found: list[tuple[str, str]] = []
    for row in rows:
        plain = row.replace("*", "").replace("_", "")
        name = _ITEM_TAIL.split(plain, 1)[0].strip(" \"'\u201c\u201d.,")
        if not name or any(name == have for have, _ in found):
            continue
        note = plain.split(name, 1)[-1] if name in plain else ""
        note = re.sub(
            r"^[^()]{0,40}\)\s*[\u2013\u2014:-]\s*", "", note.lstrip(" \"'\u201d(")
        )
        note = note.strip(" ()\u2013\u2014:-\"'\u201d")
        found.append((name, lead_sentences(note, 140) if note else ""))
    return found


def items(answer: str) -> list[str]:
    return [name for name, _note in entries(answer)]


def _bare_none(text: str) -> bool:
    return (text or "").strip(" .").upper() == NO_ANSWER


def _note_tokens(text: str) -> set[str]:
    """Content words, folded so case and diacritics do not matter."""
    plain = _plain(text)
    return {
        _stem(word)
        for word in re.findall(r"[a-z0-9&]+", plain)
        if word not in _STOP and word not in _ARTICLES and len(word) > 2
    }


def _in_notes(name: str, notes: str, hay: set[str]) -> bool:
    """True when the name's words occur in the notes, in any order."""
    tokens = _note_tokens(name)
    if tokens:
        return tokens <= hay
    key = _plain(name)
    return len(key) > 1 and key in _plain(notes)


def noted_items(reply: str, notes: str, titles=()) -> str:
    """The distinct items of a list reply that the notes name, one per line,
    and that are not the title of a page. Fewer than two is a miss: a list from
    the model's memory, or one item, does not answer a request for several.

    A name counts when its words occur in the notes, in any order. The whole
    phrase does not have to appear as one string.
    """
    hay = _note_tokens(notes)
    pages = [_plain(title) for title in titles]
    kept: dict[str, str] = {}
    for name in items(reply):
        key = _plain(name)
        titled = any(key == t or (len(key.split()) > 3 and key in t) for t in pages)
        if _in_notes(name, notes, hay) and not titled:
            kept.setdefault(key, name)
    if len(kept) < 2:
        return NO_FACT
    return "\n".join(f"- {name}" for name in kept.values())


def ground_reply(reply: str, note, again=None) -> str:
    """Drop a reply that states a number or date the notes do not contain, then cite.

    A bare NONE is one more read of the notes, not an immediate miss. A list
    reply keeps only the items the notes name. A reply the notes cannot
    support is a plain miss, not a page of source titles.
    """
    text = _strip_meta(reply)
    if not isinstance(note, dict) or note.get("status") != "ok" or note.get("answer"):
        return text
    notes = str(note.get("prompt_note") or note.get("context") or "")
    if _bare_none(text) and notes and again is not None:
        text = _strip_meta(again(note) or "")
    if _bare_none(text):
        return NO_FACT
    if len(items(text)) >= 2:
        titles = [str(row.get("title") or "") for row in note.get("sources") or []]
        return cite_sources(noted_items(text, notes, titles), note)
    if notes and invented(text, notes):
        return NO_FACT
    return cite_sources(text, note)


def explains(question: str) -> bool:
    return _EXPLAIN.match(" ".join((question or "").split())) is not None


def limit_sentences(text: str, count: int = 5) -> str:
    """Whole sentences up to `count`. Lists and code stay as written."""
    body = (text or "").strip()
    if "```" in body or re.search(r"(?m)^\s*(?:[-*\u2022]|\d+[.)])\s", body):
        return text
    parts = _SENTENCE.split(body)
    return " ".join(parts[:count]) if len(parts) > count else text


def from_memory(draft: str) -> str:
    """The model's own draft when the sources gave nothing: said so, with the
    draft's own hedges kept. With no draft it is the plain miss."""
    text = _strip_meta(draft)
    return f"{text}\n\n{MEMORY_NOTE}" if text else NO_FACT


def settle_search(note, max_tokens, grounded, draft=lambda: None):
    """A direct answer skips the model.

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
    return None, max_tokens
