"""Does this turn need the world? Cheap model calls, no cue lists.

The model labels the line with one word, from a few examples of each kind. A
greeting or a question about the assistant is small talk. Arithmetic, or work
on text the user supplied, is an edit. Anything else asks about the world and is
searched, which is also the answer when a call fails or the word is not one of
the two closed ones. A short line, or one that points back with a pronoun, is first written as a
standalone question after an earlier turn, so "and Korea?" or "how tall is it" are
labelled and searched for what they mean. A line that stands alone skips that call.
"""

from __future__ import annotations

import re

from pair.model.chat_once import chat_llamacpp, chat_ollama
from pair.model.think import peel_think
from pair.turn.clauses import leans

CHAT = "chat"
TASK = "task"
WORLD = "world"

LABEL_PREDICT = 4
QUESTION_PREDICT = 40
CONTEXT_CHARS = 240
QUESTION_WORDS = 24

_CLOSED = {"smalltalk": CHAT, "edit": TASK}
# Frame words. A rewrite has to share something the turn is actually about.
_FUNCTION = frozenset(
    "a an the and or of to in on for it its this that these those with from by at "
    "as be is are was were been being do does did done have has had having what "
    "which who when where why how can could should would will shall may might "
    "must not no nor but if then than too very just me my we our you your he him "
    "his she her they them their there here about into over many much more most "
    "some any please".split()
)
_LABEL_RULE = (
    "Label the user's message with one word.\n"
    "smalltalk: a greeting, thanks, goodbye, chit-chat, or a question about the "
    "assistant itself.\n"
    "edit: a request to rewrite, shorten, translate, summarize or fix text the user "
    "gave, or to do arithmetic.\n"
    "question: any request for information, explanation, advice, a recommendation, "
    "a comparison, or an opinion."
)
_LABEL_SHOTS = (
    ("what is the population of Brazil", "question"),
    ("hello there", "smalltalk"),
    ("make this friendlier: send the file now", "edit"),
    ("who invented the telephone", "question"),
    ("thank you so much", "smalltalk"),
    ("fix the grammar: me and him goes home", "edit"),
    ("\u00bfcu\u00e1ntos habitantes tiene Chile?", "question"),
    ("are you a robot", "smalltalk"),
    ("shorten this: it was a really long day", "edit"),
    ("what does the word melancholy mean", "question"),
    ("good night", "smalltalk"),
    ("translate 'thank you' into German", "edit"),
    ("who is the president of France", "question"),
    ("what are you capable of", "smalltalk"),
    ("summarize this: the meeting ran long and ended with no decision", "edit"),
    ("wie funktioniert ein Motor", "question"),
    ("hi", "smalltalk"),
    ("what is 8 times 7", "edit"),
    ("when did the Titanic sink", "question"),
    ("how is your day going", "smalltalk"),
    ("add 15 and 27", "edit"),
    ("weather in Oslo", "question"),
    ("recommend a good laptop for students", "question"),
    (
        "\u3069\u3053\u3067\u5bff\u53f8\u304c\u98df\u3079\u3089\u308c\u307e\u3059\u304b",
        "question",
    ),
    ("compare cats and dogs as pets", "question"),
)
_STANDALONE_RULE = (
    "Rewrite the last user message as one standalone question, filling in what it "
    "refers to from the earlier turn. If it already stands alone, repeat it "
    "unchanged. Reply with the question only."
)
_STANDALONE_SHOTS = (
    (
        "Earlier user message: capital of Chile\nEarlier reply: Santiago.\n"
        "Last user message: and Peru?",
        "what is the capital of Peru",
    ),
    (
        "Earlier user message: tell me about the Colosseum\nEarlier reply: The "
        "Colosseum is an amphitheatre in Rome.\nLast user message: when was it built",
        "when was the Colosseum built",
    ),
    (
        "Earlier user message: name 3 famous chefs\nEarlier reply: - Julia Child\n"
        "- Gordon Ramsay\n- Jacques Pepin\nLast user message: what is the second one "
        "known for",
        "what is Gordon Ramsay known for",
    ),
    (
        "Earlier user message: list 3 fruits\nEarlier reply: - apple\n- pear\n- plum\n"
        "Last user message: make that 5",
        "list 5 fruits",
    ),
    (
        "Earlier user message: cups in a quart\nEarlier reply: 4.\nLast user "
        "message: and a gallon?",
        "how many cups in a gallon",
    ),
    (
        "Earlier user message: hello\nEarlier reply: Hi!\nLast user message: how many "
        "legs does a spider have",
        "how many legs does a spider have",
    ),
)


def _shots(rule: str, shots, line: str) -> list:
    rows = [{"role": "system", "content": rule}]
    for asked, said in shots:
        rows += [
            {"role": "user", "content": asked},
            {"role": "assistant", "content": said},
        ]
    return [*rows, {"role": "user", "content": line}]


def label(reply: str) -> str:
    """CHAT, TASK, or WORLD from the model's word. Anything unclear is WORLD."""
    words = (reply or "").split()
    word = words[0].strip(":.,!*\"'").casefold() if words else ""
    return _CLOSED.get(word, WORLD)


def _content_words(text: str) -> set[str]:
    return {
        word
        for word in re.findall(r"[a-z0-9]+", (text or "").casefold())
        if len(word) > 2 and word not in _FUNCTION
    }


def _joined(line: str, before: str) -> str:
    """The follow-up asked again, with the previous question in front of it."""
    previous = " ".join((before or "").split())
    current = " ".join((line or "").split())
    if previous and current:
        return f"{previous} {current}"
    return current or previous


def standalone(reply: str, line: str, before: str = "") -> str:
    """The rewritten question, or the line itself when the rewrite is not one.

    A one-line rewrite that shares no content word with this line or the
    previous user turn is dropped. The line is then joined to that question.
    """
    text = (reply or "").replace("*", "").strip().strip("\"'")
    ok = text and "\n" not in text and len(text.split()) <= QUESTION_WORDS
    if not ok:
        return line
    anchors = _content_words(line) | _content_words(before)
    if anchors and not (anchors & _content_words(text)):
        return _joined(line, before)
    return text


def ask(
    peer, kind: str, model: str, messages: list, max_tokens: int, temperature=0.0
) -> str:
    """One short completion from the turn's own model."""
    chat = chat_llamacpp if kind == "llamacpp" else chat_ollama
    reply, _ = chat(peer, model, messages, temperature, max_tokens)
    return peel_think(reply)[0].strip()


def route(peer, kind: str, model: str, line: str, before: str, answer: str):
    """(label, question) for one line, from the turn's own model. A failed call
    searches the line as written."""
    try:
        asked = line
        if before and leans(line):
            turn = (
                f"Earlier user message: {before}\nEarlier reply: {answer[:CONTEXT_CHARS]}\n"
                f"Last user message: {line}"
            )
            rows = _shots(_STANDALONE_RULE, _STANDALONE_SHOTS, turn)
            asked = standalone(
                ask(peer, kind, model, rows, QUESTION_PREDICT), line, before
            )
        rows = _shots(_LABEL_RULE, _LABEL_SHOTS, asked)
        said = label(ask(peer, kind, model, rows, LABEL_PREDICT))
        return said, asked if said == WORLD else line
    except Exception:
        return WORLD, line
