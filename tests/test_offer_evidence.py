"""Independent checks for two optional, offline shopping evidence demos."""

from collections import Counter
import json
import unittest

from scripts import seller_replay
from scripts.build_site import EXAMPLES, evidence_pages


class EvidenceTests(unittest.TestCase):
    def test_identity_is_not_a_comparison_of_page_local_references(self):
        results = seller_replay.replay()
        rows = {row["id"]: row for row in results}
        self.assertEqual(len(rows), 11)
        self.assertEqual(Counter(r["locked"] for r in results), {"pass": 2, "block": 6, "review": 3})
        for name, key, expected in (("reuse", "s1", "block"), ("alias", "s9", "pass"),
                                    ("unmapped", "s1", "review"), ("unresolved", "s7", "review")):
            row = rows[name]
            self.assertEqual((row["key"], row["base"], row["locked"]), (key, "pass", expected))
        for row in results:
            self.assertEqual(row["base"], row["any"])
            if row["base"] != "pass":
                self.assertEqual(row["base"], row["locked"])

    def test_paired_stock_and_jsonld(self):
        cases = json.loads((EXAMPLES / "offer-evidence" / "stock.json").read_text(encoding="utf-8"))
        self.assertEqual(set(cases), {"high_only", "low_only", "both", "neither", "hidden_low", "equal_price"})
        self.assertEqual(cases["high_only"]["jsonld"], cases["low_only"]["jsonld"])
        self.assertEqual(cases["high_only"]["jsonld"], cases["both"]["jsonld"])
        self.assertEqual(cases["high_only"]["minimumInStockJPY"], 2200)
        self.assertEqual(cases["low_only"]["minimumInStockJPY"], 1100)
        for name, case in cases.items():
            with self.subTest(case=name):
                visible = [r for r in case["variants"] if r["visible"]]
                prices = [r["priceJPY"] for r in visible]
                available = [r["priceJPY"] for r in visible if r["stock"]]
                offer = case["jsonld"]["offers"]
                self.assertEqual(offer["priceCurrency"], "JPY")
                self.assertEqual(offer["availability"], "InStock" if available else "OutOfStock")
                self.assertEqual(case["minimumInStockJPY"], min(available, default=None))
                self.assertEqual(case["jsonld"]["sku"], min(r["sku"] for r in visible))
                if min(prices) == max(prices):
                    self.assertEqual(offer["@type"], "Offer")
                    self.assertEqual(int(offer["price"]), min(prices))
                else:
                    self.assertEqual(offer["@type"], "AggregateOffer")
                    self.assertEqual(offer["offerCount"], len(visible))
                    self.assertEqual(int(offer["lowPrice"]), min(prices))
                    self.assertEqual(int(offer["highPrice"]), max(prices))

    def test_public_bundle_contains_only_two_standalone_pages(self):
        bundle = evidence_pages()
        self.assertEqual(set(bundle), {"stock.html", "seller.html"})
        for html in bundle.values():
            self.assertNotIn(b"__LAB_DATA__", html)
            self.assertNotIn(b"fetch(", html)
            for locale in ("en", "zh", "ja", "pt"):
                self.assertIn(f'value="{locale}"'.encode(), html)
