"""The turn router asks the model to sort each line, and a search turn writes a
draft beside the search. Tests sort by a table and skip the draft, so a fake
Ollama is not asked and its post counts and scripted replies stay about the turn."""

import pair.routes.chat as _chat
from pair.routes.search import SearchRoutes
from pair.turn.route import CHAT, TASK, WORLD

_SMALL = {
    "hi",
    "hello",
    "hey",
    "thanks",
    "thank you",
    "good morning",
    "how are you",
    "bye",
}
_WORK = ("write ", "rewrite ", "summarize ", "translate ", "fix ")


def _sort(peer, kind, model, line, before, answer):
    folded = line.lower().strip(" ?!.,")
    if folded in _SMALL:
        return CHAT, line
    if folded.startswith(_WORK):
        return TASK, line
    return WORLD, line


_chat.route = _sort
SearchRoutes._begin_draft = lambda self, *args: None
