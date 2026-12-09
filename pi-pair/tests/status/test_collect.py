"""Collector samples peers during the day and stays quiet at night."""

from __future__ import annotations

import datetime
import json
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from pair.status.collect import collect_once
from pair.status.log import read_records

PT = ZoneInfo("America/Los_Angeles")


class Collector(unittest.TestCase):
    def test_night_does_not_fetch_or_write(self):
        called = []

        def fetch(url: str):
            called.append(url)
            return True, {"ok": True}

        with tempfile.TemporaryDirectory() as tmp:
            wrote = collect_once(
                peers=[
                    {"name": "pi2", "host": "10.0.0.180", "port": 9, "kind": "health"}
                ],
                fetch=fetch,
                now=datetime.datetime(2026, 1, 15, 23, 0, tzinfo=PT),
                directory=Path(tmp),
                is_local=lambda peer: False,
                metrics={"temp_c": 40, "disk_pct": 10},
            )
            self.assertFalse(wrote)
            self.assertEqual(called, [])
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_local_disk_and_temp_attach_by_peer_name(self):
        def fetch(url: str):
            if url.endswith("/health"):
                return True, {
                    "ok": True,
                    "temp_c": 1,
                    "services": {"search": {"ok": True}},
                    "host": "10.0.0.180",
                }
            return True, {"models": [{"name": "qwen3:0.6b"}]}

        peers = [
            {"name": "pi2", "host": "10.0.0.180", "port": 18080, "kind": "health"},
            {"name": "pi4", "host": "10.0.0.166", "port": 11434, "kind": "ollama"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            wrote = collect_once(
                peers=peers,
                fetch=fetch,
                now=datetime.datetime(2026, 1, 15, 15, 0, tzinfo=PT),
                directory=directory,
                is_local=lambda peer: peer["name"] == "pi2",
                metrics={"temp_c": 47.5, "disk_pct": 33},
            )
            self.assertTrue(wrote)
            shown = json.loads((directory / "public.json").read_text(encoding="utf-8"))
            text = json.dumps(shown)
            self.assertNotIn("10.0.0.180", text)
            self.assertNotIn("10.0.0.166", text)
            self.assertNotIn("qwen3", text)
            by_name = {board["name"]: board for board in shown["boards"]}
            self.assertEqual(by_name["pi2"]["temp_c"], 47.5)
            self.assertEqual(by_name["pi2"]["disk_pct"], 33.0)
            self.assertTrue(by_name["pi2"]["services_ok"])
            self.assertTrue(by_name["pi4"]["up"])
            self.assertTrue(by_name["pi4"]["services_ok"])
            self.assertIsNone(by_name["pi4"]["temp_c"])
            self.assertIsNone(by_name["pi4"]["disk_pct"])
            saved = read_records(directory / "samples.jsonl")
            self.assertEqual(len(saved), 1)
            self.assertNotIn("host", json.dumps(saved))
