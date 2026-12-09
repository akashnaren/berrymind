"""Public status keeps only board facts and the rest window."""

from __future__ import annotations

import datetime
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from pair.status.public import (
    BOARD_KEYS,
    REST_KEYS,
    SCHEDULE_KEYS,
    TOP_KEYS,
    build_public,
    public_view,
    status_response_bytes,
)
from pair.status.sample import sample_peer

PT = ZoneInfo("America/Los_Angeles")
NOW = datetime.datetime(2026, 1, 15, 12, 0, tzinfo=PT)

_FORBIDDEN = (
    "10.0.0.180",
    "10.0.0.228",
    "100.101.102.103",
    "rpi-pi4",
    "rpi-pi2",
    "18080",
    "11434",
    "/var/lib/berrymind",
    "/mnt/data",
    "6d2a984",
    "tailscale-key",
    "kernel: oops",
    "qwen3",
    "latency_ms",
    "throttled",
    "peers.json",
)


def _walk_keys(value, seen: set[str]) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            seen.add(key)
            _walk_keys(item, seen)
    elif isinstance(value, list):
        for item in value:
            _walk_keys(item, seen)


class PublicFilter(unittest.TestCase):
    def test_extra_fields_do_not_leak(self):
        raw = {
            "updated_at": "2026-01-15T11:55:00-08:00",
            "host": "10.0.0.180",
            "port": 18080,
            "path": "/var/lib/berrymind",
            "version": "6d2a984",
            "secret": "tailscale-key",
            "log": "kernel: oops",
            "peers": [{"host": "10.0.0.228", "name": "pi3"}],
            "schedule": {
                "tz": "America/Los_Angeles",
                "from": "20:00",
                "to": "07:00",
                "note": "rpi-pi4",
            },
            "rest": {
                "start": "2026-01-14T19:55:00-08:00",
                "end": "2026-01-15T07:00:00-08:00",
                "source": "recorded",
                "hostname": "rpi-pi2",
            },
            "boards": [
                {
                    "name": "pi2",
                    "up": True,
                    "services_ok": True,
                    "temp_c": 48.2,
                    "disk_pct": 41,
                    "updated_at": "2026-01-15T11:55:00-08:00",
                    "host": "rpi-pi2",
                    "ip": "100.101.102.103",
                    "port": 11434,
                    "path": "/mnt/data",
                    "models": ["qwen3:0.6b"],
                    "latency_ms": 12,
                },
                {"name": "10.0.0.180", "up": True, "host": "10.0.0.180"},
                {"name": "not a name", "up": True, "secret": "tailscale-key"},
            ],
        }
        shown = public_view(raw, NOW)
        text = json.dumps(shown)
        for forbidden in _FORBIDDEN:
            self.assertNotIn(forbidden, text, forbidden)
        keys: set[str] = set()
        _walk_keys(shown, keys)
        allowed = TOP_KEYS | SCHEDULE_KEYS | REST_KEYS | BOARD_KEYS
        self.assertTrue(keys <= allowed, keys - allowed)
        self.assertEqual(set(shown), set(TOP_KEYS))
        self.assertEqual(set(shown["schedule"]), set(SCHEDULE_KEYS))
        self.assertEqual(set(shown["rest"]), set(REST_KEYS))
        self.assertEqual(len(shown["boards"]), 1)
        self.assertEqual(set(shown["boards"][0]), set(BOARD_KEYS))
        self.assertEqual(shown["boards"][0]["name"], "pi2")
        self.assertEqual(shown["boards"][0]["temp_c"], 48.2)
        self.assertEqual(shown["boards"][0]["disk_pct"], 41.0)
        self.assertNotIn("host", text)
        self.assertNotIn("port", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("version", text)
        self.assertNotIn("path", text)

    def test_sample_drops_health_internals_before_the_snapshot(self):
        peer = {
            "name": "pi3",
            "host": "10.0.0.228",
            "port": 18080,
            "kind": "health",
        }

        def fetch(url: str):
            self.assertIn("10.0.0.228", url)
            return True, {
                "ok": True,
                "temp_c": 51.25,
                "host": "rpi-pi3",
                "port": 18080,
                "models": ["qwen3:0.6b"],
                "services": {
                    "search": {"ok": True, "latency_ms": 18},
                    "brain": {"ok": False, "latency_ms": 4},
                    "peers_up": 2,
                },
            }

        board = sample_peer(peer, fetch)
        shown = build_public(
            [{"t": "2026-01-15T11:55:00-08:00", "boards": [board]}],
            NOW,
        )
        text = json.dumps(shown)
        self.assertNotIn("10.0.0.228", text)
        self.assertNotIn("18080", text)
        self.assertNotIn("qwen3", text)
        self.assertNotIn("latency_ms", text)
        self.assertNotIn("rpi-pi3", text)
        self.assertEqual(shown["boards"][0]["temp_c"], 51.2)
        self.assertFalse(shown["boards"][0]["services_ok"])
        self.assertTrue(shown["boards"][0]["up"])
        self.assertIsNone(shown["boards"][0]["disk_pct"])

    def test_missing_snapshot_is_the_schedule_and_does_not_probe(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "public.json"
            with (
                patch("urllib.request.urlopen") as opened,
                patch("pair.mesh.health.snapshot_peers") as probed,
            ):
                raw = json.loads(status_response_bytes(NOW, missing))
            self.assertFalse(opened.called)
            self.assertFalse(probed.called)
        self.assertEqual(raw["boards"], [])
        self.assertEqual(raw["rest"]["source"], "schedule")
        self.assertEqual(raw["schedule"]["from"], "20:00")
        self.assertEqual(raw["schedule"]["to"], "07:00")
        self.assertEqual(raw["schedule"]["tz"], "America/Los_Angeles")

    def test_response_refilters_a_poisoned_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "public.json"
            path.write_text(
                json.dumps(
                    {
                        "updated_at": "2026-01-15T11:55:00-08:00",
                        "secret": "tailscale-key",
                        "boards": [
                            {
                                "name": "pi4",
                                "up": False,
                                "services_ok": False,
                                "temp_c": None,
                                "disk_pct": 12,
                                "host": "10.0.0.166",
                            }
                        ],
                        "rest": {
                            "start": "2026-01-14T19:55:00-08:00",
                            "end": "2026-01-15T07:01:00-08:00",
                            "source": "recorded",
                            "log": "kernel: oops",
                        },
                    }
                ),
                encoding="utf-8",
            )
            previous = os.environ.get("PI_PAIR_STATUS_DIR")
            os.environ["PI_PAIR_STATUS_DIR"] = tmp
            try:
                raw = json.loads(status_response_bytes(NOW))
            finally:
                if previous is None:
                    os.environ.pop("PI_PAIR_STATUS_DIR", None)
                else:
                    os.environ["PI_PAIR_STATUS_DIR"] = previous
        text = json.dumps(raw)
        self.assertNotIn("tailscale-key", text)
        self.assertNotIn("10.0.0.166", text)
        self.assertNotIn("kernel", text)
        self.assertEqual(raw["boards"][0]["name"], "pi4")
        self.assertEqual(raw["rest"]["source"], "recorded")
