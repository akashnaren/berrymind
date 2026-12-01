"""Charts: the plot fence for a request, from its own numbers or from a page.

"chart snacks: chips 3, pretzels 5" has every number the table needs, in any
order of words and separators, so `pairs` reads (label, value) pairs from free
text and the fence is built without the model. "plot sin(x)" is a fence the
renderer evaluates. A request with no numbers of its own ("population of the 5
largest US cities as a bar chart") is a data request: `subject` is what to look
up and `fence` turns the rows found into the same fence.
"""

from __future__ import annotations

import re

from pair.turn.calc import evaluate_expr

_ASK = re.compile(
    r"\b(?:(?:bar|line|pie|column)\s+)?(?:chart|plot|graph|visuali[sz]e)\b", re.I
)
_LEAD = re.compile(
    r"^[\s:,\-]*(?:(?:of|for|with|showing|shows?|that\s+shows?|this|these|it|as|into|a|an|the|(?:(?:bar|line|pie)\s+)?(?:chart|plot|graph))\b[\s:,\-]*)*",
    re.I,
)
_PRE = re.compile(
    r"^(?:please|can you|could you|pls|make|draw|create|show|give|build|i want|i need|me|an?)\b[\s,]*",
    re.I,
)
_NUM = r"[-+]?\$?\d[\d,]*(?:\.\d+)?"
_SCALE = {
    "%": "%",
    "k": "thousand",
    "thousand": "thousand",
    "m": "million",
    "mm": "million",
    "million": "million",
    "b": "billion",
    "bn": "billion",
    "billion": "billion",
    "t": "trillion",
    "trillion": "trillion",
}
_FACTOR = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}
_TOKEN = re.compile(rf"({_NUM})\s?(%|[a-z]+(?!\w))?|([^\W\d_][\w'&.-]*)", re.I)
_EDGE = frozenset(
    "a an the of and or with has have had is are was were at in on for to by as "
    "sold got total about around approximately".split()
)
_JOIN = frozenset("with having where whose containing including".split())
_FILLER = re.compile(r"[,;&\n]+|\s+and\s+|\s+(?:vs\.?|versus)\s+", re.I)
_LABELLED = re.compile(r"\s*[^\W\d_]")
_PIE = re.compile(r"\bpie\b", re.I)
_RANK = re.compile(r"\b(\d{1,2})\b")
_WORDS = {
    w: i
    for i, w in enumerate("one two three four five six seven eight nine ten".split(), 1)
}


def _value(text: str) -> float:
    return float(text.replace(",", "").replace("$", ""))


def _groups(text: str) -> list[tuple[list[str], str, str]]:
    """(label words, number, scale) per number in one clause. A number goes with
    the words before it, or, when the clause opens with a number, those after."""
    tokens: list[tuple[str, str, str]] = []
    for found in _TOKEN.finditer(text):
        if found[3]:
            tokens.append(("w", found[3], ""))
        else:
            unit = _SCALE.get((found[2] or "").lower(), "")
            tokens.append(("n", found[1], unit))
            if found[2] and not unit:
                tokens.append(("w", found[2], ""))
    leading = bool(tokens) and tokens[0][0] == "n"
    groups: list[tuple[list[str], str, str]] = []
    words: list[str] = []
    for kind, word, unit in tokens:
        if kind == "w":
            (groups[-1][0] if leading and groups else words).append(word)
        elif leading:
            groups.append(([], word, unit))
        else:
            groups.append((words, word, unit))
            words = []
    if not leading and len(groups) >= 2:
        rest = sorted(len(g[0]) for g in groups[1:])
        extra = len(groups[0][0]) - rest[len(rest) // 2]
        if rest[len(rest) // 2] and extra > 0:
            groups[0] = (groups[0][0][extra:], groups[0][1], groups[0][2])
    return groups


def pairs(text: str) -> list[tuple[str, float, str]]:
    """(label, value, scale word) for each labelled number in free text."""
    found: list[tuple[str, float, str]] = []
    for clause in _FILLER.split(text or ""):
        head, colon, rest = clause.partition(":")
        if colon and not re.search(r"\d", head) and _LABELLED.match(rest):
            clause = rest
        for label_words, number, unit in _groups(clause):
            label = list(label_words)
            for at in range(len(label) - 1, -1, -1):
                if label[at].lower() in _JOIN:
                    label = label[at + 1 :]
                    break
            while label and label[0].lower() in _EDGE:
                label.pop(0)
            while label and label[-1].lower() in _EDGE:
                label.pop()
            label = [w for w in label if w.lower().strip(".:") not in ("chart", "plot")]
            while (
                len(label) > 1
                and label[-1].islower()
                and any(w[:1].isupper() for w in label[:-1])
            ):
                label.pop()
            if label:
                found.append((" ".join(label).strip(".,:"), _value(number), unit))
    return found


def _body(line: str) -> tuple[str, str]:
    """(request text with the chart word cut out, what the chart is called)."""
    match = _ASK.search(line)
    if not match:
        return "", ""
    after = _LEAD.sub("", line[match.end() :]).strip()
    before = _PRE.sub("", line[: match.start()]).strip(" ,:")
    text = after if re.search(r"\d", after) else (before or after)
    title = ""
    head, colon, rest = text.partition(":")
    if colon and not re.search(r"\d", head) and _LABELLED.match(rest):
        title, text = head.strip(), rest
    return text, title


def reply(text: str) -> str | None:
    """The plot fence for a chart request that carries its own data, else None."""
    line = " ".join((text or "").split()).strip(" .!?")
    body, title = _body(line)
    if not body:
        return None
    expr = re.sub(r"(?i)^y\s*=\s*", "", re.split(r"(?i)\bwith\b", body)[-1].strip())
    if re.search(r"\bx\b", expr) and evaluate_expr(expr, {"x": 1.0}) is not None:
        return f"```plot\n{expr}\n```"
    found = _dedupe(pairs(body))
    if len(found) >= 2 and _plain(body, found):
        return fence(found, title, bool(_PIE.search(line)))
    return None


def _plain(body: str, found: list) -> bool:
    """True when the numbers are the data: a short run of labelled values, not a
    sentence that happens to hold a count ("the 5 largest cities")."""
    return all(len(label.split()) <= 4 for label, _v, _u in found) and (
        len(found) >= 3 or len(body.split()) <= 5 * len(found) + 1
    )


def _dedupe(found: list) -> list:
    seen: set[str] = set()
    rows = []
    for label, number, unit in found:
        if label.lower() not in seen:
            seen.add(label.lower())
            rows.append((label, number, unit))
    return rows


def fence(
    found: list[tuple[str, float, str]],
    title: str = "",
    pie: bool = False,
    head: str = "value",
) -> str:
    """A plot fence. A scale word every row shares goes in the header; mixed
    scales are multiplied out."""
    units = {u for _l, _v, u in found}
    shared = units.pop() if len(units) == 1 else ""
    rows = []
    for label, number, unit in found:
        if not shared and unit in _FACTOR:
            number *= _FACTOR[unit]
        rows.append(f"| {label.replace('|', '/')} | {number:g} |")
    column = f"{head} ({shared})" if shared else head
    lines = ["```plot"]
    if pie:
        lines.append("type: pie")
    if title:
        lines.append(f"title: {title}")
    lines += [f"| label | {column} |", "| --- | --- |", *rows, "```"]
    return "\n".join(lines)


def subject(text: str) -> str:
    """What a chart request with no data of its own asks to look up, or "" when
    the line is no chart request or carries its data."""
    line = " ".join((text or "").split()).strip(" .!?")
    match = _ASK.search(line)
    if not match or reply(line):
        return ""
    rest = _PRE.sub("", _ASK.sub(" ", line).strip())
    rest = re.sub(
        r"(?i)\b(?:as|in|into|on|with)(?:\s+an?)?\s*$", "", _LEAD.sub("", rest).strip()
    )
    return " ".join(rest.split())


def wanted(text: str) -> int:
    """How many rows the request asks for: a digit or a number word, else 0."""
    for word in re.findall(r"[a-z]+|\d+", (text or "").lower()):
        if word.isdigit() and 2 <= int(word) <= 20:
            return int(word)
        if word in _WORDS and word != "one":
            return _WORDS[word]
    return 0


def entities(text: str) -> list[str]:
    """Capitalized names the request lists ("France, Germany and Italy"), or []
    when it names fewer than two."""
    names = re.findall(r"[A-Z][\w'.-]*(?:\s+[A-Z][\w'.-]*)*", text or "")
    return names if len(names) >= 2 else []


def is_pie(text: str) -> bool:
    return bool(_PIE.search(text or ""))
