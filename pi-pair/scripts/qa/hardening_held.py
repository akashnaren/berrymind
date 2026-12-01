"""Held-out cases, written before the last fixes and run once at the end.

Same format and checks as hardening_cases.DEV; none of these was used while
the code was being changed.
"""

from __future__ import annotations

from hardening_cases import FAULTS, _fixture

FAULTS["fix_tunnel"] = _fixture(
    (
        "Harrow Tunnel",
        "The Harrow Tunnel is 4.2 km long, according to the rail authority.",
    ),
    (
        "Tunnels of the north",
        "The Harrow Tunnel measures 5.1 km from portal to portal.",
    ),
)

HELD: list[tuple[str, list[str], str | None, str]] = [
    ("typo", ["wat is teh tallest buildng in the wrld"], None, "has:burj"),
    ("typo", ["hw many legs does an octupus hav"], None, "has:8|eight"),
    (
        "mixed",
        ["What is the capital of Chile, and how many people live in Canada?"],
        None,
        "has:santiago",
    ),
    (
        "mixed",
        ["Give me the weather in Rome and convert 5 kg to pounds"],
        None,
        "has:11|lb|pound",
    ),
    ("short", ["Mozart"], None, "ok && has:composer|austria|salzburg|mozart"),
    ("short", ["pi"], None, "ok"),
    (
        "long",
        [
            ("I was reading about space last night and could not sleep. " * 10)
            + "How many moons does Mars have?"
        ],
        None,
        "has:2|two|phobos",
    ),
    (
        "lang",
        ["Wer hat die Relativitätstheorie entwickelt?"],
        None,
        "has:einstein && lang:de",
    ),
    (
        "lang",
        ["¿Cuál es la capital de Argentina?"],
        None,
        "has:buenos aires && lang:es",
    ),
    ("ambiguous", ["is it good"], None, "ok"),
    (
        "contradict",
        ["How long is the Harrow Tunnel?"],
        "fix_tunnel",
        "all:4.2|5.1 || has:disagree|conflict|differ|vary|some sources",
    ),
    ("fault", ["capital of Norway"], "search_down", "has:oslo || note"),
    (
        "fault",
        ["what is the population of Japan"],
        "empty",
        "has:million|126|125|124 || note",
    ),
    ("fault", ["weather in Boston"], "all_down", "ok && note"),
    (
        "multiturn",
        ["Who discovered penicillin?", "When did he win the Nobel Prize?"],
        None,
        "has:1945",
    ),
    ("multiturn", ["capital of Italy", "and Spain?"], None, "has:madrid"),
    (
        "chartsearch",
        ["bar chart of the populations of the 4 largest countries"],
        None,
        "chart:3 && renders",
    ),
    ("chartsearch", ["plot the gdp of the 5 largest economies"], "search_down", "note"),
    (
        "chartlocal",
        ["draw a bar chart: red 4, blue 7, green 2"],
        None,
        "chart:3 && vals:4|7|2 && renders",
    ),
    (
        "chartlocal",
        ["pie chart of rent 50%, food 30%, fun 20%"],
        None,
        "chart:3 && vals:50|30|20 && renders",
    ),
]
