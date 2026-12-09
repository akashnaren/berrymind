"""Scheduled overnight rest in America/Los_Angeles, including daylight saving."""

from __future__ import annotations

import datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Los_Angeles")
REST_START_HOUR = 20
REST_END_HOUR = 7
SCHEDULE_FROM = "20:00"
SCHEDULE_TO = "07:00"


def as_pacific(moment: datetime.datetime) -> datetime.datetime:
    if moment.tzinfo is None:
        raise ValueError("status times must be timezone-aware")
    return moment.astimezone(TZ)


def in_daytime(moment: datetime.datetime) -> bool:
    """True from 7:00 AM inclusive through 8:00 PM exclusive, Pacific."""
    local = as_pacific(moment)
    return REST_END_HOUR <= local.hour < REST_START_HOUR


def in_scheduled_rest(moment: datetime.datetime) -> bool:
    return not in_daytime(moment)


def _at(day: datetime.date, hour: int) -> datetime.datetime:
    return datetime.datetime(day.year, day.month, day.day, hour, 0, tzinfo=TZ)


def scheduled_window(
    moment: datetime.datetime,
) -> tuple[datetime.datetime, datetime.datetime]:
    """The 8:00 PM–7:00 AM window in progress, or the one that most recently ended."""
    local = as_pacific(moment)
    if local.hour < REST_END_HOUR:
        start = _at(local.date() - datetime.timedelta(days=1), REST_START_HOUR)
        end = _at(local.date(), REST_END_HOUR)
    elif local.hour >= REST_START_HOUR:
        start = _at(local.date(), REST_START_HOUR)
        end = _at(local.date() + datetime.timedelta(days=1), REST_END_HOUR)
    else:
        end = _at(local.date(), REST_END_HOUR)
        start = _at(local.date() - datetime.timedelta(days=1), REST_START_HOUR)
    return start, end


def intersects_night(start: datetime.datetime, end: datetime.datetime) -> bool:
    """True when the open interval overlaps an 8:00 PM–7:00 AM Pacific window."""
    if end <= start:
        return False
    local_start = as_pacific(start)
    local_end = as_pacific(end)
    day = local_start.date() - datetime.timedelta(days=1)
    last = local_end.date()
    while day <= last:
        night_start = _at(day, REST_START_HOUR)
        night_end = _at(day + datetime.timedelta(days=1), REST_END_HOUR)
        if start < night_end and end > night_start:
            return True
        day += datetime.timedelta(days=1)
        if (last - day).days > 14:
            return False
    return False
