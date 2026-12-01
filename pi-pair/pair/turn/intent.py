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

from pair.turn import calc, chart
from pair.turn.clauses import split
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
    local: str = ""
    query: str = ""
    chart: str = ""  # a chart request whose numbers have to be looked up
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
    local = (calc.answer(line) if len(split(line)) == 1 else "") or chart.reply(line)
    if ATTACH_MARK in raw:
        return Decision(TOOL, False, True, query=line)
    if local:
        return Decision(ASK, False, False, local, line)
    if forced and (what := chart.subject(line)):
        return Decision(ASK, True, False, query=what, chart=what)
    if route is None:
        return Decision(ASK, forced, False, query=line)
    label, question = route(line, before, answer)
    if label == ROUTE_CHAT:
        return Decision(CHAT, False, False, query=line)
    if label != WORLD:
        return Decision(FOLLOW if prior else ASK, False, False, query=line)
    return Decision(ASK, forced, False, query=question)
