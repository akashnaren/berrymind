"""One decision for a turn. No model call and no embed hop.

Frontier tool routers let the model choose (`tool_choice=auto`) or embed the
line and compare it with labeled routes. Both cost a model pass. This is the
rule list instead: what the line asks (see `search.plan`), then how the answer
is grounded. Closed tasks (chat, identity, calculation, rewriting the user's
own text) stay local. One named thing and one property is an attribute lookup
that falls through to retrieval on a miss. Everything else about the world is
retrieval: with Search on that is the residual class, not a keyword match.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pair.search.plan import Plan, understand
from pair.turn.search_ask import explicit_search
from pair.turn.shape import ATTACH_MARK, user_question

CHAT = "chat"
TOOL = "tool"
FOLLOW = "followup"
ASK = "ask"

LOCAL = "local"
ATTRIBUTE = "attribute"
RETRIEVE = "retrieve"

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

_PICTURE_WORDS = frozenset(
    {"ocr", "image", "images", "picture", "pictures", "photo", "photos", "screenshot"}
)
_READ_WORDS = frozenset({"read", "say", "says", "text", "ocr"})


def _fold(text: str) -> str:
    return " ".join((text or "").strip().lower().split()).strip("?!.,;:\"'")


@dataclass(frozen=True)
class Decision:
    intent: str
    grounding: str
    images: bool
    plan: Plan
    mode: str = "flash"

    @property
    def search(self) -> bool:
        return self.grounding != LOCAL


def decide(
    prompt: str,
    *,
    forced: bool = False,
    prior: bool = False,
    before: str = "",
    answer: str = "",
) -> Decision:
    """Classify one line. `forced` is the Search control. It does not search chat.

    `before` is the previous user line of this chat and `answer` the reply to
    it, for a follow-up like "and Germany?" or "the first one". The plan
    carries the resolved line.
    """
    raw = prompt or ""
    plan = understand(user_question(raw), before, answer)
    question = _fold(plan.query)
    bag = {word.strip("?!.,;:\"'") for word in question.split()}

    if ATTACH_MARK in raw or (bag & _PICTURE_WORDS and bag & _READ_WORDS):
        intent = TOOL
    elif _SMALLTALK.match(question):
        intent = CHAT
    elif (prior and question in {"shorter", "longer"}) or any(
        question == row or question.startswith(row + " ") for row in _FOLLOW
    ):
        intent = FOLLOW
    else:
        intent = ASK

    asked = explicit_search(raw)
    closed = plan.local or plan.closed or intent in (CHAT, FOLLOW)
    if plan.local or (closed and not asked):
        grounding = LOCAL
    elif not (asked or forced or plan.kind in ("capital", "fact")):
        grounding = LOCAL
    elif plan.structured:
        grounding = ATTRIBUTE
    else:
        grounding = RETRIEVE
    return Decision(intent, grounding, intent == TOOL, plan)
