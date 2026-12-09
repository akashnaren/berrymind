"""The per-peer /disk.json read has its own short timeout."""

from __future__ import annotations

import datetime
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

from pair.status import collect
from pair.status.collect import collect_once

PT = ZoneInfo("America/Los_Angeles")
NOW = datetime.datetime(2026, 1, 15, 15, 0, tzinfo=PT)
PEER = {"name": "pi2", "host": "10.0.0.180", "port": 18080, "kind": "health"}


class DiskTimeout(unittest.TestCase):
    def test_disk_fetch_uses_short_timeout_and_health_keeps_default(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"disk_pct": 5}'
        with patch.object(
            collect.urllib.request, "urlopen", return_value=response
        ) as opened:
            collect.disk_fetch("http://10.0.0.180:18080/disk.json")
            collect.http_fetch("http://10.0.0.180:18080/health")
        disk_timeout = opened.call_args_list[0].kwargs["timeout"]
        health_timeout = opened.call_args_list[1].kwargs["timeout"]
        self.assertLessEqual(disk_timeout, 2)
        self.assertEqual(health_timeout, 2.5)

    def test_collect_once_reads_disk_through_disk_fetch(self):
        health_urls, disk_urls = [], []

        def fetch(url: str):
            health_urls.append(url)
            return True, {"ok": True}

        def disk(url: str):
            disk_urls.append(url)
            return True, {"disk_pct": 12}

        with tempfile.TemporaryDirectory() as tmp:
            collect_once(
                peers=[PEER],
                fetch=fetch,
                now=NOW,
                directory=Path(tmp),
                is_local=lambda peer: False,
                metrics={},
                disk_fetch=disk,
            )
        self.assertEqual(disk_urls, ["http://10.0.0.180:18080/disk.json"])
        self.assertEqual(health_urls, ["http://10.0.0.180:18080/health"])


if __name__ == "__main__":
    unittest.main()
