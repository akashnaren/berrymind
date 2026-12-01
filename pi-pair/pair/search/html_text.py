"""Parsers for the public feeds the lookup fetches. No network.

The fetch path decides which URL is public and which address to pin.
This module only turns a response body into titles, links, and snippets.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from html.parser import HTMLParser
from urllib.parse import quote
from xml.etree import ElementTree as ET

_VOID = {
    "area",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "source",
    "wbr",
}
_SKIP = {"script", "style", "noscript"}
_HEADS = {"h1", "h2", "h3", "h4"}
_NUMBER = re.compile(r"^[\s\u00a0#]*\d{1,3}[.):]\s*")


class _ResultParser(HTMLParser):
    def __init__(self, unwrap, title_cap: int, snippet_cap: int) -> None:
        super().__init__(convert_charrefs=True)
        self._unwrap = unwrap
        self._title_cap = title_cap
        self._snippet_cap = snippet_cap
        self.results: list[dict] = []
        self._mode = ""
        self._depth = 0
        self._href = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        attr = {key: value or "" for key, value in attrs}
        classes = set(attr.get("class", "").split())
        if self._mode:
            if tag not in _VOID:
                self._depth += 1
            return
        if tag == "a" and "result__a" in classes:
            self._mode = "a"
            self._depth = 1
            self._href = attr.get("href", "")
            self._buf = []
        elif "result__snippet" in classes:
            self._mode = "s"
            self._depth = 1
            self._buf = []

    def handle_endtag(self, tag):
        if not self._mode or tag in _VOID:
            return
        self._depth -= 1
        if self._depth > 0:
            return
        text = " ".join("".join(self._buf).split())
        if self._mode == "a":
            url = self._unwrap(self._href)
            if url:
                title = (text or url)[: self._title_cap]
                self.results.append({"title": title, "url": url, "snippet": ""})
        elif self._mode == "s" and self.results and not self.results[-1]["snippet"]:
            self.results[-1]["snippet"] = text[: self._snippet_cap]
        self._mode = ""
        self._buf = []

    def handle_data(self, data):
        if self._mode:
            self._buf.append(data)


class _TextParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            self.parts.append(data)


def plain_text(raw: str, cap: int) -> str:
    parser = _TextParser()
    parser.feed(raw)
    text = " ".join("".join(parser.parts).split())
    head = text[:400].lower()
    if "password" in head and ("sign in" in head or "log in" in head):
        return ""
    return text[:cap]


class _HeadingParser(HTMLParser):
    """Text of h1-h4 elements, in page order."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[str] = []
        self._skip = 0
        self._open = 0
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self._skip += 1
        elif tag in _HEADS and not self._skip:
            self._open += 1

    def handle_endtag(self, tag):
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag in _HEADS and self._open:
            self._open -= 1
            if not self._open:
                self.rows.append(" ".join("".join(self._buf).split()))
                self._buf = []

    def handle_data(self, data):
        if self._open and not self._skip:
            self._buf.append(data)


def page_headings(raw: str, cap: int) -> str:
    """The headings of a page joined by ' | ', up to `cap` characters.

    A page that lists things names them in its headings, so they carry the
    items that a search snippet only describes. Numbering is dropped.
    """
    parser = _HeadingParser()
    parser.feed(raw)
    found: list[str] = []
    for row in parser.rows:
        text = _NUMBER.sub("", row).strip(" \u00a0\"'\u201c\u201d:")
        if 3 <= len(text) <= 70 and any(ch.isalpha() for ch in text):
            if text not in found:
                found.append(text)
    return _clip(" | ".join(found), cap)


def parse_result_page(
    page: str,
    limit: int,
    unwrap,
    title_cap: int,
    snippet_cap: int,
) -> list[dict]:
    parser = _ResultParser(unwrap, title_cap, snippet_cap)
    parser.feed(page)
    return parser.results[:limit]


class _LiteParser(HTMLParser):
    """DuckDuckGo lite: result-link anchors and result-snippet cells."""

    def __init__(self, unwrap, title_cap: int, snippet_cap: int) -> None:
        super().__init__(convert_charrefs=True)
        self._unwrap = unwrap
        self._title_cap = title_cap
        self._snippet_cap = snippet_cap
        self.results: list[dict] = []
        self._mode = ""
        self._depth = 0
        self._href = ""
        self._buf: list[str] = []

    def handle_starttag(self, tag, attrs):
        attr = {key: value or "" for key, value in attrs}
        classes = set(attr.get("class", "").split())
        if self._mode:
            if tag not in _VOID:
                self._depth += 1
            return
        if tag == "a" and "result-link" in classes:
            self._mode = "a"
            self._depth = 1
            self._href = attr.get("href", "")
            self._buf = []
        elif "result-snippet" in classes:
            self._mode = "s"
            self._depth = 1
            self._buf = []

    def handle_endtag(self, tag):
        if not self._mode or tag in _VOID:
            return
        self._depth -= 1
        if self._depth > 0:
            return
        text = " ".join("".join(self._buf).split())
        if self._mode == "a":
            url = self._unwrap(self._href)
            if url:
                self.results.append(
                    {
                        "title": (text or url)[: self._title_cap],
                        "url": url,
                        "snippet": "",
                    }
                )
        elif self._mode == "s" and self.results and not self.results[-1]["snippet"]:
            self.results[-1]["snippet"] = text[: self._snippet_cap]
        self._mode = ""
        self._buf = []

    def handle_data(self, data):
        if self._mode:
            self._buf.append(data)


_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _local(tag: str) -> str:
    return str(tag or "").rsplit("}", 1)[-1]


def _node_text(node) -> str:
    if node is None:
        return ""
    return unescape("".join(node.itertext()))


def _clip(text: str, cap: int) -> str:
    return " ".join((text or "").split())[:cap]


def _stamp(value: str) -> str:
    """English month, day, year, and UTC clock. Empty when the date is junk."""
    raw = (value or "").strip()
    if not raw:
        return ""
    parsed = None
    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError, IndexError, OverflowError):
        parsed = None
    if parsed is None:
        try:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return ""
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc)
    month = _MONTHS[parsed.month - 1]
    return (
        f"{month} {parsed.day}, {parsed.year} {parsed.hour:02d}:{parsed.minute:02d} UTC"
    )


def _day(value: str) -> str:
    """Mon D, for a news attribution. Empty when the date does not parse."""
    stamp = _stamp(value)
    if not stamp:
        return ""
    month, day = stamp.split(",", 1)[0].split()
    return f"{month} {int(day)}"


def _with_date(when: str, text: str, cap: int) -> str:
    body = _clip(plain_text(unescape(text or ""), cap), cap)
    stamp = _stamp(when)
    if not stamp:
        return body[:cap]
    if not body:
        return stamp[:cap]
    return f"{stamp}. {body}"[:cap]


def _keep(title: str, url: str, snippet: str, unwrap, title_cap: int, snippet_cap: int):
    href = unwrap(url)
    if not href:
        return None
    name = _clip(title, title_cap) or href[:title_cap]
    return {"title": name, "url": href, "snippet": _clip(snippet, snippet_cap)}


def parse_ddg_page(
    page: str,
    limit: int,
    unwrap,
    title_cap: int,
    snippet_cap: int,
) -> list[dict]:
    """Lite markup first. The older html result classes are the fallback."""
    parser = _LiteParser(unwrap, title_cap, snippet_cap)
    parser.feed(page or "")
    if parser.results:
        return parser.results[:limit]
    return parse_result_page(page or "", limit, unwrap, title_cap, snippet_cap)


def _rss_document(page: str) -> str:
    """Whole items only. A capped read often ends in the middle of the feed."""
    text = page or ""
    items = []
    start = 0
    while len(items) < 20:
        open_at = text.find("<item", start)
        if open_at < 0:
            break
        close_at = text.find("</item>", open_at)
        if close_at < 0:
            break
        items.append(text[open_at : close_at + len("</item>")])
        start = close_at + len("</item>")
    if items:
        return "<rss>" + "".join(items) + "</rss>"
    return text


def parse_news_rss(
    page: str,
    limit: int,
    unwrap,
    title_cap: int,
    snippet_cap: int,
) -> list[dict]:
    try:
        root = ET.fromstring(_rss_document(page))
    except ET.ParseError:
        return []
    rows = []
    for node in root.iter():
        if _local(node.tag) != "item":
            continue
        fields = {_local(child.tag): child for child in list(node)}
        title = _node_text(fields.get("title"))
        link = _node_text(fields.get("link"))
        source_node = fields.get("source")
        source_name = _clip(_node_text(source_node), 80)
        source_url = ""
        if source_node is not None:
            source_url = str(source_node.attrib.get("url") or "")
        href = unwrap(source_url) or link
        snippet = _clip(
            plain_text(unescape(_node_text(fields.get("description"))), snippet_cap),
            snippet_cap,
        )
        row = _keep(title, href, snippet, unwrap, title_cap, snippet_cap)
        if row:
            if source_name:
                row["source"] = source_name
                suffix = " - " + source_name
                if row["title"].lower().endswith(suffix.lower()):
                    trimmed = row["title"][: -len(suffix)].strip()
                    if trimmed:
                        row["title"] = trimmed
            day = _day(_node_text(fields.get("pubDate")))
            if day:
                row["date"] = day
            rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def parse_wiki_search(
    page: str,
    limit: int,
    unwrap,
    title_cap: int,
    snippet_cap: int,
) -> list[dict]:
    try:
        data = json.loads(page or "{}")
    except json.JSONDecodeError:
        return []
    pages = data.get("pages") if isinstance(data, dict) else None
    if not isinstance(pages, list):
        return []
    rows = []
    for item in pages:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        key = str(item.get("key") or title).strip().replace(" ", "_")
        if not key:
            continue
        excerpt = plain_text(
            unescape(str(item.get("excerpt") or item.get("description") or "")),
            snippet_cap,
        )
        url = "https://en.wikipedia.org/wiki/" + quote(key, safe="()_-:'.")
        row = _keep(title, url, excerpt, unwrap, title_cap, snippet_cap)
        if row:
            rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def parse_hn_search(
    page: str,
    limit: int,
    unwrap,
    title_cap: int,
    snippet_cap: int,
) -> list[dict]:
    try:
        data = json.loads(page or "{}")
    except json.JSONDecodeError:
        return []
    hits = data.get("hits") if isinstance(data, dict) else None
    if not isinstance(hits, list):
        return []
    rows = []
    for item in hits:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or item.get("story_title") or "")
        url = str(item.get("url") or "")
        if not url:
            ident = str(item.get("objectID") or "").strip()
            if ident:
                url = "https://news.ycombinator.com/item?id=" + quote(ident, safe="")
        snippet = _with_date(
            str(item.get("created_at") or ""),
            str(item.get("story_text") or ""),
            snippet_cap,
        )
        row = _keep(title, url, snippet, unwrap, title_cap, snippet_cap)
        if row:
            rows.append(row)
        if len(rows) >= limit:
            break
    return rows
