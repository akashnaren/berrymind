"""One decision for a turn. No model call and no embed hop.

Frontier tool routers let the model choose (`tool_choice=auto`) or embed the
line and compare it with labeled routes. Both cost a model pass. This is the
rule list instead: what the line asks (see `search.plan`), then a short
deterministic classification. Chat and small talk finish without search.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pair.search.plan import Plan, understand
from pair.turn.search_ask import explicit_search
from pair.turn.shape import ATTACH_MARK, user_question

CHAT = "chat"
KNOWLEDGE = "knowledge"
FRESH = "fresh"
TOOL = "tool"
FOLLOW = "followup"
OPEN = "open"

_FOLLOW = (
    "make it shorter",
    "make it longer",
    "try again",
    "continue",
    "more detail",
)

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
_PICTURE_WORDS = frozenset(
    {"ocr", "image", "images", "picture", "pictures", "photo", "photos", "screenshot"}
)
_READ_WORDS = frozenset({"read", "say", "says", "text", "ocr"})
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


@dataclass(frozen=True)
class Decision:
    intent: str
    search: bool
    images: bool
    plan: Plan
    mode: str = "flash"


def decide(
    prompt: str, *, forced: bool = False, prior: bool = False, before: str = ""
) -> Decision:
    """Classify one line. `forced` is the Search control. It does not search chat.

    `before` is the previous user line of this chat, for a follow-up like
    "and Germany?". The plan carries the resolved line.
    """
    raw = prompt or ""
    plan = understand(user_question(raw), before)
    question = _fold(plan.query)
    bag = {word.strip("?!.,;:\"'") for word in question.split()}
    asked = explicit_search(raw)

    if ATTACH_MARK in raw or (bag & _PICTURE_WORDS and bag & _READ_WORDS):
        intent = TOOL
    elif _SMALLTALK.match(question):
        intent = CHAT
    elif (prior and question in {"shorter", "longer"}) or any(
        question == row or question.startswith(row + " ") for row in _FOLLOW
    ):
        intent = FOLLOW
    elif asked or bag & _LIVE_WORDS or plan.kind in ("weather", "quote", "news"):
        intent = FRESH
    elif question.startswith(_KNOWLEDGE_HEADS):
        intent = KNOWLEDGE
    else:
        intent = OPEN

    ground = plan.kind in ("capital", "fact") or (
        forced and (intent == FRESH or plan.kind == "topic")
    )
    return Decision(intent, bool(asked or ground), intent == TOOL, plan)
