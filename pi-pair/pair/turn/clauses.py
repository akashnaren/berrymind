"""The separate asks in one line, so each is answered on its own."""

from __future__ import annotations

import re

MAX_CLAUSES = 3
_REFERS = frozenset(
    "it its they their them this that these those he his him she her there".split()
)
_BREAK = re.compile(
    r"(?<=[.?!;])\s+|\n+|,?\s+(?:and\s+)?then\s+|,\s+(?:and\s+)?(?=[a-z]+\s)|\s+and\s+(?=(?:also\s+)?%s\b)"
    % "(?:what|whats|what's|who|when|where|why|how|which|is|are|do|does|can|tell|list|name|give|show|convert|calculate|chart|plot|graph)",
    re.I,
)


def leans(line: str) -> bool:
    """True when a line cannot stand alone: it is very short, or points back with
    a pronoun and names nothing itself."""
    words = re.findall(r"[a-z']+", line.lower())
    return len(line.split()) <= 4 or (
        bool(_REFERS & set(words)) and not re.search(r"\s[A-Z]", line)
    )


def split(text: str) -> list[str]:
    """The separate asks in one line. A part needs three words to stand alone."""
    parts = [p.strip(" ,;") for p in _BREAK.split(text) if p and p.strip(" ,;")]
    merged: list[str] = []
    for part in parts:
        if merged and len(part.split()) < 3:
            merged[-1] += " " + part
        else:
            merged.append(part)
    refers = any(
        _REFERS & set(re.findall(r"[a-z']+", p.lower()))
        and not re.search(r"\s[A-Z]", p)
        for p in merged[1:]
    )
    return merged if 1 < len(merged) <= MAX_CLAUSES and not refers else [text]
