#!/usr/bin/env python3
"""Run the grounding prompt set through a live BerryMind and print each turn.

Stdlib only. Each row is a class and a chain of user lines; earlier replies are
sent back as history. Grading is by class (see the table in the PR), so this
prints what a reviewer needs: reply, whether it searched, sources, timing.

    python3 pi-pair/scripts/qa/grounding_eval.py --base http://127.0.0.1:18080
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request

SET = (
    ("L", ("top 5 movies",)),
    ("L", ("what are the top 5 movies",)),
    ("L", ("best movies of 2025",)),
    ("L", ("5 sci-fi films",)),
    ("L", ("top 5 books",)),
    ("L", ("5 popular songs",)),
    ("L", ("top 5 TV shows",)),
    ("L", ("recommend four Italian restaurants in Chicago",)),
    ("L", ("biggest video games of the last decade",)),
    ("L", ("name 5 Impressionist painters",)),
    ("T", ("latest news about the Fed",)),
    ("T", ("who's leading the Premier League",)),
    ("T", ("weather in Portland",)),
    ("T", ("Tesla stock",)),
    ("F", ("who wrote The Left Hand of Darkness",)),
    ("F", ("how tall is Denali",)),
    ("F", ("capital of Vietnam",)),
    ("F", ("when did the Berlin Wall fall",)),
    ("F", ("where was van Gogh born",)),
    ("C", ("hi",)),
    ("C", ("thanks",)),
    ("C", ("17% of 80",)),
    ("C", ("who are you",)),
    ("E", ("explain how a lock works",)),
    ("E", ("why is the sky blue",)),
    ("U", ("capital of Sweden", "and Denmark?")),
    ("U", ("I loved The Last of Us", "top 5 movies", "who directed the first one")),
    # Fresh prompts, not in the list above.
    ("L", ("recommend three science fiction novels",)),
    ("L", ("name 4 famous jazz musicians",)),
    ("L", ("which are the largest countries by area",)),
    ("T", ("bitcoin price",)),
    ("T", ("weather in Tokyo tomorrow",)),
    ("F", ("what is the population of Canada",)),
    ("F", ("who painted the Mona Lisa",)),
    ("C", ("good night",)),
    ("E", ("how do vaccines work",)),
    ("U", ("capital of Peru", "and Chile?")),
    ("L", ("I just watched Inception", "recommend 4 podcasts about history")),
)


def ask(base: str, rows: list, timeout: float) -> dict:
    request = urllib.request.Request(
        base + "/v1/chat/completions",
        data=json.dumps({"messages": rows}).encode(),
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18080")
    parser.add_argument("--timeout", type=float, default=120)
    parser.add_argument("--only", default="", help="substring filter on the first line")
    args = parser.parse_args()
    for kind, chain in SET:
        if args.only and args.only not in chain[0]:
            continue
        rows: list[dict] = []
        for line in chain:
            rows.append({"role": "user", "content": line})
            try:
                body = ask(args.base, rows, args.timeout)
            except Exception as error:
                print(json.dumps({"class": kind, "q": line, "error": str(error)}))
                break
            reply = body["choices"][0]["message"]["content"]
            rows.append({"role": "assistant", "content": reply})
            timing = body.get("pi_timing") or {}
            print(
                json.dumps(
                    {
                        "class": kind,
                        "q": line,
                        "reply": reply,
                        "searched": body.get("pi_decide") == "search",
                        "search": body.get("pi_search"),
                        "query": body.get("pi_search_query"),
                        "sources": [
                            s.get("source") or s.get("title")
                            for s in body.get("pi_sources") or []
                        ],
                        "eval_tokens": timing.get("eval_tokens"),
                        "search_ms": timing.get("search_ms"),
                        "total_ms": timing.get("total_ms"),
                    }
                ),
                flush=True,
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
