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
from pair.search.passages import unique
from pair.search.providers import Run, budget, pinned, select
from pair.turn.clauses import split

FAST_S = 0.8
PASSAGE_BUDGET = 240
READ_EXTRA = 2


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
    payload["trace"] = {
        "clauses": len(parts),
        "providers": [
            n for f in found for n in f.get("trace", {}).get("providers", [])
        ],
        "passages": sum(f.get("trace", {}).get("passages", 0) for f in found),
    }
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
    tag = ",".join(p.name for p in pinned(sources)) + (f"#{count}" if limit else "")
    # Callers that pass an opener (tests, one-off fetches) always hit the network.
    cacheable = opener is None
    if cacheable:
        cached = _web_get(text, tag)
        if cached is not None:
            return {**cached, "trace": {**cached.get("trace", {}), "cache": True}}

    def store(payload: dict, ttl: float | None = None) -> dict:
        if payload.get("status") == "ok":
            payload["trace"] = trace
        if cacheable:
            _web_put(text, payload, ttl, tag)
        return payload

    deadline = time.monotonic() + budget(text, sources)
    runs = sorted(
        (Run(p, text, opener, deadline) for p in select(text, sources)),
        key=lambda run: not run.provider.final,
    )
    trace: dict = {"providers": [run.provider.name for run in runs]}
    rows: list[dict] = []

    def search() -> None:
        rows.extend(web_results(text, opener, count, time.monotonic() + TOTAL_BUDGET))

    thread = threading.Thread(target=search, name="web-search", daemon=True)
    quick = time.monotonic() + FAST_S
    for run in runs:
        if run.provider.final and (
            found := run.result(max(0.0, quick - time.monotonic()))
        ):
            trace["answered"] = run.provider.name
            return store(found, run.provider.ttl)
    thread.start()
    for run in runs:
        found = run.result()
        if found and run.provider.final:
            trace["answered"] = run.provider.name
            return store(found, run.provider.ttl)
        if found:
            rows.insert(0, _lead(found))
    thread.join(max(0.0, deadline - time.monotonic()))
    results = unique(list(rows))
    trace["results"] = len(results)
    if not results:
        return store(_failed())
    # A caller that injects an opener supplies only the search page.
    if opener is None if deep is None else deep:
        results = _read_pages(
            results[: count + READ_EXTRA],
            opener,
            deadline,
            text,
            count * PASSAGE_BUDGET,
        )
        trace["passages"] = sum(r.get("passages", 0) for r in results)
    return store(_pack(results, count))
