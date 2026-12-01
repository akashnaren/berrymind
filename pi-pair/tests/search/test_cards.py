"""List rows: what a listed answer yields, and what survives the trust check."""

from __future__ import annotations

import time
import unittest
from unittest import mock

from pair.search import cards, lookup, providers, units
from pair.search.answer import entries
from pair.search.providers import Provider

_REPLY = (
    "Films:\n"
    "1. **Inception** (2010) \u2013 A thief steals secrets via dreams.\n"
    "- The Matrix: hacker learns reality is fake\n"
    "- Alien (a xenomorph)\n"
)


def _lookup(images):
    def find(name, opener, deadline):
        if name not in images:
            return None
        found = {"status": "ok", "sources": [{"url": "https://w.example/" + name}]}
        found["note"] = "from provider"
        if images[name]:
            found["image"] = {"url": images[name]}
        return found

    return Provider("stub", lambda q: 0.0, lambda *a: None, lookup=find)


class Entries(unittest.TestCase):
    def test_names_and_notes_come_from_bullets_or_a_colon_list(self):
        self.assertEqual(
            entries(_REPLY),
            [
                ("Inception", "A thief steals secrets via dreams."),
                ("The Matrix", "hacker learns reality is fake"),
                ("Alien", "a xenomorph"),
            ],
        )
        self.assertEqual(entries("Try: Paris, Rome"), [("Paris", ""), ("Rome", "")])
        self.assertEqual(entries("No list here."), [])


class ListCards(unittest.TestCase):
    def use(self, images):
        lookup._WEB_CACHE.clear()
        patch = mock.patch.object(providers, "REGISTRY", (_lookup(images),))
        patch.start()
        self.addCleanup(patch.stop)

    def test_every_row_gets_what_its_provider_has_and_misses_stay_rows(self):
        self.use(
            {"Inception": "https://i.example/a.jpg", "Alien": "https://i.example/b.jpg"}
        )
        rows = cards.list_cards(_REPLY, [])
        self.assertEqual(
            [r["name"] for r in rows], ["Inception", "The Matrix", "Alien"]
        )
        self.assertEqual([bool(r["image"]) for r in rows], [True, False, True])
        self.assertEqual(rows[1]["note"], "hacker learns reality is fake")
        self.assertEqual(rows[0]["url"], "https://w.example/Inception")

    def test_fewer_than_two_pictures_is_not_worth_a_list(self):
        self.use({"Inception": "https://i.example/a.jpg"})
        self.assertEqual(cards.list_cards(_REPLY, []), [])

    def test_a_failing_or_slow_lookup_leaves_the_row_without_a_picture(self):
        def slow(name, opener, deadline):
            if name == "Alien":
                time.sleep(0.3)
            raise OSError(name)

        item = Provider("slow", lambda q: 0.0, lambda *a: None, lookup=slow)
        with mock.patch.object(providers, "REGISTRY", (item,)):
            self.assertEqual(cards.list_cards(_REPLY, []), [])

    def test_only_public_https_links_are_kept(self):
        rows = cards.clean_rows(
            [
                {
                    "name": "a",
                    "url": "http://x.example/",
                    "image": "https://10.0.0.1/a.jpg",
                },
                {
                    "name": "b",
                    "url": "https://x.example/p",
                    "image": "https://i.example/b.jpg",
                },
                {"name": ""},
                "junk",
            ]
        )
        self.assertEqual([r["name"] for r in rows], ["a", "b"])
        self.assertEqual([r["url"] for r in rows], ["", "https://x.example/p"])
        self.assertEqual([r["image"] for r in rows], ["", "https://i.example/b.jpg"])


class Units(unittest.TestCase):
    def test_conversions_and_lines_that_are_not_conversions(self):
        for text, want in (
            ("5 miles to km", "5 mi = 8.04672 km"),
            ("convert 72 F to C", "72\u00b0F = 22.2\u00b0C"),
            ("how many ounces in 2 kg", ""),
            ("3 apples in 2 days", ""),
            ("5 km to kg", ""),
        ):
            with self.subTest(text):
                self.assertEqual(units.convert(text), want)
                self.assertEqual(units.asks(text), bool(want))


if __name__ == "__main__":
    unittest.main()
