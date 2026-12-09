"""Append-only status log with a hard size cap."""

from __future__ import annotations

import json
import os
from pathlib import Path

MAX_BYTES = 256 * 1024


def append_record(path: Path, record: dict, *, max_bytes: int = MAX_BYTES) -> None:
    """Add one JSON line and drop the oldest lines until the file fits."""
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, sort_keys=True, separators=(",", ":"))
    prior = path.read_text(encoding="utf-8") if path.is_file() else ""
    lines = [item for item in prior.splitlines() if item.strip()]
    lines.append(line)
    while lines and _size(lines) > max_bytes:
        lines.pop(0)
    if lines and _size(lines) > max_bytes:
        lines = []
    _replace(path, ("\n".join(lines) + "\n") if lines else "")


def read_records(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            records.append(item)
    return records


def _size(lines: list[str]) -> int:
    if not lines:
        return 0
    return len(("\n".join(lines) + "\n").encode("utf-8"))


def _replace(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)
