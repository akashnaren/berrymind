"""The Search button."""

from __future__ import annotations

import unittest

from pair.turn.search_ask import web_search_request


class SearchAsk(unittest.TestCase):
    def test_web_search_accepts_only_booleans(self):
        forced = {"web_search": True, "messages": []}
        self.assertTrue(web_search_request(forced))
        self.assertNotIn("web_search", forced)
        omitted = {"messages": []}
        self.assertTrue(web_search_request(omitted))
        self.assertNotIn("web_search", omitted)
        explicit_off = {"web_search": False, "messages": []}
        self.assertFalse(web_search_request(explicit_off))
        self.assertNotIn("web_search", explicit_off)
        for value in (1, "true", "yes", None):
            with self.assertRaises(ValueError) as caught:
                web_search_request({"web_search": value})
            self.assertEqual(str(caught.exception), "web_search must be true or false.")
