"""Overnight rest boundaries from gaps in the collector log."""

from __future__ import annotations

import datetime

from pair.status.schedule import (
    TZ,
    in_scheduled_rest,
    intersects_night,
    scheduled_window,
)

# One missed 5-minute sample is not a rest. The overnight quiet is many hours.
MIN_GAP = datetime.timedelta(minutes=20)
MIN_OVERNIGHT = datetime.timedelta(hours=6)


def parse_time(value: object) -> datetime.datetime | None:
    if not isinstance(value, str) or len(value) > 40:
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(TZ)


def stamp(moment: datetime.datetime) -> str:
    return moment.astimezone(TZ).isoformat(timespec="seconds")


def latest_rest(records: list[dict], now: datetime.datetime) -> dict:
    """Most recent overnight quiet period.

    Start is the last sample before the boards go quiet. End is the first
    sample after they wake. With no overnight gap yet, the scheduled
    8:00 PM–7:00 AM window is the fallback.
    """
    times: list[datetime.datetime] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        moment = parse_time(record.get("t"))
        if moment is not None:
            times.append(moment)
    times.sort()
    completed: list[tuple[datetime.datetime, datetime.datetime]] = []
    for prev, nxt in zip(times, times[1:]):
        if nxt - prev < MIN_OVERNIGHT:
            continue
        if intersects_night(prev, nxt):
            completed.append((prev, nxt))
    if times and in_scheduled_rest(now):
        last = times[-1]
        if now > last and now - last >= MIN_GAP and intersects_night(last, now):
            if not completed or last >= completed[-1][0]:
                return {"start": stamp(last), "end": None, "source": "recorded"}
    if completed:
        start, end = completed[-1]
        return {"start": stamp(start), "end": stamp(end), "source": "recorded"}
    start, end = scheduled_window(now)
    return {"start": stamp(start), "end": stamp(end), "source": "schedule"}
