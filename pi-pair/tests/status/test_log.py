"""The status log cannot grow without bound."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from pair.status.log import append_record


class BoundedLog(unittest.TestCase):
    def test_oldest_lines_drop_when_the_cap_is_hit(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "samples.jsonl"
            for index in range(40):
                append_record(
                    path,
                    {"t": f"2026-01-15T12:{index:02d}:00-08:00", "n": index},
                    max_bytes=900,
                )
            text = path.read_text(encoding="utf-8")
            self.assertLessEqual(len(text.encode("utf-8")), 900)
            lines = [json.loads(line) for line in text.splitlines()]
            self.assertGreaterEqual(len(lines), 2)
            self.assertEqual(lines[-1]["n"], 39)
            self.assertNotIn(0, [line["n"] for line in lines])
            self.assertLess(lines[0]["n"], lines[-1]["n"])

    def test_a_single_oversized_line_is_not_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "samples.jsonl"
            append_record(path, {"blob": "x" * 500}, max_bytes=80)
            self.assertEqual(path.read_text(encoding="utf-8"), "")
