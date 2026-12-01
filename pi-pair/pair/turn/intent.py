"""One intent for a turn. No model call and no embed hop.

Frontier tool routers let the model choose (`tool_choice=auto`) or embed the
line and compare it with labeled routes. Both cost a model pass. This table
is the route list: a few labeled lines per intent, matched exactly, then a
short deterministic fallback. Chat and small talk finish without search.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pair.search.answer import fact_subject, fact_topic
from pair.turn.search_ask import explicit_search
from pair.turn.shape import ATTACH_MARK, user_question

CHAT = "chat"
KNOWLEDGE = "knowledge"
FRESH = "fresh"
TOOL = "tool"
FOLLOW = "followup"
OPEN = "open"

# Labeled lines. Exact after case and space folding. Kept small on purpose.
_ROUTES: dict[str, tuple[str, ...]] = {
    KNOWLEDGE: (
        "what is photosynthesis",
        "explain recursion",
        "what is a binary search",
        "how does a transistor work",
    ),
    FRESH: (
        "latest nvidia stock price",
        "weather in fremont today",
        "latest news",
        "news about the launch",
    ),
    TOOL: (
        "read this image text",
        "read the text in this image",
        "ocr this",
        "what does this picture say",
    ),
    FOLLOW: (
        "make it shorter",
        "make it longer",
        "try again",
        "continue",
        "more detail",
    ),
}

_SMALL = (
    r"(?:hi|hello|hey|hiya|howdy|yo|sup|good\s+(?:morning|afternoon|evening|night)"
    r"|what'?s\s+up|how\s+are\s+you(?:\s+(?:doing|today))*|how'?s\s+it\s+going"
    r"|ok(?:ay)?|cool|nice|great|got\s+it|i\s+see|there|again"
    r"|thanks?(?:\s+(?:a\s+lot|so\s+much|again))?|thank\s+you(?:\s+(?:so|very)\s+much)?"
    r"|thx|ty|bye|goodbye|see\s+you(?:\s+later)?|who\s+are\s+you|what\s+are\s+you)"
)
# Whole line only. A greeting with a real question after it is not small talk.
_SMALLTALK = re.compile(rf"^{_SMALL}(?:[\s,]+{_SMALL})*$")

_LIVE_WORDS = frozenset(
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
    }
)
_TOOL_WORDS = frozenset(
    {"ocr", "image", "images", "picture", "pictures", "photo", "photos", "screenshot"}
)
_KNOWLEDGE_HEADS = (
    "what is",
    "what's",
    "who is",
    "explain",
    "define",
    "describe",
    "how does",
    "why is",
    "why do",
    "tell me about",
)


def _fold(text: str) -> str:
    return " ".join((text or "").strip().lower().split()).strip("?!.,;:\"'")


def _index() -> dict[str, str]:
    table: dict[str, str] = {}
    for name, rows in _ROUTES.items():
        for row in rows:
            table[_fold(row)] = name
    return table


_INDEX = _index()


@dataclass(frozen=True)
class Decision:
    intent: str
    search: bool
    images: bool
    canned: bool
    mode: str = "flash"


def _words(text: str) -> list[str]:
    return [word.strip("?!.,;:\"'") for word in text.split() if word.strip("?!.,;:\"'")]


def decide(prompt: str, *, forced: bool = False, prior: bool = False) -> Decision:
    """Classify one line. `forced` is the Search control. It does not search chat."""
    raw = prompt or ""
    question = _fold(user_question(raw))
    words = _words(question)
    bag = set(words)
    attached = ATTACH_MARK in raw
    asked = explicit_search(raw)
    labeled = _INDEX.get(question, "")

    if (
        attached
        or "read this image" in question
        or (bag & _TOOL_WORDS and "read" in bag)
    ):
        intent = TOOL
    elif labeled == TOOL:
        intent = TOOL
    elif _SMALLTALK.match(question):
        intent = CHAT
    elif labeled == FOLLOW or (
        prior and labeled == "" and question in {"shorter", "longer"}
    ):
        intent = FOLLOW
    elif any(
        question == row or question.startswith(row + " ") for row in _ROUTES[FOLLOW]
    ):
        intent = FOLLOW
    elif labeled == FRESH or asked or (bag & _LIVE_WORDS):
        intent = FRESH
    elif labeled == CHAT or labeled == KNOWLEDGE:
        intent = labeled
    elif question.startswith(_KNOWLEDGE_HEADS):
        intent = KNOWLEDGE
    elif labeled:
        intent = labeled
    else:
        intent = OPEN

    lookup = forced and (intent == FRESH or bool(fact_topic(question)))
    search = bool(asked or lookup or fact_subject(question))
    images = intent == TOOL
    canned = intent in {CHAT, KNOWLEDGE} and not prior and not attached
    return Decision(intent, search, images, canned)
