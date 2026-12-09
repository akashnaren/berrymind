"""One sample per peer, using the address already stored for that peer."""

from __future__ import annotations


def probe_url(peer: dict) -> str:
    host = str(peer.get("host") or "").strip()
    port = int(peer["port"])
    kind = str(peer.get("kind") or "ollama")
    if kind == "health":
        path = "/health"
    elif kind == "llamacpp":
        path = "/v1/models"
    elif kind == "ollama":
        path = "/api/tags"
    else:
        raise ValueError(f"unknown peer kind {kind}")
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    return f"http://{host}:{port}{path}"


def disk_url(peer: dict) -> str | None:
    """Board-local root disk endpoint, served next to /health by health peers."""
    if str(peer.get("kind") or "ollama") != "health":
        return None
    return probe_url(peer).removesuffix("/health") + "/disk.json"


def apply_peer_disk(board: dict, peer: dict, fetch) -> dict:
    """Fill disk_pct from the peer's own report. Any failure leaves it as it was."""
    if not board.get("up"):
        return board
    try:
        url = disk_url(peer)
        if url is None:
            return board
        ok, body = fetch(url)
    except Exception:
        return board
    if ok and isinstance(body, dict):
        disk = metric(body.get("disk_pct"))
        if disk is not None:
            board["disk_pct"] = disk
    return board


def peer_is_local(peer: dict, *, name: str, hosts: set[str]) -> bool:
    peer_name = str(peer.get("name") or "")
    if name and peer_name == name:
        return True
    return str(peer.get("host") or "") in hosts


def sample_peer(peer: dict, fetch) -> dict:
    """Reachability and whatever /health already reports. Addresses are not kept."""
    ok = False
    body = None
    try:
        ok, body = fetch(probe_url(peer))
    except Exception:
        ok, body = False, None
    board = {
        "name": str(peer.get("name") or ""),
        "up": bool(ok),
        "services_ok": False,
        "temp_c": None,
        "disk_pct": None,
    }
    if not ok:
        return board
    if isinstance(body, dict):
        board["services_ok"] = services_healthy(body)
        board["temp_c"] = metric(body.get("temp_c"))
        board["disk_pct"] = metric(body.get("disk_pct"))
    else:
        board["services_ok"] = True
    return board


def apply_local(board: dict, metrics: dict) -> dict:
    temp = metric(metrics.get("temp_c"))
    disk = metric(metrics.get("disk_pct"))
    if temp is not None:
        board["temp_c"] = temp
    if disk is not None:
        board["disk_pct"] = disk
    return board


def services_healthy(body: dict) -> bool:
    services = body.get("services")
    flags: list[bool] = []
    if isinstance(services, dict):
        for value in services.values():
            if isinstance(value, dict) and "ok" in value:
                flags.append(bool(value.get("ok")))
            elif isinstance(value, bool):
                flags.append(value)
    if flags:
        return all(flags)
    if "ok" in body:
        return bool(body.get("ok"))
    return True


def metric(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return round(number, 1)
