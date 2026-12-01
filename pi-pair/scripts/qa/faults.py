"""Fault injection for the hardening eval. Not imported by the product.

`python3 scripts/qa/faults.py` starts the normal server with every outbound
HTTP(S) request routed through a fault table read from `PI_FAULTS` (a JSON
file the eval rewrites before each prompt). Loopback traffic (the model) is
never touched. Nothing here depends on the repo's own module names, so the
same wrapper runs the old tree and the new one.

Fault table keys (all optional):
  down    host substrings whose requests fail at once; "*" is every host
  slow    {host substring: seconds}; past the request's own timeout it times out
  empty   host substrings that answer 200 with an empty page
  inject  {"results": [{"title", "url", "snippet"}]} served as the DuckDuckGo
          result page, with the instant-answer API empty
"""

from __future__ import annotations

import http.client
import io
import json
import os
import socket
import sys
import time

_LOCAL = ("127.", "localhost", "::1", "0.0.0.0")
_SEARCH = ("duckduckgo.com",)


def _table() -> dict:
    path = os.environ.get("PI_FAULTS", "")
    try:
        with open(path, encoding="utf-8") as handle:
            return json.load(handle) or {}
    except (OSError, ValueError):
        return {}


def _hits(host: str, names) -> bool:
    return any(name == "*" or name in host for name in names or ())


def _page(table: dict, host: str, path: str) -> bytes | None:
    """A fabricated body for this request, or None to let it through."""
    inject = table.get("inject")
    if inject and _hits(host, _SEARCH):
        if "api.duckduckgo.com" in host:
            return b"{}"
        rows = "".join(
            f'<a class="result-link" href="{r["url"]}">{r["title"]}</a>'
            f'<td class="result-snippet">{r["snippet"]}</td>'
            for r in inject.get("results", ())
        )
        return rows.encode()
    if inject and host.startswith("example.") and path.startswith("/p"):
        rows = inject.get("results", ())
        index = int(path[2:].split("?")[0] or 0)
        row = rows[index] if index < len(rows) else {"title": "", "snippet": ""}
        return (
            f"<html><head><title>{row['title']}</title></head>"
            f"<body><article><p>{row['snippet']}</p></article></body></html>"
        ).encode()
    if _hits(host, table.get("empty")):
        return b"{}" if "api." in host else b"<html><body></body></html>"
    return None


class _Sock:
    def __init__(self, data: bytes) -> None:
        self.data = data

    def makefile(self, *_args, **_kwargs):
        return io.BytesIO(self.data)


def _log(host: str, url: str) -> None:
    path = os.environ.get("PI_FAULT_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{host}{url}\n")


def install() -> None:
    putrequest = http.client.HTTPConnection.putrequest
    getresponse = http.client.HTTPConnection.getresponse

    def faulty_putrequest(self, method, url, *args, **kwargs):
        host = str(self.host or "").lower()
        if host.startswith(_LOCAL):
            return putrequest(self, method, url, *args, **kwargs)
        _log(host, str(url))
        table = _table()
        if _hits(host, table.get("down")):
            raise OSError(f"injected: {host} is down")
        for name, seconds in (table.get("slow") or {}).items():
            if name == "*" or name in host:
                limit = self.timeout if isinstance(self.timeout, (int, float)) else None
                wait = min(seconds, limit) if limit else seconds
                time.sleep(wait)
                if limit and seconds > limit:
                    raise socket.timeout("injected: timed out")
        self._fake = _page(table, host, str(url))
        return putrequest(self, method, url, *args, **kwargs)

    def faulty_getresponse(self):
        fake = getattr(self, "_fake", None)
        if fake is None:
            return getresponse(self)
        self._fake = None
        head = (
            "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
            f"Content-Length: {len(fake)}\r\nConnection: close\r\n\r\n"
        ).encode()
        response = http.client.HTTPResponse(_Sock(head + fake))
        response.begin()
        return response

    http.client.HTTPConnection.putrequest = faulty_putrequest
    http.client.HTTPConnection.getresponse = faulty_getresponse


def main() -> None:
    root = os.environ.get("PI_PAIR_TREE") or os.getcwd()
    sys.path.insert(0, root)
    install()
    from pair.server import main as serve

    serve()


if __name__ == "__main__":
    main()
