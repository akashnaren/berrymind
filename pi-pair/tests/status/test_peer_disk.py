"""Peers report their own root disk; the collector merges it and keeps null on failure."""

from __future__ import annotations

import datetime
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from pair import server
from pair.status.collect import collect_once
from pair.status.sample import disk_url

PT = ZoneInfo("America/Los_Angeles")
NOW = datetime.datetime(2026, 1, 15, 15, 0, tzinfo=PT)
PEERS = [
    {"name": "pi2", "host": "10.0.0.180", "port": 18080, "kind": "health"},
    {"name": "pi3", "host": "10.0.0.228", "port": 18080, "kind": "health"},
    {"name": "pi4", "host": "10.0.0.166", "port": 11434, "kind": "ollama"},
]


def _collect(fetch) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        collect_once(
            peers=PEERS,
            fetch=fetch,
            now=NOW,
            directory=Path(tmp),
            is_local=lambda peer: peer["name"] == "pi4",
            metrics={"temp_c": 50, "disk_pct": 61.2},
        )
        shown = json.loads((Path(tmp) / "public.json").read_text(encoding="utf-8"))
    return {board["name"]: board for board in shown["boards"]}


class PeerDisk(unittest.TestCase):
    def test_url_is_beside_health_and_only_for_health_peers(self):
        self.assertEqual(disk_url(PEERS[0]), "http://10.0.0.180:18080/disk.json")
        self.assertIsNone(disk_url(PEERS[2]))

    def test_every_peer_disk_is_merged(self):
        def fetch(url: str):
            if url.endswith("/disk.json"):
                return True, {"disk_pct": 42.0 if "10.0.0.180" in url else 17.55}
            return True, {"ok": True, "temp_c": 40}

        boards = _collect(fetch)
        self.assertEqual(boards["pi2"]["disk_pct"], 42.0)
        self.assertEqual(boards["pi3"]["disk_pct"], 17.6)
        self.assertEqual(boards["pi4"]["disk_pct"], 61.2)
        self.assertEqual(boards["pi2"]["temp_c"], 40.0)

    def test_failures_keep_null(self):
        def fetch(url: str):
            if url.endswith("/disk.json"):
                if "10.0.0.180" in url:
                    raise TimeoutError("slow")
                return True, {"disk_pct": "full"}
            return True, {"ok": True}

        boards = _collect(fetch)
        self.assertTrue(boards["pi2"]["up"])
        self.assertIsNone(boards["pi2"]["disk_pct"])
        self.assertIsNone(boards["pi3"]["disk_pct"])

    def test_unreachable_disk_endpoint_keeps_null(self):
        def fetch(url: str):
            if url.endswith("/disk.json"):
                return False, None
            return True, {"ok": True}

        self.assertIsNone(_collect(fetch)["pi3"]["disk_pct"])

    def test_down_peer_is_not_asked_for_disk(self):
        asked = []

        def fetch(url: str):
            asked.append(url)
            return False, None

        boards = _collect(fetch)
        self.assertFalse(boards["pi2"]["up"])
        self.assertFalse([url for url in asked if url.endswith("/disk.json")])


class DiskRoute(unittest.TestCase):
    def _get(self, usage):
        httpd = server.make_server("127.0.0.1", 0)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{httpd.server_address[1]}/disk.json"
            with patch("pair.status.collect.shutil.disk_usage", return_value=usage):
                with urllib.request.urlopen(url, timeout=5) as response:
                    return json.loads(response.read())
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_reports_used_over_total_like_root_disk_pct(self):
        usage = type("U", (), {"total": 200, "used": 50, "free": 150})()
        self.assertEqual(self._get(usage), {"disk_pct": 25.0})

    def test_unreadable_disk_is_null(self):
        usage = type("U", (), {"total": 0, "used": 0, "free": 0})()
        self.assertEqual(self._get(usage), {"disk_pct": None})


if __name__ == "__main__":
    unittest.main()
