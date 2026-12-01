"""Which parts of the fetched pages reach the model, and no repeats of them.

A page is cut into short passages, every passage of every page is scored against
the question with BM25, and the best ones that fit a character budget are kept,
near-identical ones once. A page is never pasted whole. `canon_url` and
`unique` drop the same page, or the same text, arriving twice.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from urllib.parse import parse_qsl, urlencode, urlparse

PASSAGE_CHARS = 160
PER_PAGE = 2
NEAR_SAME = 0.8
MIN_WORDS = 8
_WORD = re.compile(r"\w+")
_SENTENCE = re.compile(r"(?<=[a-z0-9][.!?])\s*(?=[A-Z])|(?<=[.!?])\s+")
_TRACKING = ("utm_", "fbclid", "gclid", "ref")


def terms(text: str) -> list[str]:
    """Lowercase words, with a plural s folded away."""
    return [
        w[:-1] if len(w) > 3 and w.endswith("s") else w
        for w in _WORD.findall((text or "").lower())
    ]


def canon_url(url: str) -> str:
    """The page a link names: no www, fragment, tracking query, or trailing slash."""
    parts = urlparse(url or "")
    query = [(k, v) for k, v in parse_qsl(parts.query) if not k.startswith(_TRACKING)]
    host = parts.netloc.lower().removeprefix("www.")
    return f"{host}{parts.path.rstrip('/')}" + (f"?{urlencode(query)}" if query else "")


def _like(a: set[str], b: set[str]) -> bool:
    return (
        min(len(a), len(b)) >= MIN_WORDS
        and len(a & b) / min(len(a), len(b)) >= NEAR_SAME
    )


def unique(rows: list[dict]) -> list[dict]:
    """Rows with each page once, and no row whose text repeats an earlier one."""
    seen: set[str] = set()
    shown: list[set[str]] = []
    kept = []
    for row in rows:
        url = canon_url(str(row.get("url") or ""))
        words = set(terms(f"{row.get('title', '')} {row.get('snippet', '')}"))
        if (url and url in seen) or any(_like(words, other) for other in shown):
            continue
        seen.add(url)
        shown.append(words)
        kept.append(row)
    return kept


def chunks(text: str, size: int = PASSAGE_CHARS) -> list[str]:
    """Sentences of useful length; a long one is cut at a word near `size`."""
    out: list[str] = []
    for sentence in _SENTENCE.split(" ".join((text or "").split())):
        while len(sentence) > size * 2:
            cut = sentence.rfind(" ", 0, size * 2) or size * 2
            out.append(sentence[:cut])
            sentence = sentence[cut:].strip()
        if len(sentence.split()) >= 4:
            out.append(sentence)
    return out


def best(
    question: str, pages: dict[int, str], budget: int
) -> dict[int, list[tuple[float, str]]]:
    """Per page, its best passages for the question: BM25 over all passages,
    near-duplicates once, at most `PER_PAGE` a page and `budget` characters."""
    asked = set(terms(question))
    rows = [(page, chunk) for page, text in pages.items() for chunk in chunks(text)]
    docs = [Counter(terms(chunk)) for _page, chunk in rows]
    if not asked or not docs:
        return {}
    avg = sum(sum(d.values()) for d in docs) / len(docs) or 1.0
    idf = {
        t: math.log(
            1
            + (len(docs) - sum(t in d for d in docs) + 0.5)
            / (sum(t in d for d in docs) + 0.5)
        )
        for t in asked
    }
    scored = []
    for (page, chunk), doc in zip(rows, docs):
        size = sum(doc.values()) or 1
        score = sum(
            idf[t] * doc[t] * 2.5 / (doc[t] + 1.5 * (0.25 + 0.75 * size / avg))
            for t in asked
            if t in doc
        )
        if score > 0:
            scored.append((score, page, chunk))
    out: dict[int, list[tuple[float, str]]] = {}
    shown: list[set[str]] = []
    used = 0
    for score, page, chunk in sorted(scored, key=lambda row: -row[0]):
        words = set(terms(chunk))
        if len(out.get(page, ())) >= PER_PAGE or any(_like(words, o) for o in shown):
            continue
        if used + len(chunk) > budget:
            continue
        out.setdefault(page, []).append((score, chunk))
        shown.append(words)
        used += len(chunk)
    return out
