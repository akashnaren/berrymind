from __future__ import annotations

import json
import threading
import time
from urllib.parse import urlparse

from pair.flywheel.miss_queue import node_role
from pair.mesh.offload import lookup_for_brain, search_wait
from pair.model.chat_once import warm_in_flight
from pair.model.knobs import search_note_limit
from pair.model.modes import mode_table
from pair.routes.base import safe_write
from pair.search.answer import (
    NO_FACT,
    conflict,
    from_memory,
    ground_reply,
)
from pair.search.providers import keep_miss
from pair.search.retrieve import lookup_web
from pair.turn.route import ask
from pair.turn.shape import EXTRACT_RULE, page_notes, search_result_text, strip_echo

FLASH_SOURCE_CAP = 3
PRO_SOURCE_CAP = 8
SEARCH_BUDGET_S = 4.0
SEARCH_BODY_CAP = 4096


def _is_pro(model: str) -> bool:
    pro = str(mode_table().get("pro") or "")
    return bool(pro) and str(model or "") == pro


def _source_cap(model: str) -> int:
    """Flash reads fewer pages. Pro keeps the wider set."""
    return PRO_SOURCE_CAP if _is_pro(model) else FLASH_SOURCE_CAP


def _join_cancel(thread, timeout: float | None, cancel=None) -> None:
    """Wait for a side thread, and notice a disconnect about four times a second."""
    if thread is None:
        return
    if cancel is None:
        thread.join(timeout)
        return
    deadline = None if timeout is None else time.monotonic() + timeout
    while thread.is_alive():
        cancel.check()
        if deadline is not None and time.monotonic() >= deadline:
            return
        thread.join(0.25)


def _begin_lookup(prompt: str, model: str, sources=()) -> dict:
    """Start the lookup before the decode slot, so it overlaps the queue wait."""
    cap = _source_cap(model)
    holder: dict = {}
    started = time.perf_counter()
    deadline = time.monotonic() + search_wait(prompt, sources)

    def _lookup() -> None:
        try:
            holder["found"] = lookup_for_brain(
                prompt,
                local=lookup_web,
                limit=cap,
                deadline=deadline,
                sources=sources,
            )
        except Exception:
            holder["found"] = None

    lookup = threading.Thread(target=_lookup, name="search-lookup", daemon=True)
    lookup.start()
    return {
        "thread": lookup,
        "holder": holder,
        "deadline": deadline,
        "started": started,
        "cap": cap,
    }


def _with_search(
    messages,
    prompt: str,
    model: str = "",
    cancel=None,
    job: dict | None = None,
    sources=(),
):
    """On pi4, attach public notes when a lookup already ran. Failures stay local.

    The lookup is capped so a slow search cannot hold the first token. An
    in-flight model warm runs beside the join.
    """
    warm = warm_in_flight()
    if not (prompt or "").strip():
        _join_cancel(warm, 40, cancel)
        return messages, None
    if job is None:
        job = _begin_lookup(prompt, model, sources)
    lookup = job["thread"]
    holder = job["holder"]
    cap = int(job["cap"])
    remain = max(0.0, float(job["deadline"]) - time.monotonic())
    _join_cancel(lookup, remain, cancel)
    found = holder.get("found") if not lookup.is_alive() else None
    found = keep_miss(prompt, found, sources)
    status = found.get("status")
    if status not in ("ok", "failed"):
        status = "failed"
    sources = []
    for item in found.get("sources") or []:
        if len(sources) >= cap:
            break
        if not isinstance(item, dict):
            continue
        url = _source_url(str(item.get("url") or ""))
        if not url:
            continue
        title = str(item.get("title") or url).strip() or url
        row = {"title": title[:120], "url": url}
        name = str(item.get("source") or "").strip()
        date = str(item.get("date") or "").strip()
        if name:
            row["source"] = name[:80]
        if date:
            row["date"] = date[:40]
        sources.append(row)
    full = str(found.get("context") or "").strip()
    limit = search_note_limit(pro=_is_pro(model))
    shown = page_notes(search_result_text(full, len(full)), limit) if limit > 0 else ""
    note = {"status": status, "sources": sources, "context": full}
    answer = str(found.get("answer") or "").strip()
    if answer:
        note["answer"] = answer
    if status == "ok" and shown:
        note["prompt_note"] = shown
    note["trace"] = {
        **(found.get("trace") or {}),
        "status": status,
        "note_chars": len(shown),
        "sources": len(sources),
    }
    via = found.get("via")
    if via:
        note["trace"]["via"] = via
    _join_cancel(warm, 40, cancel)
    return messages, note


def _searched(search_note) -> bool:
    """True when this turn already received a search result."""
    return isinstance(search_note, dict) and search_note.get("status") == "ok"


def _source_count(search_note) -> int:
    if not isinstance(search_note, dict):
        return 0
    sources = search_note.get("sources")
    return len(sources) if isinstance(sources, list) else 0


def _source_url(url: str) -> str:
    """http(s) link with no userinfo. Anything else is dropped before the page."""
    text = (url or "").strip()
    if not text or text.startswith("//") or any(ch in text for ch in "\r\n\t "):
        return ""
    parsed = urlparse(text)
    if parsed.scheme not in ("http", "https"):
        return ""
    if not parsed.hostname or parsed.username or parsed.password:
        return ""
    return text


DRAFT_PREDICT = 80
EXTRACT_PREDICT = 160
DRAFT_WAIT_S = 20.0
DRAFT_TEMPERATURE = 0.3
DRAFT_RULE = (
    "Answer in one or two short sentences from what you know. If you are not sure, "
    "say so. Do not guess a name, a number, or a date."
)


class SearchRoutes:
    def _begin_draft(self, peer, kind: str, model: str, question: str) -> None:
        """The model's own answer from memory, written while the search runs."""
        box = self._draft = {"text": ""}
        rows = [
            {"role": "system", "content": DRAFT_RULE},
            {"role": "user", "content": question},
        ]

        def write() -> None:
            try:
                box["text"] = ask(
                    peer, kind, model, rows, DRAFT_PREDICT, DRAFT_TEMPERATURE
                )
            except Exception:
                pass

        box["thread"] = threading.Thread(target=write, name="draft", daemon=True)
        box["thread"].start()

    def _reread(self, note) -> str:
        """One clearer pass when the first reply threw the notes away."""
        turn = getattr(self, "_model_turn", None)
        notes = (
            str(note.get("prompt_note") or note.get("context") or "")
            if isinstance(note, dict)
            else ""
        )
        if not turn or not notes:
            return ""
        peer, kind, model = turn
        question = getattr(self, "_search_query", "") or ""
        rows = [
            {"role": "system", "content": f"{notes}\n{EXTRACT_RULE}"},
            {"role": "user", "content": question},
        ]
        try:
            return ask(peer, kind, model, rows, EXTRACT_PREDICT, 0.0)
        except Exception:
            return ""

    def _ground(self, reply: str, note) -> str:
        """The reply the sources support. Nothing they support is the draft."""
        grounded = ground_reply(strip_echo(reply), note, self._reread)
        if grounded != NO_FACT and (
            split := conflict(getattr(self, "_search_query", ""), note)
        ):
            return split
        draft = self._draft_text()
        return (
            from_memory(draft)
            if grounded == NO_FACT and draft is not None
            else grounded
        )

    def _draft_text(self) -> str | None:
        """The draft, or None when this turn wrote none."""
        box = getattr(self, "_draft", None)
        if not box:
            return None
        box["thread"].join(DRAFT_WAIT_S)
        return box["text"]

    def _timed_search(self, *args, job=None, **kwargs):
        started = time.perf_counter()
        try:
            messages, note = _with_search(
                *args, job=job, sources=self._sources, **kwargs
            )
            self._trace = (
                dict(note.get("trace") or {}) if isinstance(note, dict) else {}
            )
            return messages, note
        finally:
            origin = job["started"] if isinstance(job, dict) else started
            self._search_ms = int((time.perf_counter() - origin) * 1000)

    def _search(self) -> None:
        """DuckDuckGo lookup on the health host. This route does not decode."""
        if node_role() != "health":
            self._error("search is served on the health host", status=403)
            return
        row = self._read_json(
            cap=SEARCH_BODY_CAP,
            label="search body",
            oversize="search query is too long",
            empty_ok=True,
        )
        if row is None:
            return
        query = str(row.get("q") or row.get("query") or "")
        wanted = row.get("sources")
        found = lookup_web(query, sources=wanted if isinstance(wanted, list) else ())
        if not isinstance(found, dict):
            found = {}
        payload = {
            "status": found.get("status") or "failed",
            "sources": found.get("sources") or [],
            "context": found.get("context") or "",
        }
        answer = str(found.get("answer") or "").strip()
        if answer:
            payload["answer"] = answer
        body = json.dumps(payload).encode()
        self.send_response(200)
        self._cors()
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        safe_write(self, body)
