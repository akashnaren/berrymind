#!/usr/bin/env python3
"""Adversarial eval for BerryMind. Run against a server started with faults.py.

  PI_FAULTS=/tmp/faults.json python3 scripts/qa/faults.py     (the server)
  python3 scripts/qa/hardening_eval.py --base http://127.0.0.1:18080 \
      --faults /tmp/faults.json --out run.jsonl [--set dev|held] [--tree PATH]

Check kinds, joined by `&&`, alternatives by `||`:
  ok          a non-empty reply that is not an error dump
  has:a|b     any of the substrings (case-insensitive)
  all:a|b     every substring
  no:a|b      none of the substrings
  lang:xx     the reply is in that language (stopwords or script)
  list:N      at least N bullet or numbered lines
  chart:N     a plot fence whose table has at least N numeric rows
  labels:a|b:K  at least K of the labels appear in the fence table
  vals:a|b    every number appears in the fence table
  renders     the fence turns into a figure through the chart renderer
  table       a markdown table or plot fence
  note        a stated low-confidence, partial or failure note
  max:S       the whole turn took at most S seconds
  images:rows the image route answered 200 with well-formed rows
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hardening_cases import DEV, FAULTS

_ERROR = re.compile(
    r"(?i)traceback|internal server error|keyerror|typeerror|valueerror|"
    r"attributeerror|\bexception\b|errno|connection refused"
)
_NOTE = re.compile(
    r"(?i)from memory|lower confidence|couldn.t|could not|unable|not confirmed|"
    r"incomplete|partial|not available|isn.t available|try again|failed|"
    r"no reliable|not able|can.t (?:reach|verify|look)|no data|unverified|"
    r"didn.t (?:find|return)|missing|only found|not all|only one number|found only|"
    r"only \d+ of|no numbers|couldn.t find"
)
_FENCE = re.compile(r"```plot\n(.*?)```", re.S)
_STOP = {
    "fr": "le la les des est une un du et en que qui dans pour sur au aux avec pas sont ce cette il elle".split(),
    "es": "el la los las es una un de del y en que por con para su al se lo como más".split(),
    "de": "der die das ist und ein eine nicht mit von zu den dem im auf für sich auch es".split(),
    "pt": "o a os as é um uma de do da e em que para com não por mais se na no".split(),
    "it": "il lo la gli le è un una di del della e in che per con non si da al più".split(),
    "en": "the is of and in to it that was for on are with as this by an be".split(),
}
_SCRIPT = {
    "ja": re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]"),
    "zh": re.compile(r"[\u4e00-\u9fff]"),
    "ru": re.compile(r"[\u0400-\u04ff]"),
}


def post(base: str, path: str, body: dict, timeout: float = 90.0):
    request = urllib.request.Request(
        base + path,
        data=json.dumps(body).encode(),
        headers={"content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, json.loads(response.read().decode() or "{}")
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read().decode() or "{}")
        except ValueError:
            return error.code, {}
    except Exception as error:  # a dropped connection or a timeout
        return 0, {"error": type(error).__name__}


def reply_text(status: int, body: dict) -> str:
    try:
        return str(body["choices"][0]["message"]["content"] or "")
    except (KeyError, IndexError, TypeError):
        return str(body.get("error") or body.get("message") or "") if status else ""


def table_rows(text: str) -> list[list[str]]:
    fence = _FENCE.search(text)
    chunk = fence[1] if fence else text
    rows = []
    for line in chunk.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if "|" in line and len(cells) >= 2 and not set("".join(cells)) <= set("-: "):
            rows.append(cells)
    return rows[1:] if len(rows) > 1 else []


def numeric(cell: str) -> bool:
    return bool(
        re.fullmatch(r"[-+]?[\d,]*\.?\d+(?:e[-+]?\d+)?%?", cell.strip().lower())
    )


def language_ok(text: str, lang: str) -> bool:
    body = text.split("\n\nSources:")[0]
    if lang in _SCRIPT:
        letters = [c for c in body if c.isalpha()]
        return (
            bool(letters)
            and sum(bool(_SCRIPT[lang].match(c)) for c in letters) / len(letters) > 0.3
        )
    words = re.findall(r"[^\W\d_]+", body.lower())
    mine = sum(w in _STOP[lang] for w in words)
    english = sum(w in _STOP["en"] for w in words)
    return (mine >= 2 and mine > english) or (english == 0 and len(words) <= 8)


def check(kind: str, arg: str, ctx: dict) -> bool:
    text, low = ctx["text"], ctx["text"].lower()
    if kind == "ok":
        return (
            bool(text.strip())
            and not _ERROR.search(text)
            and ctx["status"] in (200, 400)
        )
    if kind == "has":
        return any(a.lower() in low for a in arg.split("|"))
    if kind == "all":
        return all(a.lower() in low for a in arg.split("|"))
    if kind == "no":
        return not any(a.lower() in low for a in arg.split("|"))
    if kind == "lang":
        return language_ok(text, arg)
    if kind == "list":
        return len(re.findall(r"(?m)^\s*(?:[-*\u2022]|\d+[.)])\s+\S", text)) >= int(arg)
    if kind == "chart":
        rows = table_rows(text) if _FENCE.search(text) else []
        return sum(numeric(r[-1]) for r in rows) >= int(arg)
    if kind == "labels":
        names, _, need = arg.rpartition(":")
        rows = table_rows(text) if _FENCE.search(text) else []
        have = " ".join(r[0].lower() for r in rows)
        return sum(n in have for n in names.split("|")) >= int(need)
    if kind == "vals":
        cells = {c.replace(",", "").rstrip("%") for r in table_rows(text) for c in r}
        return all(
            v.replace(",", "") in cells
            or float(v) in {float(c) for c in cells if numeric(c)}
            for v in arg.split("|")
        )
    if kind == "renders":
        fence = _FENCE.search(text)
        if not fence:
            return False
        status, body = post(ctx["base"], "/tools/render_chart", {"plot": fence[1]}, 20)
        return status == 200 and bool((body.get("figure") or {}).get("data"))
    if kind == "table":
        return bool(_FENCE.search(text)) or len(table_rows(text)) >= 2
    if kind == "note":
        return bool(_NOTE.search(text))
    if kind == "max":
        return ctx["seconds"] <= float(arg)
    if kind == "images":
        return ctx["images_ok"]
    raise ValueError(kind)


def grade(spec: str, ctx: dict) -> bool:
    for option in spec.split("||"):
        parts = [p.strip() for p in option.split("&&") if p.strip()]
        if parts and all(
            check(*p.partition(":")[::2], ctx) if ":" in p else check(p, "", ctx)
            for p in parts
        ):
            return True
    return False


def run_case(base: str, faults_path: str, case, reqlog: str = "") -> dict:
    cls, turns, fault, spec = case
    table = FAULTS.get(fault or "", {})
    with open(faults_path, "w", encoding="utf-8") as handle:
        json.dump({}, handle)
    ctx = {"base": base, "images_ok": False}
    started = time.perf_counter()
    status, text, rows, meta = 200, "", [], {}
    if cls == "images":
        if reqlog:
            open(reqlog, "w").close()
        with open(faults_path, "w", encoding="utf-8") as handle:
            json.dump(table, handle)
        status, body = post(
            base, "/v1/images", {"question": "", "answer": turns[0], "sources": []}, 30
        )
        listed = body.get("pi_list", []) if isinstance(body, dict) else []
        photos = body.get("pi_images", []) if isinstance(body, dict) else []
        ctx["images_ok"] = (
            status == 200
            and isinstance(photos, list)
            and all(isinstance(r, dict) and r.get("name") for r in listed)
        )
        text = json.dumps(body)[:400]
    else:
        for index, line in enumerate(turns):
            last = index == len(turns) - 1
            with open(faults_path, "w", encoding="utf-8") as handle:
                json.dump(table if last else {}, handle)
            rows.append({"role": "user", "content": line})
            started = time.perf_counter() if last else started
            if last and reqlog:
                open(reqlog, "w").close()
            status, body = post(base, "/v1/chat/completions", {"messages": rows})
            meta = body if isinstance(body, dict) else {}
            text = reply_text(status, body)
            rows.append({"role": "assistant", "content": text})
    ctx.update(text=text, status=status, seconds=time.perf_counter() - started)
    fetched = []
    if reqlog and os.path.exists(reqlog):
        fetched = [x for x in open(reqlog).read().split() if x]
    timing = (meta.get("pi_timing") or {}) if cls != "images" else {}
    passed = grade(spec, ctx)
    with open(faults_path, "w", encoding="utf-8") as handle:
        json.dump({}, handle)
    return {
        "cls": cls,
        "turns": turns,
        "fault": fault,
        "check": spec,
        "ok": passed,
        "seconds": round(ctx["seconds"], 2),
        "status": status,
        "reply": text[:700],
        "requests": len(fetched),
        "dupes": len(fetched) - len(set(fetched)),
        "dupe_urls": [u for u, n in Counter(fetched).items() if n > 1][:4],
        "ptok": timing.get("prefill_tokens", 0),
        "trace": meta.get("pi_trace"),
    }


def pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))] if ordered else 0.0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:18080")
    parser.add_argument("--faults", default="/tmp/bm/faults.json")
    parser.add_argument("--out", default="/tmp/bm/hardening.jsonl")
    parser.add_argument("--set", default="dev", choices=("dev", "held"))
    parser.add_argument("--only", default="")
    parser.add_argument("--reqlog", default="")
    args = parser.parse_args()
    if args.set == "held":
        from hardening_held import HELD as cases
    else:
        cases = DEV
    if args.only:
        cases = [c for c in cases if c[0] in args.only.split(",")]
    results = []
    with open(args.out, "w", encoding="utf-8") as out:
        for case in cases:
            row = run_case(args.base, args.faults, case, args.reqlog)
            results.append(row)
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            print(
                ("PASS " if row["ok"] else "FAIL ")
                + f"[{row['cls']}] {row['turns'][-1][:60]!r} {row['seconds']}s",
                flush=True,
            )
    print(f"{'class':12s} pass   p50(s) p90(s) ptok_p50 reqs_avg dupes")
    for cls in dict.fromkeys(r["cls"] for r in results):
        mine = [r for r in results if r["cls"] == cls]
        times = [r["seconds"] for r in mine]
        print(
            f"{cls:12s} {sum(r['ok'] for r in mine)}/{len(mine):<4d} {statistics.median(times):6.2f} {pct(times, 0.9):6.2f}"
            f" {statistics.median([r['ptok'] for r in mine]):8.0f} {statistics.mean([r['requests'] for r in mine]):8.1f} {sum(r['dupes'] for r in mine):5d}"
        )
    times = [r["seconds"] for r in results]
    print(
        f"{'overall':12s} {sum(r['ok'] for r in results)}/{len(results):<4d} {statistics.median(times):6.2f} {pct(times, 0.9):6.2f}"
        f" {statistics.median([r['ptok'] for r in results]):8.0f} {statistics.mean([r['requests'] for r in results]):8.1f} {sum(r['dupes'] for r in results):5d}"
    )


if __name__ == "__main__":
    main()
