"""Multi-turn chats over HTTP. Each turn takes the right route and nothing bleeds.

The fake model behaves like the one in the bug report: it plans out loud
whenever the capital of France is in its prompt but not in the user's line.
So a leaked sample, note, summary, or cached fact fails a turn here.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from pair.core import runtime
from pair.routes import reply as reply_routes
from pair.routes import search as search_routes
from pair.server import make_server
from pair.turn.shape import SMALLTALK
from tests.support.fakes import _start

CAPITAL = "The capital of France is Paris. (Wikidata)"
WEATHER = "Fremont, California: 61°F and clear. (Open-Meteo)"
NEWS = "- Chip makers rally (Reuters, Dec 1)"
STEPS = re.compile(r"step\s*\d", re.I)
PLANNER = (
    "Step 1: Confirm the context is about the capital of France.\n"
    "Step 2: Identify that the capital of France is Paris."
)
CALLS: list[dict] = []
CLIENT_ROWS: set[str] = set()
_LOCK = threading.Lock()


class BleedyModel(BaseHTTPRequestHandler):
    plans = False

    def log_message(self, *args):
        pass

    def do_GET(self):
        self._send(json.dumps({"models": [{"name": "qwen3:0.6b"}]}).encode())

    def _send(self, body: bytes, kind: str = "application/json") -> None:
        self.send_response(200)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        size = int(self.headers.get("content-length") or 0)
        payload = json.loads(self.rfile.read(size).decode() or "{}")
        rows = payload.get("messages") or []
        question = str(rows[-1].get("content") or "").lower()
        injected = " ".join(
            str(row.get("content") or "")
            for row in rows
            if row.get("role") == "system" or row["content"] not in CLIENT_ROWS
        ).lower()
        with _LOCK:
            CALLS.append({"rows": rows, "injected": injected, "question": question})
        time.sleep(0.05)
        leaked = "france" in injected or "paris" in injected
        if self.plans or (leaked and "france" not in question):
            text = PLANNER
        elif "thank" in question:
            text = "You're welcome!"
        elif "how are you" in question:
            text = "Doing well, thanks! How can I help?"
        elif "hello" in question or "hi" in question.split():
            text = "Hi! How can I help?"
        else:
            text = "Owls turn their heads about 270 degrees."
        done = json.dumps({"message": {"content": text}, "done": True}) + "\n"
        self._send(done.encode(), "application/x-ndjson")


def _lookup(query: str, opener=None) -> dict:
    answers = {
        "capital of france": CAPITAL,
        "weather": WEATHER,
        "news": NEWS,
    }
    low = query.lower()
    for key, answer in answers.items():
        if key in low:
            source = {"title": key, "url": "https://example.com/" + key[:3]}
            return {
                "status": "ok",
                "sources": [source],
                "context": answer,
                "answer": answer,
            }
    return {"status": "failed", "sources": [], "context": ""}


# (prompt, route, text the visible reply must contain)
FRANCE = (
    ("What is the capital of France?", "structured", "Paris"),
    ("Hello", "smalltalk", "Hi!"),
    ("How are you", "smalltalk", "Doing well"),
    ("Tell me a fun fact about owls", "general", "Owls"),
)
WEATHER_THEN_THANKS = (
    ("weather in Fremont today", "structured", "Fremont"),
    ("thanks", "smalltalk", "welcome"),
)
NEWS_THEN_WHO = (
    ("latest news", "structured", "Reuters"),
    ("who are you", "identity", "BerryMind"),
)


class MultiTurn(unittest.TestCase):
    def setUp(self):
        self.servers = []
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        for name, value in (
            ("PI_PAIR_DATA", self._tmp.name),
            ("PI_PAIR_ROLE", "brain"),
            ("PI_PAIR_REMOTE_SEARCH", "0"),
        ):
            os.environ[name] = value
            self.addCleanup(os.environ.pop, name, None)
        previous = [dict(peer) for peer in runtime.PEERS]
        self.addCleanup(setattr, runtime, "PEERS", previous)
        self.addCleanup(runtime.reset_health)
        original = search_routes.lookup_web
        self.addCleanup(setattr, search_routes, "lookup_web", original)
        self.queries: list[str] = []

        def lookup(query, opener=None, **kwargs):
            self.queries.append(query)
            return _lookup(query)

        search_routes.lookup_web = lookup
        CALLS.clear()
        CLIENT_ROWS.clear()
        model = ThreadingHTTPServer(("127.0.0.1", 0), BleedyModel)
        pair = make_server("127.0.0.1", 0)
        for server in (model, pair):
            self.servers.append(server)
            _start(server)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
        runtime.set_peers(
            [
                {
                    "name": "pi4",
                    "host": "127.0.0.1",
                    "port": model.server_address[1],
                    "kind": "ollama",
                    "generative": True,
                    "role": "brain",
                    "note": "",
                }
            ]
        )
        self.port = pair.server_address[1]

    def _turn(self, session: str, history: list[dict], prompt: str, effort="medium"):
        """One streamed turn. Returns the visible reply and the stream's stages."""
        history.append({"role": "user", "content": prompt})
        CLIENT_ROWS.update(row["content"] for row in history)
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions",
            data=json.dumps(
                {"messages": history, "stream": True, "think": effort}
            ).encode(),
            headers={
                "content-type": "application/json",
                "X-Pi-Target": "auto",
                "X-Pi-Mesh": "on",
                "X-Pi-Client": "client-" + session,
                "X-Pi-Chat": "chat-" + session,
            },
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            raw = response.read().decode()
        text, stages = "", []
        for line in raw.splitlines():
            if not line.startswith("data:") or "[DONE]" in line:
                continue
            item = json.loads(line[5:])
            self.assertNotIn("error", item, raw)
            choice = (item.get("choices") or [{}])[0].get("delta") or {}
            self.assertNotIn("reasoning_content", choice, raw)
            piece = choice.get("content") or ""
            text = piece if item.get("pi_replace") else text + piece
            stages += item.get("pi_stages") or []
        history.append({"role": "assistant", "content": text})
        return text, stages

    def _run(self, session: str, sequence) -> None:
        history: list[dict] = []
        for prompt, route, expect in sequence:
            text, _stages = self._turn(session, history, prompt)
            label = f"{session}: {prompt}"
            self.assertIn(expect, text, label)
            self.assertIsNone(STEPS.search(text), label)
            self.assertNotIn("Confirm the context", text, label)
            searched = self.queries.count(prompt)
            self.assertEqual(searched, 1 if route == "structured" else 0, label)
            mine = [call for call in CALLS if call["question"].endswith(prompt.lower())]
            if route in {"structured", "identity"}:
                self.assertEqual(mine, [], label)
                continue
            self.assertEqual(len(mine), 1, label)
            if "france" in prompt.lower():
                continue
            self.assertNotIn("paris", mine[0]["injected"], label)
            self.assertNotIn("france", mine[0]["injected"], label)
            if route == "smalltalk":
                self.assertEqual(
                    mine[0]["rows"],
                    [
                        {"role": "system", "content": SMALLTALK},
                        {"role": "user", "content": prompt},
                    ],
                    label,
                )

    def test_sequences_take_the_right_route_and_do_not_bleed(self):
        for sequence in (FRANCE, WEATHER_THEN_THANKS, NEWS_THEN_WHO):
            with self.subTest(first=sequence[0][0]):
                CALLS.clear()
                self._run("one", sequence)

    def test_a_model_that_plans_aloud_never_shows_it(self):
        BleedyModel.plans = True
        self.addCleanup(setattr, BleedyModel, "plans", False)
        for prompt, expect in (("Hello", "Hi!"), ("thanks", "welcome")):
            text, _stages = self._turn("solo", [], prompt)
            self.assertIn(expect, text)
            self.assertIsNone(STEPS.search(text))

    def test_two_concurrent_sessions_stay_apart(self):
        failures: list[BaseException] = []

        def go(name: str, sequence) -> None:
            try:
                self._run(name, sequence)
            except BaseException as error:
                failures.append(error)

        threads = [
            threading.Thread(target=go, args=("alpha", FRANCE)),
            threading.Thread(target=go, args=("beta", WEATHER_THEN_THANKS)),
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(60)
        self.assertEqual(failures, [])
        self.assertEqual(
            reply_routes.last_completion("client-alpha")["prompt"],
            "Tell me a fun fact about owls",
        )
        self.assertEqual(
            reply_routes.last_completion("client-beta")["prompt"], "thanks"
        )


if __name__ == "__main__":
    unittest.main()
