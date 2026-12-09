#!/usr/bin/env python3
"""Daytime status collector for the board that runs it. Does not start the chat server.

Install notes are in INSTALL.md next to this file. Nothing here is installed automatically.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run() -> int:
    from pair.status.collect import main

    return main()


if __name__ == "__main__":
    raise SystemExit(run())
