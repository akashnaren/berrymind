"""One retrieve-and-verify path for any question.

A web search always runs. Providers that can answer the line (`providers`) run
beside it. A final provider (live weather, a quote, headlines) that returns in
time answers on its own, since no page can confirm what it says. Any other
provider's page is added to the search results as one more source, and the
whole set is read and handed to the model, which answers from the sources. A
provider that fails or is not confident changes nothing: the web answers.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from pair.search.lookup import (
    QUERY_CAP,
    SNIPPET_CAP,
    TOTAL_BUDGET,
    _failed,
    _pack,
    _read_pages,
    _result_limit,
    _web_get,
    _web_put,
    web_results,
)
from pair.search.providers import Run, budget, pinned, select
from pair.turn.clauses import split


def _combine(parts: list[str], found: list[dict]) -> dict:
    """One payload for several asks: every clause's notes under its own heading,
    a direct answer only when every clause had one."""
    done = [(p, f) for p, f in zip(parts, found) if f.get("status") == "ok"]
    if not done:
        return _failed()
    lines, sources, answers = [], [], []
    for part, item in zip(parts, found):
        if item.get("status") != "ok":
            lines.append(f'Nothing was found for "{part}".')
            continue
        lines.append(f'For "{part}":\n{item.get("answer") or item["context"]}')
        sources += [s for s in item.get("sources", []) if s not in sources]
        answers.append(item.get("answer", ""))
    payload = {"status": "ok", "sources": sources, "context": "\n".join(lines)}
    if len(done) == len(parts) and all(answers):
        payload["answer"] = "\n".join(answers)
    return payload


def _lead(found: dict) -> dict:
    """A provider's page, as one more search result."""
    source = (found.get("sources") or [{}])[0]
    return {
        "title": source.get("title", ""),
        "url": source.get("url", ""),
        "snippet": str(found.get("context") or "")[:SNIPPET_CAP],
    }


def lookup_web(
    query: str,
    opener=None,
    *,
    limit: int | None = None,
    deep: bool | None = None,
    sources=None,
) -> dict:
    """Search the web for a line, with the providers that can answer it beside.

    `sources` names providers to pin; unknown names are ignored.
    """
    text = " ".join((query or "").split())[:QUERY_CAP]
    if not text:
        return _failed()
    parts = split(text)
    if len(parts) > 1:
        with ThreadPoolExecutor(max_workers=len(parts)) as pool:
            found = list(
                pool.map(
                    lambda p: lookup_web(p, opener, limit=limit, sources=sources), parts
                )
            )
        return _combine(parts, found)
    count = _result_limit(limit)
    tag = ",".join(p.name for p in pinned(sources))
    # Callers that pass an opener (tests, one-off fetches) always hit the network.
    cacheable = opener is None and limit is None
    if cacheable:
        cached = _web_get(text, tag)
        if cached is not None:
            return cached

    def store(payload: dict, ttl: float | None = None) -> dict:
        if cacheable:
            _web_put(text, payload, ttl, tag)
        return payload

    deadline = time.monotonic() + budget(text, sources)
    runs = [Run(p, text, opener, deadline) for p in select(text, sources)]
    rows: list[dict] = []

    def search() -> None:
        rows.extend(web_results(text, opener, count, time.monotonic() + TOTAL_BUDGET))

    thread = threading.Thread(target=search, name="web-search", daemon=True)
    thread.start()
    for run in runs:
        found = run.result()
        if found and run.provider.final:
            return store(found, run.provider.ttl)
        if found:
            rows.insert(0, _lead(found))
    thread.join(max(0.0, deadline - time.monotonic()))
    results = list(rows)
    if not results:
        return store(_failed())
    # A caller that injects an opener supplies only the search page.
    if opener is None if deep is None else deep:
        results = _read_pages(results, opener, deadline)
    return store(_pack(results, count))
