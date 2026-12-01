#!/usr/bin/env python3
"""Run a diverse prompt set through a live BerryMind, grade by class, time it.

Stdlib only. Each row is (class, chain of user lines, check). Earlier replies
are sent back as history and only the last line of a chain is graded. Checks:

    local           no search ran and the reply is not empty
    grounded        a search ran and the reply is not the "could not find" fallback
    list:N          grounded, with at least N bullet or comma items
    has:a|b|c       grounded and the reply names one of a, b, c (case-insensitive)
    any:a|b|c       the reply names one of a, b, c (searched or not)

    python3 pi-pair/scripts/qa/grounding_eval.py --base http://127.0.0.1:18080
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request

FALLBACK = "couldn't find reliable information"

SET = (
    ("science", ("how far is the Moon from Earth",), "has:384|238"),
    ("science", ("what is photosynthesis",), "has:light|sun"),
    ("science", ("why do we have seasons",), "has:tilt|axis"),
    ("science", ("what is the speed of light",), "has:299|186|300"),
    ("science", ("how do magnets work",), "has:magnetic|field|electron"),
    ("howto", ("how do I boil an egg",), "has:water|boil|minute"),
    ("howto", ("how to change a flat tire",), "has:jack|lug|spare|wheel"),
    ("howto", ("how do I convert Celsius to Fahrenheit",), "has:1.8|9/5|32"),
    ("howto", ("how to tie a tie",), "has:wide|knot|end|loop"),
    (
        "health",
        ("how much water should I drink a day",),
        "has:liter|litre|cup|glass|ounce|oz",
    ),
    (
        "health",
        ("what are the symptoms of dehydration",),
        "has:thirst|dizz|dry|fatigue|headache|urine",
    ),
    ("health", ("how many hours of sleep do adults need",), "has:7|8|9|seven|eight"),
    ("health", ("can ibuprofen be taken on an empty stomach",), "grounded"),
    ("places", ("name three coffee shops in Seattle",), "list:3"),
    ("places", ("recommend a hotel in Paris",), "grounded"),
    ("places", ("how far is Boston from New York",), "has:mile|km|kilomet|215|190"),
    ("places", ("what is there to do in Lisbon",), "grounded"),
    ("sports", ("who won the 2022 FIFA World Cup",), "has:Argentina"),
    ("sports", ("who holds the 100m world record",), "has:Bolt|9.58"),
    ("sports", ("who is the NBA's all-time leading scorer",), "has:LeBron|James"),
    ("sports", ("who won the most recent Super Bowl",), "grounded"),
    ("finance", ("what is the S&P 500 index today",), "has:0|1|2|3|4|5|6|7|8|9"),
    ("finance", ("Apple stock price",), "has:AAPL|$"),
    ("finance", ("what is an index fund",), "has:fund|market|index"),
    ("finance", ("euro to dollar exchange rate",), "has:1."),
    ("history", ("when did World War 2 end",), "has:1945"),
    (
        "history",
        ("who was the first president of the United States",),
        "has:Washington",
    ),
    (
        "history",
        ("what caused the fall of the Roman Empire",),
        "has:invasion|barbarian|econom|Rome|Roman",
    ),
    ("history", ("when was the printing press invented",), "has:1440|Gutenberg|15th"),
    ("people", ("who is Satya Nadella",), "has:Microsoft"),
    ("people", ("when was Marie Curie born",), "has:1867"),
    ("people", ("who is the CEO of Nvidia",), "has:Huang"),
    ("people", ("what is Taylor Swift known for",), "has:sing|music|songwr"),
    ("product", ("how much does a PlayStation 5 cost",), "has:$|499|449|549"),
    (
        "product",
        ("what are the specs of the Raspberry Pi 5",),
        "has:Broadcom|BCM|Cortex|GB|quad|2.4",
    ),
    ("product", ("is the Kindle Paperwhite waterproof",), "has:waterproof|IPX8|water"),
    ("define", ("define entropy",), "has:disorder|energy|thermo|random"),
    ("define", ("what does ubiquitous mean",), "has:everywhere|present|found"),
    ("define", ("what is a haiku",), "has:17|syllable|five|poem"),
    ("define", ("what is machine learning",), "has:data|learn|algorithm"),
    (
        "compare",
        ("difference between a virus and a bacterium",),
        "has:cell|living|antibiotic|host",
    ),
    ("compare", ("Python vs JavaScript",), "has:Python"),
    ("compare", ("compare electric cars and gas cars",), "has:electric"),
    ("current", ("latest news about NASA",), "grounded"),
    ("current", ("what's happening in the world today",), "grounded"),
    ("current", ("weather in Denver",), "has:\u00b0"),
    ("opinion", ("recommend a good book about habits",), "grounded"),
    ("opinion", ("should I learn Rust or Go",), "has:Rust|Go"),
    ("opinion", ("what are some good board games for four players",), "list:3"),
    ("opinion", ("is it better to rent or buy a home",), "has:rent|buy"),
    ("multiturn", ("capital of Japan", "and Korea?"), "has:Seoul"),
    ("multiturn", ("who wrote 1984", "when was it published"), "has:1949"),
    (
        "multiturn",
        ("tell me about the Eiffel Tower", "how tall is it"),
        "has:300|330|324|1,0",
    ),
    (
        "multiturn",
        ("name 4 famous physicists", "tell me more about the first one"),
        "has:physic",
    ),
    ("multiturn", ("hi", "what's the tallest mountain"), "has:Everest"),
    ("language", ("\u00bfcu\u00e1l es la capital de Argentina?",), "any:Buenos Aires"),
    ("language", ("quelle est la capitale du Canada",), "any:Ottawa"),
    ("language", ("Wie hoch ist die Zugspitze",), "any:2.962|2962|2,962"),
    ("language", ("jaguar top speed",), "grounded"),
    (
        "language",
        ("\u65e5\u672c\u306e\u9996\u90fd\u306f\u3069\u3053",),
        "any:\u6771\u4eac|Tokyo",
    ),
    ("closed", ("good morning",), "local"),
    ("closed", ("what can you do",), "local"),
    ("closed", ("what is 15 times 12",), "has:180"),
    ("closed", ("rewrite this to be more polite: give me the report now",), "local"),
    (
        "closed",
        (
            "make this shorter: The quick brown fox jumped over the lazy dog near the old river bank",
        ),
        "local",
    ),
    ("closed", ("translate 'good night' to French",), "any:bonne nuit"),
)


def ask(base: str, rows: list, timeout: float) -> dict:
    request = urllib.request.Request(
        base + "/v1/chat/completions",
        data=json.dumps({"messages": rows}).encode(),
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode())


def items(reply: str) -> int:
    body = reply.split("\n\nSources:")[0]
    rows = [
        line
        for line in body.splitlines()
        if re.match(r"\s*(?:[-*\u2022]|\d+[.)])\s+\S", line)
    ]
    if rows:
        return len(rows)
    return len(re.split(r"\s*(?:,|;)\s*", body)) if ("," in body or ";" in body) else 0


def grade(check: str, reply: str, searched: bool) -> bool:
    low = reply.lower()
    kind, _, arg = check.partition(":")
    if not reply.strip():
        return False
    if kind == "local":
        return not searched
    grounded = searched and FALLBACK not in low
    if kind == "grounded":
        return grounded
    if kind == "list":
        return grounded and items(reply) >= int(arg)
    if kind == "has":
        return grounded and any(a.lower() in low for a in arg.split("|"))
    if kind == "any":
        return any(a.lower() in low for a in arg.split("|"))
    raise ValueError(check)


def pct(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(q * (len(ordered) - 1))))]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18080")
    parser.add_argument("--timeout", type=float, default=150)
    parser.add_argument("--only", default="", help="substring filter on the class")
    parser.add_argument("--out", default="", help="write one JSON line per prompt")
    args = parser.parse_args()
    results = []
    for kind, chain, check in SET:
        if args.only and args.only not in kind:
            continue
        rows: list[dict] = []
        body: dict = {}
        reply, error = "", ""
        started = time.perf_counter()
        for line in chain:
            rows.append({"role": "user", "content": line})
            started = time.perf_counter()
            try:
                body = ask(args.base, rows, args.timeout)
                reply = body["choices"][0]["message"]["content"]
            except Exception as failure:
                reply, error = "", str(failure)
                break
            rows.append({"role": "assistant", "content": reply})
        wall = int((time.perf_counter() - started) * 1000)
        searched = body.get("pi_decide") == "search"
        ok = not error and grade(check, reply, searched)
        row = {
            "class": kind,
            "q": chain[-1],
            "check": check,
            "ok": ok,
            "reply": reply or error,
            "searched": searched,
            "sources": [
                s.get("source") or s.get("title") for s in body.get("pi_sources") or []
            ],
            "ms": wall,
        }
        results.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    if args.out:
        with open(args.out, "w") as handle:
            for row in results:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("\nclass      pass   p50ms  p90ms")
    for kind in dict.fromkeys(r["class"] for r in results):
        part = [r for r in results if r["class"] == kind]
        times = [r["ms"] for r in part]
        print(
            f"{kind:<10} {sum(r['ok'] for r in part)}/{len(part):<4} "
            f"{pct(times, 0.5):>6.0f} {pct(times, 0.9):>6.0f}"
        )
    times = [r["ms"] for r in results]
    print(
        f"{'overall':<10} {sum(r['ok'] for r in results)}/{len(results):<4} "
        f"{pct(times, 0.5):>6.0f} {pct(times, 0.9):>6.0f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
