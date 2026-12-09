"""Rest boundaries come from overnight gaps, then the 8 PM schedule."""

from __future__ import annotations

import datetime
import unittest
from zoneinfo import ZoneInfo

from pair.status.rest import latest_rest

PT = ZoneInfo("America/Los_Angeles")


def _at(
    year: int, month: int, day: int, hour: int, minute: int = 0
) -> datetime.datetime:
    return datetime.datetime(year, month, day, hour, minute, tzinfo=PT)


def _samples(start: datetime.datetime, end: datetime.datetime) -> list[dict]:
    records = []
    moment = start
    while moment <= end:
        records.append({"t": moment.isoformat()})
        moment += datetime.timedelta(minutes=5)
    return records


class RestGaps(unittest.TestCase):
    def test_empty_log_uses_the_schedule(self):
        now = _at(2026, 1, 15, 12, 0)
        rest = latest_rest([], now)
        self.assertEqual(rest["source"], "schedule")
        self.assertEqual(rest["start"], _at(2026, 1, 14, 20).isoformat())
        self.assertEqual(rest["end"], _at(2026, 1, 15, 7).isoformat())

    def test_overnight_gap_is_the_recorded_rest(self):
        evening = _samples(_at(2026, 1, 15, 7), _at(2026, 1, 15, 19, 55))
        morning = _samples(_at(2026, 1, 16, 7), _at(2026, 1, 16, 12))
        rest = latest_rest(evening + morning, _at(2026, 1, 16, 12))
        self.assertEqual(rest["source"], "recorded")
        self.assertEqual(rest["start"], _at(2026, 1, 15, 19, 55).isoformat())
        self.assertEqual(rest["end"], _at(2026, 1, 16, 7).isoformat())

    def test_most_recent_night_wins(self):
        first = _samples(_at(2026, 1, 15, 7), _at(2026, 1, 15, 19, 55))
        second = _samples(_at(2026, 1, 16, 7), _at(2026, 1, 16, 19, 50))
        third = _samples(_at(2026, 1, 17, 7, 2), _at(2026, 1, 17, 11))
        rest = latest_rest(first + second + third, _at(2026, 1, 17, 11))
        self.assertEqual(rest["start"], _at(2026, 1, 16, 19, 50).isoformat())
        self.assertEqual(rest["end"], _at(2026, 1, 17, 7, 2).isoformat())

    def test_daytime_hole_is_not_a_rest(self):
        records = _samples(_at(2026, 1, 15, 7), _at(2026, 1, 15, 10))
        records += _samples(_at(2026, 1, 15, 14), _at(2026, 1, 15, 18))
        rest = latest_rest(records, _at(2026, 1, 15, 18))
        self.assertEqual(rest["source"], "schedule")

    def test_open_night_has_a_start_and_no_end(self):
        records = _samples(_at(2026, 7, 15, 7), _at(2026, 7, 15, 19, 55))
        rest = latest_rest(records, _at(2026, 7, 15, 22, 0))
        self.assertEqual(rest["source"], "recorded")
        self.assertEqual(rest["start"], _at(2026, 7, 15, 19, 55).isoformat())
        self.assertIsNone(rest["end"])

    def test_summer_gap_keeps_pacific_clock_hours(self):
        evening = _samples(_at(2026, 7, 15, 18), _at(2026, 7, 15, 19, 55))
        morning = [{"t": _at(2026, 7, 16, 7).isoformat()}]
        rest = latest_rest(evening + morning, _at(2026, 7, 16, 9))
        self.assertTrue(rest["start"].endswith("-07:00"))
        self.assertTrue(rest["end"].endswith("-07:00"))
        self.assertIn("T19:55:00", rest["start"])
        self.assertIn("T07:00:00", rest["end"])
