"""Numbers for a chart, read from pages the search found.

A ranked list on a page is usually an HTML table: a name column and a number
column. `rows_for` searches for the subject, reads the top pages in parallel
under one deadline, scores each table by how well its headings match the
subject, and returns the first rows of the best one. Every number returned is a
cell on a page; nothing is estimated. When no page has a table, numbers written
in the result snippets are used the same way, and when those are missing too the
caller gets [] and says so.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urlparse

from pair.search.answer import stems
from pair.search.lookup import _decode, _fetch, _web_get, _web_put, web_results
from pair.turn.chart import _SCALE, entities, fence, is_pie, pairs, wanted

PAGES = 4
PAGE_BYTES = 700_000
PAGE_S = 3.5
DEFAULT_ROWS = 8
_NOTE = re.compile(r"\[[^\]]*\]|\([^)]*\)|[*†‡§]")
_CELL = re.compile(r"[-+]?\$?\d[\d,]*(?:\.\d+)?\s?(%|[A-Za-z/²³]{1,9})?")
_BREAKS = {"br", "p", "li", "div", "tr"}
_SKIP = {"script", "style", "sup", "noscript"}


class _Tables(HTMLParser):
    """Top-level tables as (caption, rows of cell text)."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[tuple[str, list[list[str]]]] = []
        self._depth = 0
        self._skip = 0
        self._rows: list[list[str]] = []
        self._cells: list[str] = []
        self._text: list[str] | None = None
        self._caption: list[str] | None = None
        self._captioned = ""

    def handle_starttag(self, tag, attrs):
        if self._text is not None:
            self._text.append("\n" if tag in _BREAKS else " ")
        if tag == "table":
            self._depth += 1
            if self._depth == 1:
                self._rows, self._captioned = [], ""
        elif self._depth != 1:
            return
        elif tag == "tr":
            self._cells = []
        elif tag in ("td", "th"):
            self._text = []
        elif tag == "caption":
            self._caption = []
        elif tag in _SKIP:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "table":
            if self._depth == 1:
                self.tables.append((self._captioned, self._rows))
            self._depth = max(0, self._depth - 1)
        elif self._depth != 1:
            return
        elif tag in ("td", "th") and self._text is not None:
            self._cells.append(
                "\n".join(
                    " ".join(ln.split()) for ln in "".join(self._text).split("\n")
                )
            )
            self._text = None
        elif tag == "tr" and self._cells:
            self._rows.append(self._cells)
            self._cells = []
        elif tag == "caption" and self._caption is not None:
            self._captioned = " ".join("".join(self._caption).split())
            self._caption = None
        elif tag in _SKIP:
            self._skip = max(0, self._skip - 1)

    def handle_data(self, data):
        if self._depth != 1 or self._skip:
            return
        if self._text is not None:
            self._text.append(data)
        elif self._caption is not None:
            self._caption.append(data)


def _parsed(cell: str) -> tuple[float, str] | None:
    """(value, scale word) when the whole cell is a number with at most a short unit."""
    text = " ".join(_NOTE.sub("", cell).split()).lstrip("~≈€£")
    found = _CELL.fullmatch(text)
    if not found:
        return None
    number = re.match(r"[-+]?\$?\d[\d,]*(?:\.\d+)?", text)[0]
    return float(number.replace(",", "").replace("$", "")), _SCALE.get(
        (found[1] or "").lower(), ""
    )


def _number(cell: str) -> float | None:
    got = _parsed(cell)
    return got[0] if got else None


def _tidy(label: str) -> str:
    first = next((ln for ln in _NOTE.sub("", label).split("\n") if ln.strip()), "")
    return " ".join(re.split(r"[\u2013\u2014]", first)[0].split())


def _columns(rows: list[list[str]]) -> tuple[int, list[int], list[list[str]]]:
    """(label column, value columns, data rows) of a table, or (-1, [], [])."""
    width = max(map(len, rows))
    data = [
        r for r in rows if len(r) == width and any(_number(c) is not None for c in r)
    ]
    if len(data) < 3:
        return -1, [], []
    share = [
        sum(_number(r[i]) is not None for r in data) / len(data) for i in range(width)
    ]
    label = next(
        (
            i
            for i in range(width)
            if share[i] < 0.3 and all(re.search(r"[^\W\d_]", r[i]) for r in data)
        ),
        -1,
    )
    ranks = {
        i
        for i in range(width)
        if share[i] > 0.8
        and [_number(r[i]) for r in data] == list(range(1, len(data) + 1))
    }
    values = [i for i in range(width) if share[i] >= 0.8 and i not in ranks]
    return (label, values, data) if label >= 0 and values else (-1, [], [])


def _best(
    rows: list[list[str]], caption: str, wanted: set[str]
) -> tuple[float, list[tuple[str, float, str]], str]:
    label, values, data = _columns(rows)
    if label < 0:
        return 0.0, [], ""
    head = [r for r in rows if r not in data] or [[""] * len(rows[0])]
    words = {i: stems(" ".join(r[i] for r in head if i < len(r))) for i in values}
    pick = max(values, key=lambda i: (len(wanted & words[i]), -i))
    names = [(_tidy(r[label]), *(_parsed(r[pick]) or (None, ""))) for r in data]
    score = 3 * len(wanted & words[pick]) + min(len(data), 10) / 10
    title = " ".join(" ".join(r[pick] for r in head if pick < len(r)).split()[:3])
    return score, [(n, v, u) for n, v, u in names if n and v is not None], title


def tables_in(
    html: str, subject: str
) -> tuple[float, list[tuple[str, float, str]], str]:
    """The best table on a page for the subject: (score, rows, value heading)."""
    parser = _Tables()
    try:
        parser.feed(html)
    except Exception:
        pass
    wanted = stems(subject)
    best: tuple[float, list, str] = (0.0, [], "")
    for caption, rows in parser.tables:
        if rows and (found := _best(rows, caption, wanted))[0] > best[0]:
            best = found
    return best


def rows_for(
    subject: str, want: int, names: list[str], opener=None, budget: float = 6.0
) -> dict:
    """{"rows": [(label, value, "")], "head", "url"} for the subject; rows is []
    when nothing numeric was found."""
    deadline = time.monotonic() + budget
    results = web_results(subject, opener, PAGES, min(deadline, time.monotonic() + 4.0))

    def read(item: dict) -> tuple[float, list, str, str]:
        try:
            body, ctype = _fetch(
                item["url"],
                opener,
                min(PAGE_S, max(0.5, deadline - time.monotonic())),
                PAGE_BYTES,
            )
            score, found, head = (
                tables_in(_decode(body), subject) if "html" in ctype else (0.0, [], "")
            )
        except Exception:
            return 0.0, [], "", ""
        return score, found, head, item["url"]

    with ThreadPoolExecutor(max_workers=max(1, min(PAGES, len(results)))) as pool:
        read_all = list(pool.map(read, results[:PAGES]))
    best = max(
        range(len(read_all)), key=lambda i: (round(read_all[i][0], 1), -i), default=-1
    )
    _score, found, head, url = read_all[best] if best >= 0 else (0.0, [], "", "")
    if names:
        found = [r for r in found if any(w.lower() in r[0].lower() for w in names)]
    rows = found[: want or DEFAULT_ROWS]
    if len(rows) < 2:
        text = " ".join(str(r.get("snippet") or "") for r in results)
        rows = [p for p in _from_text(text, names)][: want or DEFAULT_ROWS]
        head, url = "", (results[0]["url"] if results else "")
    return {
        "rows": rows,
        "head": head,
        "url": url,
        "host": urlparse(url).netloc.removeprefix("www."),
    }


def _from_text(text: str, names: list[str]) -> list[tuple[str, float, str]]:
    found = pairs(text)
    if names:
        found = [p for p in found if any(w.lower() in p[0].lower() for w in names)]
    return found


def chart_reply(line: str, subject: str, opener=None) -> str:
    """`_chart_reply`, with a finished chart reused for the cache lifetime."""
    if opener is None and (hit := _web_get(line, "chart")):
        return hit["answer"]
    text = _chart_reply(line, subject, opener)
    if opener is None and text.startswith("```"):
        _web_put(line, {"status": "ok", "answer": text}, pinned="chart")
    return text


def _chart_reply(line: str, subject: str, opener=None) -> str:
    """The chart for a request with no data of its own, from numbers on pages.

    Fewer rows than asked for are charted with a note; no numbers at all is a
    plain statement, never an invented chart."""
    want = wanted(line)
    found = rows_for(subject, want, entities(subject), opener)
    rows, host = found["rows"], found["host"]
    title = subject[:1].upper() + subject[1:]
    head = re.sub(r"[^\w\s()/%$.-]", "", found["head"]).strip() or "value"
    if len(rows) >= 2:
        text = fence(rows, title, is_pie(line), head)
        if want and len(rows) < want:
            text += f"\n\nOnly {len(rows)} of the {want} rows had numbers on the page, so the chart shows those."
        return f"{text}\n\nSources: {host}" if host else text
    if rows:
        label, number, _unit = rows[0]
        return f"| label | {head} |\n| --- | --- |\n| {label} | {number:g} |\n\nI found only one number, so there is nothing to chart.\n\nSources: {host}"
    return (
        "I couldn't find numbers to chart for that, so I haven't drawn a chart. "
        "Give me the values (for example: chart chips 3, pretzels 5) and I will."
    )
