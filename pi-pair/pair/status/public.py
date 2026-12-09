"""The only status document a public visitor can receive."""

from __future__ import annotations

import datetime
import json
import os
import re
from pathlib import Path

from pair.core.config import data_root
from pair.status.rest import latest_rest, parse_time, stamp
from pair.status.schedule import SCHEDULE_FROM, SCHEDULE_TO, TZ, scheduled_window

_NAME = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
TOP_KEYS = frozenset({"updated_at", "schedule", "rest", "boards"})
SCHEDULE_KEYS = frozenset({"tz", "from", "to"})
REST_KEYS = frozenset({"start", "end", "source"})
BOARD_KEYS = frozenset(
    {"name", "up", "services_ok", "temp_c", "disk_pct", "updated_at"}
)


def status_dir() -> Path:
    raw = os.environ.get("PI_PAIR_STATUS_DIR", "").strip()
    if raw:
        return Path(raw)
    return data_root() / "status"


def empty_public(now: datetime.datetime) -> dict:
    start, end = scheduled_window(now)
    return {
        "updated_at": None,
        "schedule": _schedule(),
        "rest": {"start": stamp(start), "end": stamp(end), "source": "schedule"},
        "boards": [],
    }


def public_view(raw: dict, now: datetime.datetime) -> dict:
    """Copy only the public fields. Every other key is dropped."""
    if not isinstance(raw, dict):
        return empty_public(now)
    updated = _iso(raw.get("updated_at"))
    boards = []
    for item in raw.get("boards") or []:
        board = _board(item)
        if board is not None:
            boards.append(board)
    rest = _rest(raw.get("rest"), now)
    shown = {
        "updated_at": updated,
        "schedule": _schedule(),
        "rest": rest,
        "boards": boards,
    }
    return shown


def build_public(records: list[dict], now: datetime.datetime) -> dict:
    rest = latest_rest(records, now)
    last = records[-1] if records else None
    boards: list[dict] = []
    updated = None
    if isinstance(last, dict):
        updated = _iso(last.get("t"))
        for item in last.get("boards") or []:
            if isinstance(item, dict):
                row = dict(item)
                row.setdefault("updated_at", updated)
                board = _board(row)
                if board is not None:
                    boards.append(board)
    return public_view(
        {"updated_at": updated, "rest": rest, "boards": boards},
        now,
    )


def status_response_bytes(
    now: datetime.datetime | None = None, path: Path | None = None
) -> bytes:
    """Read the collector snapshot. This does not probe the boards."""
    moment = datetime.datetime.now(TZ) if now is None else now
    file = status_dir() / "public.json" if path is None else path
    payload: dict | None = None
    if file.is_file():
        try:
            loaded = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = None
        if isinstance(loaded, dict):
            payload = loaded
    if payload is None:
        payload = empty_public(moment)
    shown = public_view(payload, moment)
    return json.dumps(shown, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _schedule() -> dict:
    return {"tz": "America/Los_Angeles", "from": SCHEDULE_FROM, "to": SCHEDULE_TO}


def _rest(raw: object, now: datetime.datetime) -> dict:
    if isinstance(raw, dict) and raw.get("source") in {"recorded", "schedule"}:
        start = _iso(raw.get("start"))
        end = _iso(raw.get("end"))
        if start is not None:
            return {"start": start, "end": end, "source": raw["source"]}
    start, end = scheduled_window(now)
    return {"start": stamp(start), "end": stamp(end), "source": "schedule"}


def _board(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    name = raw.get("name")
    if not isinstance(name, str) or _NAME.fullmatch(name) is None:
        return None
    updated = _iso(raw.get("updated_at"))
    return {
        "name": name,
        "up": _flag(raw.get("up")),
        "services_ok": _flag(raw.get("services_ok")),
        "temp_c": _metric(raw.get("temp_c")),
        "disk_pct": _metric(raw.get("disk_pct")),
        "updated_at": updated,
    }


def _flag(value: object) -> bool | None:
    if isinstance(value, bool):
        return value
    return None


def _metric(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return round(number, 1)


def _iso(value: object) -> str | None:
    parsed = parse_time(value)
    if parsed is None:
        return None
    return stamp(parsed)
