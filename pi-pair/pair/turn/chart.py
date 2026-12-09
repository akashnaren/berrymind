"""A chart whose data is in the request: build the plot fence, skip the model.

"chart north 2 and south 4" has every number the table needs, and "plot sin(x)"
is a plot fence the renderer evaluates. Anything vaguer is left to the model.
"""

from __future__ import annotations

import re

from pair.turn.calc import evaluate_expr

_ASK = re.compile(
    r"^(?:please\s+)?(?:make|draw|create|show|give\s+me)?\s*(?:me\s+)?(?:an?\s+)?"
    r"(?:(?:bar|line|pie)\s+)?(?:chart|plot|graph)\s*(?:of|for|with|showing)?\s*(.+)$",
    re.I,
)
_PAIR = re.compile(
    r"^(?:the\s+)?(\w+(?:\s\w+){0,2}?)\s*(?:[:=]|\bat\b|\bis\b)?\s*(-?\d+(?:\.\d+)?)$"
)
_SPLIT = re.compile(r"\s*(?:,|;|\band\b|&)\s*", re.I)


def reply(text: str) -> str | None:
    """The plot fence for a chart request that carries its own data, else None."""
    match = _ASK.match(" ".join((text or "").split()).strip(" .!?"))
    if not match:
        return None
    body = re.sub(r"(?i)^y\s*=\s*", "", re.split(r"(?i)\bwith\b", match[1])[-1].strip())
    pairs = [_PAIR.match(part) for part in _SPLIT.split(body) if part]
    if len(pairs) >= 2 and all(pairs):
        rows = "\n".join(f"| {p[1].strip()} | {p[2]} |" for p in pairs)
        return f"```plot\n| label | value |\n| --- | --- |\n{rows}\n```"
    if re.search(r"\bx\b", body) and evaluate_expr(body, {"x": 1.0}) is not None:
        return f"```plot\n{body}\n```"
    return None
