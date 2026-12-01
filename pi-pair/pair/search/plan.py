"""Read one line for the named sources that can answer it fast.

One pass finds the place, symbol, or subject and property a line names, so the
weather, quote, and Wikidata lookups can run beside web search. It does not
decide whether to search (`turn.route` does) and it resolves no follow-up. No
network, no name tables.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pair.turn import calc, chart

_WEATHER = re.compile(r"\b(?:weather|forecast)\b", re.I)
_CASUAL = re.compile(
    r"\b(?:nice|lovely|beautiful|good|bad|great)\s+weather\b|\bweather\s+on\b", re.I
)
_QUOTE = re.compile(
    r"\b(?:price|prices|quote|stock|stocks|share|shares|crypto)\b", re.I
)
_NEWS = re.compile(r"\b(?:news|headline|headlines)\b", re.I)
_HOWMUCH = re.compile(r"^how\s+much\s+(?:is|are|was|does|do|did)\b", re.I)
_ATTR_OF = re.compile(
    r"^(?:(?:what|who)\s+(?:is|was|are|were)\s+)?(?:the\s+)?(\w+(?:\s\w+)?)\s+of\s+(?:the\s+)?(\S.*)$",
    re.I,
)
_HOW_ADJ = re.compile(
    r"^how\s+(tall|high|long|wide|deep|heavy|far|fast)\s+(?:is|was|are|were)\s+(?:the\s+)?(.+)$",
    re.I,
)
_ADJ_NOUN = {
    "tall": "height",
    "high": "height",
    "long": "length",
    "wide": "width",
    "deep": "depth",
    "heavy": "mass",
    "far": "distance",
    "fast": "speed",
}
MEASURES = frozenset(
    "distance speed elevation altitude height length width depth weight mass population area "
    "temperature size diameter radius age volume density cost price".split()
)
_MEASURE_TO = re.compile(
    r"^(?:(?:what|how)\s+(?:is|was)\s+)?(?:the\s+)?("
    + "|".join(sorted(MEASURES))
    + r")\s+(?:to|from|between)\s+(?:the\s+)?(.+)$",
    re.I,
)
_WHAT_DOES = re.compile(
    r"^what\s+(\w+)\s+(?:does|do|did)\s+(?:the\s+)?(.+?)\s+(?:use|have|speak)$", re.I
)
_WHO_DID = re.compile(r"^who\s+(\w{3,}?)(?:ed|d)\s+(?:the\s+)?(.+)$", re.I)
_WHEN_DID = re.compile(
    r"^when\s+(?:did|was|were|is)\s+(?:the\s+)?(.+?)\s+"
    r"(end|ended|start|started|begin|began|founded|established|born|die|died)$",
    re.I,
)
_WHEN_NOUN = {
    "end": "end time",
    "ended": "end time",
    "start": "start time",
    "started": "start time",
    "begin": "start time",
    "began": "start time",
    "founded": "inception",
    "established": "inception",
    "born": "date of birth",
    "die": "date of death",
    "died": "date of death",
}
EXPLAIN = re.compile(r"(?:how|why|explain)\b", re.I)
_WH = re.compile(
    r"(?:what|who|when|where|which|why|how\s+(?:many|much|old|tall|long|far|big|does|do|did)"
    r"|tell\s+me|explain|describe|define|(?:give\s+me\s+)?(?:a\s+|some\s+)?(?:fun\s+|interesting\s+)?facts?)\b",
    re.I,
)
_BULLET = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+(.+)$")
_SERIES = re.compile(r"\s*(?:,|;|\band\b)\s*")
_ITEM_TAIL = re.compile(r"\s+[\u2013\u2014-]\s+|\s*[(:]")
# Words that frame a question without naming what it is about, then the extra
# words each kind of question adds.
_FRAME = frozenset(
    "what whats what's which who is are was were the a an of for in at on to be "
    "it going how much does do tell me about show get give please latest current "
    "currently now today tonight tomorrow week this like live right closing".split()
)
_QUOTE_FRAME = "price prices quote quotes stock stocks share shares crypto"
_TOPIC_FRAME = "fun interesting fact facts explain describe define work works"
_LOOKUP_KINDS = {"weather": "weather", "quote": "quote", "news": "news", "web": "web"}


@dataclass(frozen=True)
class Plan:
    kind: str  # weather, quote, capital, fact, topic, news, web, or direct
    entity: str  # the place, name, subject, or topic to look up
    query: str  # the line after follow-up resolution
    day: int = 0  # 0 today, 1 tomorrow (weather)
    attr: str = ""  # fact: the property asked (height, founded); topic: "explain"

    @property
    def numeric(self) -> bool:
        """The answer is a number with a unit."""
        return self.attr in MEASURES or self.query.lower().startswith("how ")

    @property
    def cache_kind(self) -> str:
        return _LOOKUP_KINDS.get(self.kind, "fact")

    @property
    def structured(self) -> bool:
        """Answered by a named source, not by searching the web."""
        return self.kind in ("weather", "quote", "capital", "fact", "topic")

    @property
    def local(self) -> bool:
        """Answered here, with no lookup and no model."""
        return self.kind == "direct"


def rest(text: str, extra: str = "") -> str:
    """What is left of a question once its frame words are dropped."""
    skip = _FRAME | set(extra.split())
    words = re.findall(r"[\w.&'-]+", text or "")
    return " ".join(w for w in words if w.lower().strip(".'") not in skip).strip(".,'")


def news_query(text: str) -> bool:
    return _NEWS.search(text or "") is not None


def _clean(text: str) -> str:
    return " ".join((text or "").split()).strip("?!.,;:\"'")


def _capital(text: str) -> str:
    return rest(text, "capital city") if "capital" in text.lower().split() else ""


def items(answer: str) -> list[str]:
    """The things a reply listed, in order: bullet lines, else a comma list
    after a colon."""
    text = answer or ""
    rows = [m[1] for line in text.splitlines() if (m := _BULLET.match(line))]
    if not rows and ":" in text:
        rows = _SERIES.split(text.split(":", 1)[1].split("\n", 1)[0])
        rows = rows if len(rows) > 1 else []
    found = []
    for row in rows:
        name = _ITEM_TAIL.split(row.replace("*", "").replace("_", ""), 1)[0]
        name = name.strip(" \"'\u201c\u201d.,")
        if name and name not in found:
            found.append(name)
    return found


def attribute(line: str) -> tuple[str, str] | None:
    """(subject, property words) when a line asks for one attribute of a thing."""
    for pattern, noun in (
        (_HOW_ADJ, lambda m: (m[2], _ADJ_NOUN[m[1].lower()])),
        (_WHEN_DID, lambda m: (m[1], _WHEN_NOUN[m[2].lower()])),
        (_WHO_DID, lambda m: (m[2], m[1])),
        (_MEASURE_TO, lambda m: (m[2], m[1])),
        (_WHAT_DOES, lambda m: (m[2], m[1])),
        (_ATTR_OF, lambda m: (m[2], m[1])),
    ):
        match = pattern.match(line)
        if match:
            subject, attr = noun(match)
            subject = _clean(subject)
            if (
                re.search(r"[^\W\d_]", subject)
                and len(subject) <= 60
                and len(subject.split()) <= 8
            ):
                return subject, attr.lower()
    return None


def _named(topic: str) -> bool:
    """The subject is one proper name: capitalized words, short joiners allowed."""
    words = topic.split()
    return (
        bool(words)
        and words[-1][:1].isupper()
        and all(w[:1].isupper() or w[:1].isdigit() or len(w) <= 3 for w in words)
    )


def _classify(text: str, query: str) -> Plan:
    query = query or text
    line = _clean(query)
    local = calc.answer(line) or chart.reply(line)
    if local:
        return Plan("direct", local, query)
    if _WEATHER.search(query) and not _CASUAL.search(query):
        place = rest(re.sub(r"[?!.]+", " ", query), "weather forecast") or "Fremont"
        return Plan("weather", place, query, 1 if "tomorrow" in query.lower() else 0)
    asks_price = _QUOTE.search(query) or _HOWMUCH.match(query)
    if asks_price and rest(query, _QUOTE_FRAME):
        return Plan("quote", rest(query, _QUOTE_FRAME), query)
    if line and len(line) <= 80 and not news_query(line):
        if _capital(line) and len(line.split()) <= 8:
            return Plan("capital", _capital(line), query)
        found = attribute(line)
        if found:
            return Plan("fact", found[0], query, attr=found[1])
    topic = rest(line, _TOPIC_FRAME)
    blocked = _WEATHER.search(line) or _QUOTE.search(line)
    if (
        _WH.match(line)
        and len(line.split()) <= 14
        and not blocked
        and not news_query(line)
        and _named(topic)
    ):
        return Plan(
            "topic", topic, query, attr="explain" if EXPLAIN.match(line) else ""
        )
    return Plan("news" if news_query(line) else "web", "", query)


def understand(text: str) -> Plan:
    """Classify a line: which named source can answer it, and for what."""
    text = " ".join((text or "").split())
    return _classify(text, text)
