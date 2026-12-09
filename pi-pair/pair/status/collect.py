"""Write one daytime sample and the public snapshot. Does not serve HTTP."""

from __future__ import annotations

import datetime
import json
import os
import shutil
import socket
import urllib.request
from pathlib import Path

from pair.core.config import load_peers
from pair.mesh.health import board_thermal
from pair.status.log import append_record, read_records
from pair.status.public import build_public, status_dir
from pair.status.rest import stamp
from pair.status.sample import apply_local, apply_peer_disk, peer_is_local, sample_peer
from pair.status.schedule import TZ, in_daytime

_READ_CAP = 65536
_PROBE_S = 2.5
_DISK_PROBE_S = 1.5


def local_hosts() -> set[str]:
    hosts = {"127.0.0.1", "::1", "localhost"}
    try:
        hostname = socket.gethostname()
    except OSError:
        return hosts
    if hostname:
        hosts.add(hostname)
    try:
        for info in socket.getaddrinfo(hostname, None):
            address = info[4][0]
            if address:
                hosts.add(address)
    except OSError:
        return hosts
    return hosts


def root_disk_pct() -> float | None:
    try:
        usage = shutil.disk_usage("/")
    except OSError:
        return None
    if usage.total <= 0:
        return None
    return round(usage.used * 100 / usage.total, 1)


def local_temp_c() -> float | None:
    temp = board_thermal().get("temp_c")
    if isinstance(temp, bool) or not isinstance(temp, (int, float)):
        return None
    return round(float(temp), 1)


def http_fetch(url: str, timeout: float = _PROBE_S):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            raw = response.read(_READ_CAP)
    except Exception:
        return False, None
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return True, None
    if not isinstance(body, dict):
        return True, None
    return True, body


def disk_fetch(url: str):
    return http_fetch(url, timeout=_DISK_PROBE_S)


def collect_once(
    *,
    peers: list[dict],
    fetch,
    now,
    directory: Path,
    is_local,
    metrics: dict,
    disk_fetch=None,
) -> bool:
    """Sample every peer once. Returns False outside 7:00 AM–8:00 PM Pacific."""
    if not in_daytime(now):
        return False
    stamped = stamp(now)
    boards = []
    for peer in peers:
        board = sample_peer(peer, fetch)
        if is_local(peer):
            apply_local(board, metrics)
        else:
            apply_peer_disk(board, peer, disk_fetch or fetch)
        board["updated_at"] = stamped
        boards.append(board)
    record = {"t": stamped, "boards": boards}
    log_path = directory / "samples.jsonl"
    append_record(log_path, record)
    snapshot = build_public(read_records(log_path), now)
    _write_json(directory / "public.json", snapshot)
    return True


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, sort_keys=True, separators=(",", ":")),
        encoding="utf-8",
    )
    os.replace(temporary, path)


def main() -> int:
    now = datetime.datetime.now(TZ)
    if not in_daytime(now):
        return 0
    name = os.environ.get("PI_PAIR_NAME", "").strip()
    hosts = local_hosts()
    metrics = {"temp_c": local_temp_c(), "disk_pct": root_disk_pct()}
    collect_once(
        peers=load_peers(),
        fetch=http_fetch,
        now=now,
        directory=status_dir(),
        is_local=lambda peer: peer_is_local(peer, name=name, hosts=hosts),
        metrics=metrics,
        disk_fetch=disk_fetch,
    )
    return 0
