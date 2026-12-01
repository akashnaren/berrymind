"""Rows for an answer that listed real things: name, note, link, thumbnail.

Each name goes to every provider that can look up one named thing (see
`Provider.lookup`), so images come from the registry, not from a host list. A
row whose provider gave no picture falls back to the og:image of its source
page. Every step is bounded by one deadline; a miss leaves the row without an
image. Nothing is proxied: rows carry the thumbnail's own URL.
"""

from __future__ import annotations

import re
import time
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from urllib.parse import urljoin, urlparse

from pair.search import providers
from pair.search.answer import entries
from pair.search.lookup import (
    _address_blocked,
    _decode,
    _fetch,
    _literal_ip,
    _public_http,
    _web_get,
    _web_put,
)

MAX_ROWS = 8
MIN_PICTURES = 2
BUDGET_S = 3.5
NAME_CAP = 100
NOTE_CAP = 160
URL_CAP = 400
_META = re.compile(r"<meta\b[^>]*>", re.I)
_OG = re.compile(r"""(?:property|name)\s*=\s*["']og:image(?::secure_url)?["']""", re.I)
_CONTENT = re.compile(r"""content\s*=\s*["']([^"']+)["']""", re.I)

LOOKUP_TTL = 3600.0


def _og_image(page: str, opener, deadline: float) -> str:
    """The og:image of a page, or "". A page that is not public http is skipped."""
    if not _public_http(page):
        return ""
    body, _ctype = _fetch(page, opener, max(0.2, deadline - time.monotonic()), 60_000)
    for tag in _META.findall(_decode(body)):
        found = _CONTENT.search(tag)
        if found and _OG.search(tag):
            return urljoin(page, unescape(found[1]))
    return ""


def _named(name: str, opener, deadline: float) -> dict:
    """The first provider lookup that knows `name`, else {}."""
    for provider in providers.enabled():
        if provider.lookup is None:
            continue
        tag = f"lookup:{provider.name}"
        if opener is None and (hit := _web_get(name, tag)):
            return hit["found"]
        stop = min(deadline, time.monotonic() + provider.timeout)
        try:
            found = provider.lookup(name, opener, stop)
        except Exception:
            continue
        if found:
            if opener is None:
                _web_put(name, {"status": "ok", "found": found}, LOOKUP_TTL, tag)
            return found
    return {}


def _link(name: str, sources: list[dict]) -> dict:
    """The page the search read that is about `name`."""
    wanted = name.casefold()
    for source in sources:
        if wanted in str(source.get("title") or "").casefold():
            return source
    return {}


def _row(name: str, note: str, sources: list[dict], opener, deadline: float) -> dict:
    found = _named(name, opener, deadline)
    cited = _link(name, sources)
    page = (found.get("sources") or [{}])[0]
    url = str(cited.get("url") or page.get("url") or "")
    image = (found.get("image") or {}).get("url") or ""
    if not image and cited.get("url"):
        try:
            image = _og_image(cited["url"], opener, deadline)
        except Exception:
            image = ""
    return {
        "name": name,
        "note": note or str(found.get("note") or ""),
        "url": url,
        "source": str(cited.get("source") or page.get("source") or ""),
        "image": image,
    }


def _https(url: object) -> str:
    """`url` if it is an https URL to a named public host, else ""."""
    text = str(url or "")
    host = urlparse(text).hostname or ""
    ip = _literal_ip(host)
    ok = text.startswith("https://") and len(text) <= URL_CAP and "." in host
    return text if ok and not (ip and _address_blocked(ip)) else ""


def clean_rows(rows: object) -> list[dict]:
    """Rows from a worker, trimmed and with only safe https links kept."""
    out = []
    for row in rows if isinstance(rows, list) else []:
        name = (
            str(row.get("name") or "").strip()[:NAME_CAP]
            if isinstance(row, dict)
            else ""
        )
        if not name:
            continue
        out.append(
            {
                "name": name,
                "note": str(row.get("note") or "").strip()[:NOTE_CAP],
                "url": _https(row.get("url")),
                "source": str(row.get("source") or "")[:40],
                "image": _https(row.get("image")),
            }
        )
    return out[:MAX_ROWS]


def list_cards(answer: str, sources: list[dict], opener=None) -> list[dict]:
    """Rows for a listed answer, or [] when it is not a list worth pictures."""
    listed = entries(answer)[:MAX_ROWS]
    if len(listed) < MIN_PICTURES:
        return []
    deadline = time.monotonic() + BUDGET_S
    with ThreadPoolExecutor(max_workers=len(listed)) as pool:
        futures = [
            pool.submit(_row, name, note, sources, opener, deadline)
            for name, note in listed
        ]
        rows = []
        for future, (name, note) in zip(futures, listed):
            try:
                rows.append(future.result(max(0.1, deadline - time.monotonic())))
            except Exception:
                rows.append({"name": name, "note": note})
    rows = clean_rows(rows)
    return rows if sum(1 for r in rows if r["image"]) >= MIN_PICTURES else []
