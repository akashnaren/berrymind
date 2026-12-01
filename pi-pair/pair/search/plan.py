"""Understand one chat line: what it asks about, and which source can answer it.

One pass classifies the line, resolves an elliptical follow-up against the
previous user line of the same chat, and names the entity to look up. Every
later stage (intent, search budget, cache key, retrieval, miss text) reads this
plan instead of re-parsing the text. No network, no name tables.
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
# Personal, creative, file, or arithmetic requests are not looked up.
_TASK = re.compile(
    r"\b(?:write|code|script|function|poem|story|translate|summari[sz]e|rewrite|"
    r"chart|plot|graph|pdf|docx?|xlsx|csv|files?|calculate|draw|diagram|you|your|"
    r"i|i'm|my|we|our|this|that|it|these|those)\b|\d\s*[-+*/x×^%]\s*\d",
    re.I,
)
_REF = re.compile(
    r"(?i)\b(?:the\s+)?(first|second|third|fourth|fifth|last)\s+one\b|\b(?:that|this)\s+one\b"
)
_ORDINAL = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "last": -1}
_BULLET = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+(.+)$")
_EMPHASIS = re.compile(r"\*{1,3}([^*\n]{2,60})\*{1,3}")
_SERIES = re.compile(r"\s*(?:,|;|\band\b)\s*")
_ITEM_TAIL = re.compile(r"\s+[\u2013\u2014-]\s+|\s*[(:]")
_LEAD = re.compile(r"(?i)^(?:and|also|what about|how about|same for)\s+(.+?)[?!. ]*$")
_TIME = re.compile(
    r"(?i)\b(?:today|tonight|tomorrow|yesterday|this week(?:end)?|next week)\b"
)
_TAIL = re.compile(r"(?i)\b(?:of|in|for)\s+(?:the\s+)?([^?]+?)\s*[?!.]*$")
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
    def closed(self) -> bool:
        """A personal, creative, file, or arithmetic task, or a line that points
        at something said earlier that is not there. The world has no say."""
        line = _clean(self.query)
        return any(p.search(line) for p in (_TASK, _LEAD, _REF))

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


def _slot(text: str) -> str:
    """The word or phrase a question is about, for a follow-up to swap."""
    plan = _classify(text, "")
    if (
        plan.kind in ("weather", "quote", "capital")
        and plan.entity.lower() in text.lower()
    ):
        return plan.entity
    tail = _TAIL.search(text.strip(" ?!."))
    return tail[1] if tail else ""


def follow_up(text: str, prior: str) -> str:
    """'and Germany?' after a capital question: the earlier question with its
    slot swapped. Empty when this is not an elliptical follow-up."""
    match = _LEAD.match(" ".join((text or "").split()))
    before = " ".join((prior or "").split()).strip(" ?!.")
    if not match or not before or len(match[1].split()) > 4:
        return ""
    new = match[1]
    if _TIME.fullmatch(new):
        if _TIME.search(before):
            return _TIME.sub(new, before, count=1)
        return f"{before} {new}" if _classify(before, "").kind == "weather" else ""
    slot = _slot(before)
    if not slot:
        return ""
    return re.sub(re.escape(slot), lambda _m: new, before, count=1, flags=re.I)


def items(answer: str, loose: bool = False) -> list[str]:
    """The things a reply listed, in order: bullet lines, else a comma list
    after a colon, else (loose) emphasized names."""
    text = answer or ""
    rows = [m[1] for line in text.splitlines() if (m := _BULLET.match(line))]
    if not rows and ":" in text:
        rows = _SERIES.split(text.split(":", 1)[1].split("\n", 1)[0])
        rows = rows if len(rows) > 1 else []
    if not rows and loose:
        rows = _EMPHASIS.findall(text)
    found = []
    for row in rows:
        name = _ITEM_TAIL.split(row.replace("*", "").replace("_", ""), 1)[0]
        name = name.strip(" \"'\u201c\u201d.,")
        if name and name not in found:
            found.append(name)
    return found


def refer(text: str, answer: str) -> str:
    """'who directed the first one' after a list: the line with the item named.
    Empty when the line points at nothing the last answer listed."""
    listed = items(answer, loose=True)
    match = _REF.search(text or "")
    if not match or not listed:
        return ""
    if match[1]:
        spot = _ORDINAL[match[1].lower()]
        if spot >= len(listed):
            return ""
        pick = listed[spot]
    elif len(listed) == 1:
        pick = listed[0]
    else:
        return ""
    return _REF.sub(lambda _m: pick, text, count=1)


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
    asks_price = _QUOTE.search(query) or (
        _HOWMUCH.match(query) and not _TASK.search(query)
    )
    if asks_price and rest(query, _QUOTE_FRAME):
        return Plan("quote", rest(query, _QUOTE_FRAME), query)
    if line and len(line) <= 80 and not news_query(line):
        if _capital(line) and len(line.split()) <= 8:
            return Plan("capital", _capital(line), query)
        found = None if _TASK.search(line) else attribute(line)
        if found:
            return Plan("fact", found[0], query, attr=found[1])
    topic = rest(line, _TOPIC_FRAME)
    blocked = _TASK.search(line) or _WEATHER.search(line) or _QUOTE.search(line)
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


def understand(text: str, prior: str = "", answer: str = "") -> Plan:
    """Classify a line. `prior` is the previous user line of the same chat and
    `answer` the reply to it, for 'the first one'."""
    text = " ".join((text or "").split())
    return _classify(text, follow_up(text, prior) or refer(text, answer) or text)
