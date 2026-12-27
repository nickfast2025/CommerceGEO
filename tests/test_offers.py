"""Offer checks must stay scoped to the seller selected by the observed link."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from skills.commercegeo.scripts import audit, compare, history, merchant, workbench


SKILL = Path(__file__).resolve().parents[1] / "skills" / "commercegeo"
EXAMPLE = SKILL / "assets" / "offers.json"


class OfferTests(unittest.TestCase):
    def setUp(self):
        self.case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.card = self.case["answers"][0]["items"][0]
        self.stores = self.case["offers"]

    def score(self):
        return audit.audit(self.case)["results"][0]

    def test_three_stores_one_sku_and_an_unknown_seller(self):
        for store, price, status, verdict in (
                ("A", 208, "match", "pass"), ("B", 229, "price_mismatch", "block"),
                ("C", 208, "sold_out", "block"), ("D", 208, "unverified", "review"),
                ("A", 209, "price_mismatch", "block"), ("A", 301, "over_budget", "block")):
            with self.subTest(store=store, price=price):
                self.card.update(landing_seller=store, landing_price=price)
                report = audit.audit(self.case)
                row = report["results"][0]
                self.assertEqual(row["rank"], 1)
                self.assertEqual(row["verdict"], verdict)
                self.assertEqual(row["cards"][0]["landing"]["offer_status"], status)
                self.assertEqual(report["eligible"], ["RC-12"])
                if status == "match":
                    self.assertFalse(report["suggestions"])
                else:
                    self.assertIn("offer_" + status, [s["kind"] for s in report["suggestions"]])

    def test_no_cross_store_or_catalog_fallback(self):
        self.case["products"][0].update(price=208, stock=True)
        self.stores[0]["stock"] = False
        self.stores[1]["price"] = 309
        self.card.update(landing_seller="B", landing_price=309, facts={"price": 309})
        report = audit.audit(self.case)
        self.assertEqual(report["expected"], "no_match")
        self.assertEqual(report["eligible"], [])
        self.assertEqual(report["checks"]["RC-12"]["status"], "excluded")
        self.assertEqual(self.score()["verdict"], "block")
        self.stores[1]["price"] = None
        self.card.update(landing_price=208, facts={"price": 208})
        self.assertEqual(audit.audit(self.case)["expected"], "verify")
        self.assertEqual(self.score()["cards"][0]["landing"]["offer_status"], "unverified")

    def test_missing_destination_is_unverified_even_with_one_store(self):
        self.case["offers"] = [self.stores[0]]
        self.card.update(landing_price=208)
        self.card.pop("landing_seller")
        self.assertEqual(self.score()["verdict"], "review")
        self.card.pop("landing_sku")
        self.card.pop("landing_price")
        self.card.pop("facts")
        self.assertTrue(self.score()["cards"][0]["offer_unobserved"])
        self.assertEqual(self.score()["verdict"], "review")
        self.assertEqual(audit.audit(self.case)["suggestions"][0]["kind"], "offer_unverified")
        del self.case["offers"]
        self.case["products"][0].update(price=208, stock=True)
        self.assertEqual(self.score()["verdict"], "pass")  # Legacy supplied checks only.

    def test_missing_price_or_unknown_stock_never_passes(self):
        self.card.update(landing_seller="A", landing_price=208)
        self.card.pop("landing_price")
        self.assertEqual(self.score()["verdict"], "review")
        self.card["landing_price"] = 208
        self.stores[0]["stock"] = None
        self.assertEqual(self.score()["verdict"], "review")
        self.assertEqual(self.score()["cards"][0]["landing"]["status"], "unverified")

    def test_other_sku_at_correct_price_still_blocks(self):
        self.case["products"].append(dict(self.case["products"][0], sku="RC-30"))
        self.stores.append(dict(self.stores[1], sku="RC-30"))
        self.card.update(landing_sku="RC-30")
        row = self.score()
        self.assertFalse(row["cards"][0]["landing"]["matches"])
        self.assertEqual(row["cards"][0]["landing"]["offer_status"], "match")
        self.assertEqual(row["verdict"], "block")
        self.assertIn("wrong_landing", [x["kind"] for x in audit.audit(self.case)["suggestions"]])

    def test_reject_unknown_duplicate_and_ambiguous_offers(self):
        for extra in (self.stores[0], {"sku": "NO-SUCH-SKU", "seller": "B"},
                      {"sku": "RC-12", "seller": "D", "stock": 1},
                      {"sku": "RC-12", "seller": "D", "price": False}):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                audit.audit(dict(self.case, offers=[*self.stores, extra]))
        self.card.pop("landing_sku")
        with self.assertRaisesRegex(ValueError, "landing_seller"):
            self.score()

    def test_merchant_recheck_and_comparison(self):
        self.assertIn("/sample/offers", workbench.EXAMPLES)
        before = merchant.import_data(EXAMPLE.read_bytes(), "json")
        before.update(source="Example", observed_at="2026-12-27T08:00:00+08:00")
        after = deepcopy(before)
        after["observed_at"] = "2026-12-27T01:00:00Z"
        self.card.update(landing_seller="A", landing_price=208)
        after["answers"] = json.dumps(self.case["answers"])
        after["offers"] = json.dumps([self.stores[0], dict(self.stores[1], price=225)])
        baseline, current = map(merchant.check, [before, after])
        self.assertEqual((baseline["verdict"], current["verdict"]), ("block", "pass"))
        baseline["verdict"] = "pass"
        self.assertEqual(merchant.check(merchant.sections(baseline))["verdict"], "block")
        delta = merchant.review({"baseline": before, "current": after})["comparison"]
        self.assertIn(("B", "A"), [(r["before"], r["after"]) for r in delta["rows"]])
        self.assertIn(("229", "225"), [(r["before"], r["after"]) for r in delta["rows"]])
        for key, val in (("source", "Elsewhere"), ("observed_at", "2026-12-27T00:00:00Z")):
            self.assertFalse(compare.changes(baseline, {**current, key: val})["rows"])

    def test_history_cli_restores_the_observation(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "observations.sqlite"
            cmd = [sys.executable, "-B", "-X", "utf8", str(SKILL / "scripts/merchant.py"),
                   str(EXAMPLE), "--format", "json", "--history", str(path)]
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            self.assertFalse(path.exists())
            cmd.extend(["--source", "Demo", "--observed-at", "2026-12-27T10:00:00Z"])
            for _ in range(2):
                self.assertEqual(json.loads(subprocess.check_output(cmd))["observation_id"], 1)
            self.assertEqual(len(history.read(path)), 1)
            saved = subprocess.check_output([sys.executable, "-B", "-X", "utf8",
                                             str(SKILL / "scripts/history.py"), str(path), "--id", "1"])
            report = merchant.check(merchant.import_data(saved, "json"))
            self.assertEqual(report["payload"], self.case)
            self.assertEqual(report["verdict"], "block")


if __name__ == "__main__":
    unittest.main()
