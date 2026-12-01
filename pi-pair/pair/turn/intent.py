"""One decision for a turn: does it ask about the world.

With Search on, a turn is searched unless it is a closed local task. Calculation
and charts are closed by construction (the line parses). Everything else is
sorted by one cheap model call (`turn.route`): greetings and questions about the
assistant, and work on the user's own text, stay local; the rest is searched,
and so is any turn the call cannot sort. The call also writes a follow-up as a
standalone question. Callers with no model pass no `route` and get no search.
"""

from __future__ import annotations

from dataclasses import dataclass

from pair.search.plan import Plan, understand
from pair.turn.route import CHAT as ROUTE_CHAT
from pair.turn.route import WORLD
from pair.turn.shape import ATTACH_MARK, user_question

CHAT = "chat"
TOOL = "tool"
FOLLOW = "followup"
ASK = "ask"


@dataclass(frozen=True)
class Decision:
    intent: str
    search: bool
    images: bool
    plan: Plan
    mode: str = "flash"


def decide(
    prompt: str,
    *,
    forced: bool = False,
    prior: bool = False,
    before: str = "",
    answer: str = "",
    route=None,
) -> Decision:
    """Classify one line. `forced` is the Search control: off never searches.

    `route(line, before, answer) -> (label, question)` sorts the line. `before`
    is the previous user line of this chat and `answer` the reply to it.
    """
    raw = prompt or ""
    line = user_question(raw)
    plan = understand(line)
    if ATTACH_MARK in raw:
        return Decision(TOOL, False, True, plan)
    if plan.local:
        return Decision(ASK, False, False, plan)
    if route is None:
        return Decision(ASK, forced, False, plan)
    label, question = route(line, before, answer)
    if label == ROUTE_CHAT:
        return Decision(CHAT, False, False, plan)
    if label != WORLD:
        return Decision(FOLLOW if prior else ASK, False, False, plan)
    return Decision(ASK, forced, False, understand(question))
