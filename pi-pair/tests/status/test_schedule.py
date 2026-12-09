"""8:00 PM-7:00 AM Pacific, including daylight-saving days."""

from __future__ import annotations

import datetime
import unittest
from zoneinfo import ZoneInfo

from pair.status.schedule import in_daytime, in_scheduled_rest, scheduled_window

PT = ZoneInfo("America/Los_Angeles")


def _at(
    year: int, month: int, day: int, hour: int, minute: int = 0
) -> datetime.datetime:
    return datetime.datetime(year, month, day, hour, minute, tzinfo=PT)


class Schedule(unittest.TestCase):
    def test_daytime_is_seven_to_eight(self):
        self.assertTrue(in_daytime(_at(2026, 1, 15, 7, 0)))
        self.assertTrue(in_daytime(_at(2026, 1, 15, 19, 59)))
        self.assertFalse(in_daytime(_at(2026, 1, 15, 6, 59)))
        self.assertFalse(in_daytime(_at(2026, 1, 15, 20, 0)))
        self.assertFalse(in_daytime(_at(2026, 1, 16, 0, 30)))
        self.assertTrue(in_scheduled_rest(_at(2026, 1, 15, 20, 0)))
        self.assertTrue(in_scheduled_rest(_at(2026, 7, 15, 23, 0)))
        self.assertFalse(in_scheduled_rest(_at(2026, 7, 15, 12, 0)))

    def test_window_uses_pacific_wall_time_across_dst(self):
        winter = _at(2026, 1, 15, 22, 0)
        summer = _at(2026, 7, 15, 22, 0)
        winter_start, winter_end = scheduled_window(winter)
        summer_start, summer_end = scheduled_window(summer)
        self.assertEqual(winter_start.hour, 20)
        self.assertEqual(winter_end.hour, 7)
        self.assertEqual(summer_start.hour, 20)
        self.assertEqual(summer_end.hour, 7)
        self.assertEqual(winter_start.utcoffset(), datetime.timedelta(hours=-8))
        self.assertEqual(summer_start.utcoffset(), datetime.timedelta(hours=-7))
        self.assertNotEqual(winter_start.utcoffset(), summer_start.utcoffset())

        spring = _at(2026, 3, 8, 3, 30)
        start, end = scheduled_window(spring)
        self.assertTrue(in_scheduled_rest(spring))
        self.assertEqual(start.astimezone(PT).day, 7)
        self.assertEqual(start.astimezone(PT).hour, 20)
        self.assertEqual(end.astimezone(PT).day, 8)
        self.assertEqual(end.astimezone(PT).hour, 7)

        noon = _at(2026, 1, 15, 12, 0)
        previous, ended = scheduled_window(noon)
        self.assertEqual(previous.day, 14)
        self.assertEqual(previous.hour, 20)
        self.assertEqual(ended.day, 15)
        self.assertEqual(ended.hour, 7)

    def test_naive_times_are_rejected(self):
        with self.assertRaises(ValueError):
            in_daytime(datetime.datetime(2026, 1, 15, 12, 0))
